"""Remembers how the background jobs and the addresses are doing. Kept in memory and saved about once a minute, so watching costs almost nothing."""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from luxe.ops import faults, store

log = logging.getLogger("luxe")
EVERY, KEEP = 60, 30 * 86400


class Watch:
    def __init__(self, db):
        self.db, self.began, self.lock = db, time.time(), threading.Lock()
        self.jobs: dict[str, dict] = {}
        self.speeds: list[tuple] = []
        self.now_running: tuple[str, float] | None = None
        self.saved = self.tidied = 0.0
        store.setup(db)

    def job(self, name: str, fn: Callable) -> bool:
        """Runs one job. Its fault is written down and the next job goes on."""
        t, ok, note = time.time(), True, ""
        self.now_running = (name, t)
        try:
            fn()
        except Exception as e:  # noqa: BLE001 - one failing wing must not stop the others
            log.exception("background job %s", name)
            faults.record(self.db, name, e)
            ok, note = False, faults.clean(str(e) or type(e).__name__, 200)
        finally:
            self.now_running = None
        with self.lock:
            j = self.jobs.setdefault(name, {"last": None})
            changed = j.get("ok") != ok
            j.update(ok=ok, tried=time.time(), note=note, **({"last": time.time()} if ok else {}))
        self.save(force=changed)
        return ok

    def speed(self, name: str, seconds: float, ok: bool) -> None:
        with self.lock:
            if len(self.speeds) < 20_000:
                self.speeds.append((time.time(), name, round(seconds, 4), int(ok)))

    def save(self, force: bool = False) -> None:
        now = time.time()
        with self.lock:
            if not force and now - self.saved < EVERY:
                return
            rows, self.speeds, self.saved = self.speeds, [], now
            jobs = [(n, j["ok"], j["last"], j["tried"], j["note"]) for n, j in self.jobs.items()]
        try:
            with self.db.tx() as c:
                c.executemany("INSERT INTO ops_speed VALUES(?,?,?,?)", rows)
                c.executemany("INSERT INTO ops_jobs VALUES(?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET ok=excluded.ok, last=COALESCE(excluded.last,last), tried=excluded.tried, note=excluded.note", jobs)
                if now - self.tidied > 3600:
                    c.execute("DELETE FROM ops_speed WHERE at<?", (now - KEEP,))
                    c.execute("DELETE FROM ops_calls WHERE at<?", (now - 400 * 86400,))
                    self.tidied = now
        except Exception:  # noqa: BLE001
            log.exception("the watch could not be saved")
