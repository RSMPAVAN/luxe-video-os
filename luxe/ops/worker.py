"""The contract between the website and a machine that does the work.

The worker asks for jobs, so the Mac (later a rented machine) needs no open port. A job is lent for a short time. The worker says
"still working" every minute. If it dies, the loan runs out and the job goes to the next worker.

  add -> claim -> beat, beat, beat -> finish          the normal way
                                   -> fail            it did not work; tried again, three times at most
                                   -> give_back       the worker is closing; this does not count as a try
                                   -> (silence)       the loan ends; the job is free again

Every loan has its own secret. An old worker that wakes up late cannot overwrite the work of the new one.
The database refuses to lend a job of a film that is not being written or produced, so a worker can never go around the owner's approval.
Nothing in the running app uses this yet: luxe/runner.py does the work now. docs/07_CLOUD.md lists what must be connected."""
from __future__ import annotations

import json
import logging
import secrets
import threading
import time
from collections.abc import Callable, Iterable

from luxe.core import Refused
from luxe.db import DB, js

LOAN, BEAT, MAX_TRIES = 300, 60, 3
log = logging.getLogger("luxe")

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, film_id INT REFERENCES films(id), kind TEXT NOT NULL,
  needs TEXT NOT NULL, input TEXT NOT NULL DEFAULT '{}', rank INT NOT NULL DEFAULT 5, status TEXT NOT NULL DEFAULT 'queued'
  CHECK(status IN('queued','lent','done','failed')), worker TEXT NOT NULL DEFAULT '', loan TEXT, loan_until REAL, tries INT NOT NULL DEFAULT 0,
  output TEXT, error TEXT NOT NULL DEFAULT '', added REAL NOT NULL, ended REAL, CHECK((status='lent')=(loan_until IS NOT NULL)));
CREATE INDEX IF NOT EXISTS jobs_open ON jobs(status, needs, rank, id);
CREATE TRIGGER IF NOT EXISTS jobs_start_queued BEFORE INSERT ON jobs WHEN NEW.status<>'queued'
 BEGIN SELECT RAISE(ABORT,'a new job starts as queued'); END;
CREATE TRIGGER IF NOT EXISTS jobs_only_allowed_films BEFORE UPDATE ON jobs WHEN NEW.status='lent' AND OLD.status<>'lent' AND NEW.film_id IS NOT NULL
  AND NOT EXISTS(SELECT 1 FROM films WHERE id=NEW.film_id AND status IN('writing','producing'))
 BEGIN SELECT RAISE(ABORT,'this film is not being made now'); END;
CREATE TRIGGER IF NOT EXISTS jobs_done_is_done BEFORE UPDATE ON jobs WHEN OLD.status='done'
 BEGIN SELECT RAISE(ABORT,'a finished job cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS jobs_same_work BEFORE UPDATE ON jobs WHEN NEW.key<>OLD.key OR NEW.film_id IS NOT OLD.film_id OR NEW.kind<>OLD.kind OR NEW.input<>OLD.input
 BEGIN SELECT RAISE(ABORT,'the task of a job is fixed'); END;
"""
STOPPED = "This job is no longer yours. Stop working on it."


class Jobs:
    """Used directly on one machine. Later the worker gets a client with the same functions that calls the website over HTTPS."""

    def __init__(self, db: DB, now: Callable[[], float] = time.time):
        self.db, self.now = db, now
        c = db.connect()
        try:
            c.executescript(SCHEMA)
        finally:
            c.close()

    def add(self, key: str, kind: str, needs: str, input: dict | None = None, film_id: int | None = None, rank: int = 5) -> int:
        """`key` names the work, for example "film 12, round 1, voice". Asking twice for the same work gives the same job.
        `needs` is what the machine must have: "claude", "mac" or "gpu"."""
        body = js(input or {})
        with self.db.tx() as c:
            c.execute("INSERT INTO jobs(key,film_id,kind,needs,input,rank,added) VALUES(?,?,?,?,?,?,?) ON CONFLICT(key) DO NOTHING",
                      (key, film_id, kind, needs, body, rank, self.now()))
            r = c.execute("SELECT * FROM jobs WHERE key=?", (key,)).fetchone()
            if (r["film_id"], r["kind"], r["input"]) != (film_id, kind, body):
                raise Refused("Another job already has this name but a different task.")
            return r["id"]

    def _free(self, c) -> None:
        """Loans that ran out: the worker died, slept or lost the network."""
        c.execute("""UPDATE jobs SET status=CASE WHEN tries>=? THEN 'failed' ELSE 'queued' END, ended=CASE WHEN tries>=? THEN ? END,
                     loan=NULL, loan_until=NULL, error='The worker '||worker||' stopped answering.' WHERE status='lent' AND loan_until<=?""",
                  (MAX_TRIES, MAX_TRIES, self.now(), self.now()))

    def claim(self, worker: str, can: Iterable[str]) -> dict | None:
        """The next job this machine can do, or None. Two workers never get the same one."""
        can = list(can)
        if not worker or not can:
            raise Refused("A worker needs a name and at least one thing it can do.")
        with self.db.tx() as c:
            self._free(c)
            r = c.execute(f"""SELECT j.* FROM jobs j LEFT JOIN films f ON f.id=j.film_id WHERE j.status='queued' AND j.needs IN({','.join('?' * len(can))})
                              AND (j.film_id IS NULL OR f.status IN('writing','producing')) ORDER BY j.rank, j.id LIMIT 1""", can).fetchone()
            if not r:
                return None
            loan = secrets.token_urlsafe(24)
            c.execute("UPDATE jobs SET status='lent', worker=?, loan=?, loan_until=?, tries=tries+1 WHERE id=?", (worker, loan, self.now() + LOAN, r["id"]))
            return {"id": r["id"], "loan": loan, "kind": r["kind"], "film_id": r["film_id"], "input": json.loads(r["input"]), "beat_every": BEAT}

    def _mine(self, c, id: int, loan: str):
        r = c.execute("SELECT j.*, f.status film_status FROM jobs j LEFT JOIN films f ON f.id=j.film_id WHERE j.id=?", (id,)).fetchone()
        if not r or r["status"] != "lent" or not secrets.compare_digest(r["loan"].encode(), str(loan).encode()):
            raise Refused(STOPPED)
        return r

    def beat(self, id: int, loan: str) -> None:
        """Still working. Refused when the job was given to another worker, or the owner stopped the film: then stop at once."""
        with self.db.tx() as c:
            r = self._mine(c, id, loan)
            if r["loan_until"] <= self.now() or (r["film_id"] and r["film_status"] not in ("writing", "producing")):
                raise Refused(STOPPED)
            c.execute("UPDATE jobs SET loan_until=? WHERE id=?", (self.now() + LOAN, id))

    def finish(self, id: int, loan: str, output: dict) -> None:
        """Saves the result once. Sending the same result again is fine: the answer to the first one may have been lost on the way."""
        with self.db.tx() as c:
            done = c.execute("SELECT loan FROM jobs WHERE id=? AND status='done'", (id,)).fetchone()
            if done and done["loan"] == loan:
                return
            r = self._mine(c, id, loan)
            if r["film_id"] and r["film_status"] not in ("writing", "producing"):
                raise Refused(STOPPED)
            c.execute("UPDATE jobs SET status='done', output=?, error='', loan_until=NULL, ended=? WHERE id=?", (js(output), self.now(), id))

    def fail(self, id: int, loan: str, why: str) -> None:
        with self.db.tx() as c:
            last = self._mine(c, id, loan)["tries"] >= MAX_TRIES
            c.execute("UPDATE jobs SET status=?, error=?, loan=NULL, loan_until=NULL, ended=? WHERE id=?",
                      ("failed" if last else "queued", why[:500], self.now() if last else None, id))

    def give_back(self, id: int, loan: str, why: str = "") -> None:
        """The machine is closing, or Claude's limit was reached. Nobody's fault, so it does not count as a try."""
        with self.db.tx() as c:
            self._mine(c, id, loan)
            c.execute("UPDATE jobs SET status='queued', error=?, tries=tries-1, loan=NULL, loan_until=NULL WHERE id=?", (why[:500], id))


def one(jobs, worker: str, can: Iterable[str], do: Callable[[dict, threading.Event], dict], every: float | None = None) -> bool:
    """Asks for one job and does it, saying "still working" from a second thread. False if there was nothing to do.
    `do(job, stop)` returns the result. It must look at `stop` between its parts: when it is set, the work is no longer wanted."""
    j = jobs.claim(worker, can)
    if not j:
        return False
    stop, over = threading.Event(), threading.Event()

    def alive() -> None:
        while not over.wait(every or j["beat_every"]):
            try:
                jobs.beat(j["id"], j["loan"])
            except Refused:
                stop.set()
                return
            except Exception:  # noqa: BLE001 - the network is away for a moment; the loan is five beats long
                log.exception("beat of job %s", j["id"])

    t = threading.Thread(target=alive, daemon=True, name="luxe-beat")
    t.start()
    error = out = None
    try:
        out = do(j, stop)
    except Exception as e:  # noqa: BLE001 - one bad job must not stop the worker
        log.exception("job %s", j["id"])
        error = str(e) or type(e).__name__
    except BaseException:                                     # the program is being closed
        over.set()
        jobs.give_back(j["id"], j["loan"], "The worker was closed.")
        raise
    finally:
        over.set()
        t.join(5)
    try:
        jobs.fail(j["id"], j["loan"], error) if error else jobs.finish(j["id"], j["loan"], out)
    except Refused:                                           # it went to another worker, or the owner stopped it
        log.info("job %s was no longer wanted", j["id"])
    return True
