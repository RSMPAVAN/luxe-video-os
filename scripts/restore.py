"""Brings a backup back.

  .venv/bin/python scripts/restore.py --test                   opens the newest backup in a temporary folder with the real app and compares the numbers. Changes nothing.
  .venv/bin/python scripts/restore.py --to <new folder>        puts it in a new folder and leaves your studio alone. Add --backup <file> for an older one.
  .venv/bin/python scripts/restore.py --live --yes-replace-my-studio     puts it in place of your studio. The app must be closed. The present database is moved aside, not deleted.

A backup holds the database, all scripts and the settings. The films themselves are not in it: they stay in data/films."""
import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from luxe import backup  # noqa: E402
from luxe.config import DATA, ROOT  # noqa: E402

OPEN = """
import json, sys
from fastapi.testclient import TestClient
from luxe import server
from luxe.db import DB
db = DB()
c = TestClient(server.create(db, background=False), raise_server_exceptions=False)
bad = [p for p in ("/healthz", "/api/home", "/api/calendar", "/api/settings", "/api/system") if c.get(p).status_code != 200]
f = db.one("SELECT v.film_id FROM versions v WHERE v.kind='script' ORDER BY v.id DESC LIMIT 1")
if f and not (c.get(f"/api/films/{f['film_id']}").json().get("script") or {}).get("script"):
    bad.append("the newest script")
print(json.dumps(bad))
"""


def unpack(zip_: Path, to: Path) -> dict[str, int]:
    """Into a folder that does not exist yet. Returns what is inside."""
    if to.exists() and any(to.iterdir()):
        raise SystemExit(f"{to} is not empty. Choose a new folder.")
    to.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_) as z:
        for n in z.namelist():
            z.extract(n, to if n == "luxe.db" or n.startswith("films/") else to / "settings of that day")
    return backup.counts(to / "luxe.db")


def opened(folder: Path) -> list[str]:
    """Starts the real app on the restored folder and asks for its pages. Returns what did not work."""
    env = {**os.environ, "LUXE_DATA": str(folder), "LUXE_STAGING": "1", "LUXE_MODE": "local"}
    p = subprocess.run([sys.executable, "-c", OPEN], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
    if p.returncode:
        return [p.stderr.strip().splitlines()[-1] if p.stderr.strip() else "the app did not start"]
    return json.loads(p.stdout.strip().splitlines()[-1])


def test(zip_: Path) -> dict[str, int]:
    with tempfile.TemporaryDirectory(prefix="luxe-restore-") as t:
        n = unpack(zip_, Path(t) / "studio")
        with zipfile.ZipFile(zip_) as z:                     # older backups have no list of what they should hold
            said = json.loads(z.read("backup.json"))["counts"] if "backup.json" in z.namelist() else None
        if said and said != n:
            raise SystemExit(f"The numbers differ. Written down: {said}. Restored: {n}.")
        if bad := opened(Path(t) / "studio"):
            raise SystemExit(f"The restored studio opens, but this does not work: {', '.join(bad)}.")
        if backup.counts(Path(t) / "studio" / "luxe.db") != n:
            raise SystemExit("Opening the restored studio changed the number of items.")
    (backup.folder() / "restore_tested.json").write_text(json.dumps({"at": time.time(), "backup": zip_.name, "counts": n}))
    return n


def running() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", 8899)) == 0


def live(zip_: Path) -> Path:
    if running():
        raise SystemExit("The app is open. Close it first.")
    n = backup.check(zip_)                                   # a damaged copy stops here, before anything is moved
    aside = DATA / f"before restore {time.strftime('%Y-%m-%d %H-%M-%S')}"
    with tempfile.TemporaryDirectory(prefix=".restore-", dir=DATA) as t:
        new = Path(t) / "studio"
        unpack(zip_, new)
        aside.mkdir()
        for x in ("luxe.db", "luxe.db-wal", "luxe.db-shm"):
            if (DATA / x).exists():
                (DATA / x).rename(aside / x)
        (new / "luxe.db").rename(DATA / "luxe.db")
        for p in new.glob("films/*/script_v*.json"):         # scripts that are still there stay as they are
            to = DATA / p.relative_to(new)
            to.parent.mkdir(parents=True, exist_ok=True)
            if not to.exists():
                p.rename(to)
    print(n)
    return aside


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--backup", type=Path)
    a.add_argument("--test", action="store_true")
    a.add_argument("--to", type=Path)
    a.add_argument("--live", action="store_true")
    a.add_argument("--yes-replace-my-studio", action="store_true", dest="yes")
    x = a.parse_args()
    have = backup.listing()
    zip_ = x.backup or (backup.folder() / have[0]["name"] if have else None)
    if not zip_ or not zip_.is_file():
        raise SystemExit("There is no backup.")
    if x.test:
        print(f"{zip_.name} opens and works: {test(zip_)}")
    elif x.to:
        to = x.to.resolve()
        if to == DATA.resolve() or to in DATA.resolve().parents or DATA.resolve() in to.parents:
            raise SystemExit("This is the folder of your studio. Choose a new folder.")
        print(f"{zip_.name} is now in {to}: {unpack(zip_, to)}\nTo look at it: LUXE_DATA='{to}' LUXE_STAGING=1 LUXE_PORT=8898 .venv/bin/python -m luxe.server")
    elif x.live and x.yes:
        print(f"Restored from {zip_.name}. The database from before is in {live(zip_)}")
    elif x.live:
        raise SystemExit("This replaces your studio. If you are sure, add --yes-replace-my-studio")
    else:
        a.print_help()


if __name__ == "__main__":
    main()
