"""Restore, release and rollback, with real files in temporary folders. The real studio, port 8899 and the login service are never touched."""
import json
import os
import subprocess
import sys

import pytest

from luxe import backup, config, server

sys.path.insert(0, str(config.ROOT / "scripts"))
import check_all  # noqa: E402
import release  # noqa: E402
import restore  # noqa: E402
import staging  # noqa: E402


@pytest.fixture
def studio2(studio, monkeypatch, tmp_path):
    for m in (backup, restore, staging):
        monkeypatch.setattr(m, "DATA", tmp_path)
    return studio


def test_a_restore_that_is_really_opened(studio2, tmp_path):
    s = studio2
    i = s.begin(title="Restored film")
    s.drain(s.runner())
    z = backup.run(s.db)
    assert restore.test(z)["films"] == 1 and json.loads((backup.folder() / "restore_tested.json").read_text())["backup"] == z.name
    to = tmp_path / "back"
    restore.unpack(z, to)
    assert backup.counts(to / "luxe.db") == backup.counts(s.db.path) and (to / "films" / str(i) / "script_v1.json").is_file()
    with pytest.raises(SystemExit, match="not empty"):
        restore.unpack(z, to)


def test_restore_never_writes_over_the_studio_without_a_yes(studio2, monkeypatch, tmp_path):
    s = studio2
    s.begin()
    backup.run(s.db)
    before = s.db.path.read_bytes()
    for args in (["--live"], ["--to", str(tmp_path)], ["--to", str(tmp_path / "films" / "x")], ["--to", str(tmp_path.parent)]):
        monkeypatch.setattr(sys, "argv", ["restore.py", *args])
        with pytest.raises(SystemExit):
            restore.main()
    monkeypatch.setattr(restore, "running", lambda: True)
    monkeypatch.setattr(sys, "argv", ["restore.py", "--live", "--yes-replace-my-studio"])
    with pytest.raises(SystemExit, match="open"):
        restore.main()
    assert s.db.path.read_bytes() == before


def test_restore_with_a_yes_keeps_the_old_database(studio2, monkeypatch):
    s = studio2
    s.begin(title="one")
    z = backup.run(s.db)
    s.begin(title="two")
    monkeypatch.setattr(restore, "running", lambda: False)
    aside = restore.live(z)
    assert [f["title"] for f in s.db.all("SELECT title FROM films")] == ["one"] and backup.counts(aside / "luxe.db")["films"] == 2


def _versions(home, *names):
    for n in names:
        (home / n).mkdir(parents=True)
        (home / n / "VERSION").write_text(n)


def test_a_bad_version_goes_back_by_itself(tmp_path):
    home, seen = tmp_path / "releases", []
    _versions(home, "v1", "v2", "v3")
    go = lambda v, bad=(): release.go_live(home / v, home, again=lambda: seen.append(release.current(home).name) or True, look=lambda port, name: ["broken"] if name in bad else [], up=lambda p: True)
    assert go("v1") and go("v2") and release.current(home).name == "v2" and release.current(home, "previous").name == "v1"
    assert not go("v3", bad=("v3",)) and release.current(home).name == "v2" and seen == ["v1", "v2", "v3", "v2"]
    assert go("v1") and release.current(home, "previous").name == "v2"                   # a rollback is a switch like any other


def test_the_first_version_that_fails_leaves_the_work_copy(tmp_path):
    home = tmp_path / "releases"
    _versions(home, "v1")

    def broken():
        raise RuntimeError("launchctl")
    calls = []
    assert not release.go_live(home / "v1", home, again=lambda: calls.append(1) or (broken() if len(calls) == 1 else True), look=lambda *a: [], up=lambda p: True)
    assert release.current(home) is None and (home / "v1").exists()


def test_a_version_is_the_saved_code_with_links_to_the_data(tmp_path):
    root, home = tmp_path / "work", tmp_path / "releases"
    (root / "luxe").mkdir(parents=True)
    (root / "web" / "dist").mkdir(parents=True)
    (root / "data").mkdir()
    (root / "luxe" / "a.py").write_text("saved")
    (root / "web" / "dist" / "index.html").write_text("page")
    (root / ".gitignore").write_text("data/\nweb/dist/\n")
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *a], cwd=root, check=True, capture_output=True)
    git("init")
    git("add", ".")
    git("commit", "-m", "x")
    (root / "luxe" / "a.py").write_text("not saved")
    to = release.build("v1", root, home)
    assert (to / "luxe" / "a.py").read_text() == "saved" and (to / "web" / "dist" / "index.html").exists() and (to / "VERSION").read_text() == "v1\n"
    assert (to / "data").is_symlink() and (to / "data").resolve() == (root / "data").resolve()


def test_the_work_copy_starts_the_released_version(tmp_path, monkeypatch):
    root = tmp_path / "work"
    root.mkdir()
    monkeypatch.setattr(server, "ROOT", root)
    monkeypatch.delenv("LUXE_WORK_COPY", raising=False)
    assert server.released() is None
    v = tmp_path / "releases" / "v1"
    (v / "luxe").mkdir(parents=True)
    (v / "luxe" / "server.py").write_text("")
    release.point("current", v, tmp_path / "releases")
    assert server.released() == v.resolve()
    monkeypatch.setenv("LUXE_WORK_COPY", "1")
    assert server.released() is None
    monkeypatch.delenv("LUXE_WORK_COPY")
    (root / "VERSION").write_text("v1")
    assert server.released() is None                                 # a version never starts another one


def test_the_check_finds_a_key_in_the_code(tmp_path, monkeypatch):
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "a.py").write_text("x = 1\nkey = 'AIza" + "a1" * 17 + "b'\n")
    (tmp_path / "ok.py").write_text("token = settings['token']\n")
    monkeypatch.setattr(check_all, "ROOT", tmp_path)
    assert check_all.secrets() == ["a.py, line 2 looks like a key"]


def test_no_key_and_no_private_file_in_this_repository():
    if not (config.ROOT / ".git").exists():
        pytest.skip("not a git folder")
    assert check_all.secrets() == []


def test_the_test_copy_cannot_pay_ask_claude_or_post(tmp_path):
    code = """
from luxe import claude, config, core, server
from luxe.db import DB
from fastapi.testclient import TestClient
db = DB()
c = TestClient(server.create(db, background=False))
with db.tx() as x:
    i = core.new_film(x, kind='film', show='x', title='t')
assert 'test copy' in claude.run('hi').error
assert c.post(f'/api/films/{i}/posted').status_code == 403
try:
    core.spend(db, i, 'a', 'b', 1, {'b': .01})
    raise SystemExit('it paid')
except core.Refused:
    pass
assert c.get('/api/system').json()['mode'] == 'test copy'
print('fine')
"""
    p = subprocess.run([sys.executable, "-c", code], cwd=config.ROOT, env={**os.environ, "LUXE_DATA": str(tmp_path), "LUXE_STAGING": "1"}, capture_output=True, text=True)
    assert p.stdout.strip().endswith("fine"), p.stderr[-800:]
