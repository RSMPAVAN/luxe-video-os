"""The preparation for the cloud: the file store, the job contract for a worker, and the start of the container."""
import importlib.util
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from luxe import core
from luxe.core import Refused
from luxe.ops import storage
from luxe.ops.worker import LOAN, MAX_TRIES, Jobs, one


class Shelf:
    """A bucket has no folders and no real files. This stands in for it, to show that the interface is enough."""

    def __init__(self, tmp):
        self.kept, self.tmp = {}, tmp

    def _get(self, k):
        if storage.name(k) not in self.kept:
            raise Refused("missing")
        return self.kept[k]

    def put(self, k, s):
        self.kept[storage.name(k)] = s if isinstance(s, bytes) else Path(s).read_bytes()
        return k

    def has(self, k):
        return storage.name(k) in self.kept

    def size(self, k):
        return len(self._get(k))

    def names(self, start=""):
        return sorted(n for n in self.kept if n.startswith(start))

    @contextmanager
    def local(self, k):
        p = self.tmp / "copy"
        p.write_bytes(self._get(k))
        yield p
        p.unlink()


@pytest.fixture(params=["folder", "bucket"])
def store(request, tmp_path):
    return storage.Folder(tmp_path / "s") if request.param == "folder" else Shelf(tmp_path)


def test_every_store_keeps_the_same_promises(store, tmp_path):
    film = tmp_path / "film.mp4"
    film.write_bytes(b"film")
    assert store.put("films/1/final_v1.mp4", film) == "films/1/final_v1.mp4"
    store.put("films/12/script.json", b"{}")
    assert store.has("films/1/final_v1.mp4") and not store.has("films/2/x")
    assert store.size("films/1/final_v1.mp4") == 4
    assert store.names("films/1/") == ["films/1/final_v1.mp4"] and len(store.names()) == 2
    with store.local("films/1/final_v1.mp4") as p:
        assert p.read_bytes() == b"film"
    store.put("films/1/final_v1.mp4", b"newer")
    assert store.size("films/1/final_v1.mp4") == 5
    with pytest.raises(Refused):
        store.size("films/9/nothing")


@pytest.mark.parametrize("bad", ["", "/etc/passwd", "../x", "a/../../x", "a\\b", "a//b", "./a", "a\0b", "a/"])
def test_no_name_leads_out_of_the_store(store, bad):
    with pytest.raises(Refused):
        store.put(bad, b"x")


def test_a_link_does_not_lead_out_and_a_stopped_copy_leaves_nothing(tmp_path):
    s = storage.Folder(tmp_path / "s")
    s.put("a/one", b"old")
    (tmp_path / "s" / "out").symlink_to(tmp_path)
    with pytest.raises(Refused):
        s.put("out/x", b"x")
    with pytest.raises(OSError):
        s.put("a/one", tmp_path / "not there")
    assert s.names("a/") == ["a/one"] and s.size("a/one") == 3 and len(list((tmp_path / "s/a").iterdir())) == 1


def test_a_store_that_is_not_built_is_refused(monkeypatch):
    assert isinstance(storage.store(), storage.Folder)
    monkeypatch.setenv("LUXE_STORAGE", "bucket")
    with pytest.raises(Refused, match="not|Only"):
        storage.store()


# ------------------------------------------------------------------------------------------------ jobs
@pytest.fixture
def jobs(studio):
    return Jobs(studio.db, now=lambda: studio.t)


def row(studio, i):
    return studio.db.one("SELECT * FROM jobs WHERE id=?", i)


def test_a_job_goes_to_one_worker_that_can_do_it(studio, jobs):
    i = jobs.add("one", "voice", "mac", {"line": 1})
    assert jobs.add("one", "voice", "mac", {"line": 1}) == i          # asked twice, made once
    with pytest.raises(Refused):
        jobs.add("one", "voice", "mac", {"line": 2})
    assert jobs.claim("rented", ["gpu"]) is None
    j = jobs.claim("mac", ["mac", "claude"])
    assert (j["id"], j["input"]) == (i, {"line": 1}) and jobs.claim("other", ["mac"]) is None
    jobs.finish(i, j["loan"], {"file": "x"})
    jobs.finish(i, j["loan"], {"file": "x"})                          # the first answer was lost on the way
    assert row(studio, i)["status"] == "done" and jobs.claim("mac", ["mac"]) is None
    with pytest.raises(sqlite3.IntegrityError, match="finished job"), studio.db.tx() as c:
        c.execute("UPDATE jobs SET output='{}' WHERE id=?", (i,))


def test_workers_at_the_same_moment_never_share_a_job(studio, jobs):
    for n in range(20):
        jobs.add(f"j{n}", "x", "mac")
    got = []

    def take(w):
        while j := jobs.claim(w, ["mac"]):
            got.append(j["id"])
    ts = [threading.Thread(target=take, args=(f"w{n}",)) for n in range(4)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert len(got) == len(set(got)) == 20


def test_a_dead_worker_gives_the_job_back_and_cannot_return(studio, jobs):
    i = jobs.add("a", "x", "mac")
    old = jobs.claim("mac", ["mac"])
    studio.t += LOAN - 1
    jobs.beat(i, old["loan"])                                         # alive: the loan is longer now
    studio.t += LOAN - 1
    assert jobs.claim("second", ["mac"]) is None
    studio.t += 1
    new = jobs.claim("second", ["mac"])
    assert new["id"] == i and new["loan"] != old["loan"]
    for late in (lambda: jobs.beat(i, old["loan"]), lambda: jobs.finish(i, old["loan"], {}), lambda: jobs.fail(i, old["loan"], "x"), lambda: jobs.give_back(i, old["loan"])):
        with pytest.raises(Refused, match="no longer yours"):
            late()
    jobs.finish(i, new["loan"], {"by": "second"})
    assert row(studio, i)["output"] == '{"by": "second"}'


def test_three_tries_but_giving_back_is_not_a_try(studio, jobs):
    i = jobs.add("a", "x", "mac")
    for _ in range(5):
        j = jobs.claim("mac", ["mac"])
        jobs.give_back(i, j["loan"], "Claude's limit")
    for n in range(MAX_TRIES):
        assert row(studio, i)["status"] == "queued"
        j = jobs.claim("mac", ["mac"])
        jobs.fail(i, j["loan"], "broken") if n else setattr(studio, "t", studio.t + LOAN)      # one death, two failures
        n or jobs.claim("nobody", ["gpu"])
    assert row(studio, i)["status"] == "failed" and jobs.claim("mac", ["mac"]) is None


def test_no_work_without_the_owners_approval(studio, jobs):
    f, r = studio.begin(), studio.runner()
    studio.drain(r)
    assert studio.status(f) == "script_wait"
    i = jobs.add("film", "voice", "mac", film_id=f)
    assert jobs.claim("mac", ["mac"]) is None
    with pytest.raises(sqlite3.IntegrityError, match="not being made"), studio.db.tx() as c:
        c.execute("UPDATE jobs SET status='lent', loan='x', loan_until=9e9 WHERE id=?", (i,))
    studio.yes(f, "script")
    j = jobs.claim("mac", ["mac"])
    assert j["film_id"] == f
    with studio.db.tx() as c:
        core.set_status(c, f, "rejected")
    with pytest.raises(Refused):
        jobs.beat(i, j["loan"])
    with pytest.raises(Refused):
        jobs.finish(i, j["loan"], {})


def test_the_worker_loop(studio, jobs):
    assert one(jobs, "mac", ["mac"], lambda j, stop: {}) is False
    a = jobs.add("a", "x", "mac", {"n": 2})
    assert one(jobs, "mac", ["mac"], lambda j, stop: {"n": j["input"]["n"] * 2}) and row(studio, a)["output"] == '{"n": 4}'
    b = jobs.add("b", "x", "mac")
    one(jobs, "mac", ["mac"], lambda j, stop: 1 / 0)
    assert row(studio, b)["status"] == "queued" and "division" in row(studio, b)["error"]

    def closing(j, stop):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        one(jobs, "mac", ["mac"], closing)
    assert row(studio, b)["status"] == "queued" and row(studio, b)["tries"] == 1


def test_the_worker_hears_that_the_film_was_stopped(studio, jobs):
    f = studio.begin()
    i = jobs.add("a", "x", "mac", film_id=f)

    def long_work(j, stop):
        with studio.db.tx() as c:
            core.set_status(c, f, "rejected")
        assert stop.wait(5)
        return {"late": 1}
    assert one(jobs, "mac", ["mac"], long_work, every=.02)
    assert row(studio, i)["output"] is None


# ------------------------------------------------------------------------------------------------ the container
def serve():
    spec = importlib.util.spec_from_file_location("luxe_serve", Path(__file__).parents[1] / "deploy/serve.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("env", [{}, {"LUXE_MODE": "local"}, {"LUXE_MODE": "online", "LUXE_TRIAL": "1"}, {"LUXE_TRIAL": "1", "K_SERVICE": "x"}])
def test_the_container_does_not_start_open_to_everyone(env):
    with pytest.raises(SystemExit):
        serve().allowed(env)


def test_the_container_starts_online_or_as_a_trial():
    serve().allowed({"LUXE_MODE": "online"}), serve().allowed({"LUXE_TRIAL": "1"})


def test_no_search_engine_may_list_the_studio(studio):
    from luxe import server
    c = TestClient(serve().Private(server.create(studio.db, background=False)))
    for path in ("/api/shows", "/files/nothing.mp4", "/"):
        assert "noindex" in c.get(path).headers["x-robots-tag"]
