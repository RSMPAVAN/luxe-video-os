"""Does the saved steps, one agent step and one work step at a time. After a stop it continues from the last unfinished step.

A step's result and the film's next status are saved in one transaction, so a finished step is never done twice and never lost."""
from __future__ import annotations

import json
import logging
import subprocess
import threading
import time
from collections.abc import Callable

from luxe import claude, core, packs, production, trouble
from luxe.db import DB, event, js
from luxe.ops import faults, store

log = logging.getLogger("luxe")
AFTER_RESET, NO_TIME_GIVEN = 120, 1800
DOWN_WAITS = (60, 120, 300, 900, 1800)                        # Claude does not answer: seconds until the next small question
# the pictures need no voice, so they go on while Google's free voices have no room. After that: next news bulletin, the owner's rework comments, the nearest calendar date, then everything else
ORDER = """SELECT s.*, f.status film_status FROM steps s JOIN films f ON f.id=s.film_id
 WHERE s.status='queued' AND s.kind=? AND COALESCE(s.wait_until,0)<=? AND f.status IN('writing','producing') AND s.round=f.round
 AND NOT EXISTS(SELECT 1 FROM steps p WHERE p.film_id=s.film_id AND p.round=s.round AND p.id<s.id AND p.status<>'done'
  AND NOT (p.name='voice' AND p.status='queued' AND p.wait_until>? AND s.name IN('looks','pictures')))
 ORDER BY CASE WHEN f.kind='bulletin' THEN 0
   WHEN EXISTS(SELECT 1 FROM approvals a WHERE a.film_id=f.id AND a.decision='rework') THEN 1
   WHEN f.kind='film' AND f.due IS NOT NULL THEN 2 ELSE 3 END, f.due, s.id LIMIT 1"""


class Runner:
    def __init__(self, db: DB, *, now: Callable[[], float] = time.time, probe: Callable = claude.probe):
        self.db, self.now, self.probe = db, now, probe
        self.stop = threading.Event()
        self.awake: subprocess.Popen | None = None
        self.began: dict[str, tuple[str, float]] = {}         # kind: (step, since), for the page of the system
        store.setup(db)
        with db.tx() as c:                                    # the app stopped in the middle of these
            cut = [dict(r) for r in c.execute("SELECT * FROM steps WHERE status='running'")]
            for s in cut:                                     # a stop costs no try. A step that takes the app down each time must not do it for ever
                t = trouble.read(s["trouble"])
                n = t.get("cut", 0) + 1
                c.execute("UPDATE steps SET status='queued', tries=MAX(tries-1,0), trouble=? WHERE id=?", (js({**t, "cut": n}), s["id"]))
                if n >= trouble.CUTS:
                    self._stop(c, s, trouble.Ask(f"The app stopped {n} times in the middle of this step.", "Was the Mac switched off each time? Then press Try again. If not, this step has to be repaired first."))
            if cut:
                event(c, None, f"continued after a stop, {len(cut)} unfinished step(s)")

    # -- the Claude limit ---------------------------------------------------------------------------------
    def limit(self) -> dict:
        return self.db.one("SELECT * FROM claude_limit WHERE id=1")

    def _pause(self, c, r: claude.Reply) -> None:
        now = self.now()
        # a reset time in the past tells us nothing: treat it as not given
        reset = r.resets_at if r.resets_at and r.resets_at > now else None
        c.execute("UPDATE claude_limit SET paused=1, kind=?, resets_at=?, next_try=?, since=CASE WHEN paused THEN since ELSE ? END, waits=waits+1 WHERE id=1",
                  (r.limit_kind, reset, reset + AFTER_RESET if reset else now + NO_TIME_GIVEN, now))
        event(c, None, "Claude limit reached" + (f", resets at {time.strftime('%d %b %H:%M', time.localtime(reset))}" if reset else ", no reset time given"))

    def _trouble(self, c, kind: str) -> None:
        """Claude is down, slow or signed out. Same pause as a limit, but short at first and longer each time."""
        now, old = self.now(), c.execute("SELECT value FROM ops_state WHERE key='claude_trouble'").fetchone()
        n = int(json.loads(old[0])) if old else 0
        c.execute("UPDATE claude_limit SET paused=1, kind=?, resets_at=NULL, next_try=?, since=CASE WHEN paused THEN since ELSE ? END WHERE id=1",
                  (kind, now + DOWN_WAITS[min(n, len(DOWN_WAITS) - 1)], now))
        store.put(c, "claude_trouble", n + 1)
        if not n:
            event(c, None, {"slow": "Claude is too slow, waiting", "signed_out": "Claude is signed out"}.get(kind, "Claude does not answer, waiting"))

    def _seen(self, c, r: claude.Reply) -> None:
        f, w = r.windows.get("five_hour") or {}, r.windows.get("seven_day") or {}
        if f or w:
            c.execute("UPDATE claude_limit SET five=?, week=?, five_resets=?, week_resets=?, seen=? WHERE id=1",
                      (f.get("utilization"), w.get("utilization"), f.get("resetsAt"), w.get("resetsAt"), self.now()))

    def _may_use_claude(self) -> bool:
        s = self.limit()
        if not s["paused"]:
            return True
        if self.now() < s["next_try"]:
            return False
        if s["resets_at"] is None:                            # no time was given: one small task, not the queue
            r = self.probe()
            with self.db.tx() as c:
                self._seen(c, r)
                if not r.ok:
                    if r.limited:
                        self._pause(c, r)
                    elif r.trouble or s["kind"] in ("down", "slow", "signed_out"):
                        self._trouble(c, r.trouble or s["kind"])
                    else:
                        c.execute("UPDATE claude_limit SET next_try=? WHERE id=1", (self.now() + NO_TIME_GIVEN,))
                    return False
                self._clear(c)
        return True

    def _clear(self, c) -> None:
        c.execute("DELETE FROM ops_state WHERE key='claude_trouble'")
        if c.execute("UPDATE claude_limit SET paused=0, kind=NULL, resets_at=NULL, next_try=NULL, since=NULL WHERE id=1 AND paused=1").rowcount:
            event(c, None, "Claude is available again, work continues")

    # -- steps --------------------------------------------------------------------------------------------
    def tick(self, kind: str) -> bool:
        """Does the next step of this kind. False if there is nothing to do now."""
        if not self.db.one(ORDER, kind, self.now(), self.now()) or (kind == "agent" and not self._may_use_claude()):
            return False
        with self.db.tx() as c:
            s = c.execute(ORDER, (kind, self.now(), self.now())).fetchone()
            if not s:
                return False
            s = dict(s)
            c.execute("UPDATE steps SET status='running', started=?, tries=tries+1 WHERE id=?", (self.now(), s["id"]))
            f = core.film(c, s["film_id"])
        before = self.limit()
        told = trouble.read(s["trouble"])
        s["variant"] = told.get("used", 0)                    # how many different tries were used up: the next one must differ from all of them
        claude.forget(s["film_id"], s["id"], told.get("hint", "") if kind == "agent" else "")
        self.began[kind] = (s["name"], self.now())
        try:
            out = packs.agent(self.db, f, s) if kind == "agent" else packs.work(self.db, f, s)
        except production.Limited as e:                       # a work step asked Claude: same pause, same rule, no lost try
            with self.db.tx() as c:
                self._seen(c, e.reply)
                self._pause(c, e.reply)
                until = c.execute("SELECT next_try FROM claude_limit WHERE id=1").fetchone()[0]
                self._until(c, s, until, claude.sentence(self._limit(c)))
            return True
        except Exception as e:  # noqa: BLE001 - one bad step must not stop the studio
            if not isinstance(e, trouble.Trouble):            # a wait or a known fault is no fault of the program
                log.exception("step %s", s["name"])
                if not (kind == "work" and claude.last_trouble()):
                    faults.record(self.db, f"Step {s['name']}", e, film_id=s["film_id"])
            out = e
        finally:
            self.began.pop(kind, None)
            claude.unhint()
        if isinstance(out, Exception):
            if not isinstance(out, (trouble.Later, trouble.Ask)) and (t := claude.last_trouble()):
                self._waits(s, t, str(out))
            else:
                self._wrong(s, out)
            return True
        if kind == "agent":
            r: claude.Reply = out
            with self.db.tx() as c:
                self._seen(c, r)
                f5, wk = r.windows.get("five_hour") or {}, r.windows.get("seven_day") or {}
                if r.usd or r.tokens:
                    c.execute("INSERT INTO usage(step_id,film_id,at,usd_estimate,tokens,five_before,five_after,week_before,week_after) VALUES(?,?,?,?,?,?,?,?,?)",
                              (s["id"], s["film_id"], self.now(), r.usd, r.tokens, before["five"], f5.get("utilization"), before["week"], wk.get("utilization")))
                if r.limited:
                    self._pause(c, r)
                    if not r.ok:                              # not the step's fault: it does not count as a try
                        c.execute("UPDATE steps SET status='queued', tries=tries-1 WHERE id=?", (s["id"],))
                        return True
                elif r.ok:
                    self._clear(c)
                elif r.error.startswith("Claude could not be started"):   # the program is missing for a moment, for example during its update
                    c.execute("UPDATE steps SET status='queued', tries=tries-1, error=? WHERE id=?", (r.error[:500], s["id"]))
                    return False
            if not r.ok:
                if t := r.trouble or claude.last_trouble():
                    self._waits(s, t, r.error)
                else:
                    self._wrong(s, trouble.Ask(r.error) if r.owner else trouble.Fixable(r.error))
                return True
            out = r.data if r.data is not None else {"text": r.text}
        self._done(s, out)
        return True

    def _done(self, s: dict, out: dict) -> None:
        try:
            with self.db.tx() as c:
                now = c.execute("SELECT status FROM steps WHERE id=?", (s["id"],)).fetchone()[0]
                if now != "running":                          # rejected or expired while it ran
                    return
                c.execute("UPDATE steps SET status='done', output=?, ended=?, error='' WHERE id=?", (js(out), self.now(), s["id"]))
                left = c.execute("SELECT COUNT(*) FROM steps WHERE film_id=? AND round=? AND status<>'done'", (s["film_id"], s["round"])).fetchone()[0]
                if not left:
                    packs.finish(c, core.film(c, s["film_id"]))
        except Exception as e:  # noqa: BLE001
            log.exception("finishing %s", s["name"])
            faults.record(self.db, f"Finishing {s['name']}", e, film_id=s["film_id"])
            self._wrong(s, e)

    def _limit(self, c) -> dict:
        return dict(c.execute("SELECT * FROM claude_limit WHERE id=1").fetchone())

    def _until(self, c, s: dict, until: float, why: str) -> None:
        """Back in the queue with a time and a reason. The pause itself belongs to Claude, so it does not grow here."""
        t = trouble.read(s["trouble"])
        t.update({"class": trouble.WAIT, "what": "claude", "reason": why, "since": t["since"] if t.get("what") == "claude" and t.get("since") else self.now()})
        c.execute("UPDATE steps SET status='queued', tries=MAX(tries-1,0), wait_until=?, trouble=? WHERE id=? AND status='running'", (until, js(t), s["id"]))

    def _waits(self, s: dict, kind: str, why: str) -> None:
        """Claude's fault, not the step's: it goes back in the queue and keeps its tries. Only a step that took too long counts one:
        the task itself may be too big, and trying it for ever would eat the owner's plan."""
        with self.db.tx() as c:
            self._trouble(c, kind)
            until = None
            if s["kind"] == "work":                           # work steps do not ask about the pause, so they get their own time
                until = c.execute("SELECT next_try FROM claude_limit WHERE id=1").fetchone()[0]
            if kind != "slow":
                self._until(c, s, until, claude.sentence(self._limit(c)))
                c.execute("UPDATE steps SET error=? WHERE id=?", (why[:500], s["id"]))
        if kind == "slow":
            self._wrong(s, trouble.Fixable("Claude took too long. A shorter and simpler answer is needed."), until)

    def _wrong(self, s: dict, e: Exception, until: float | None = None) -> None:
        """The one place that decides what happens after a fault. The three kinds are explained in luxe/trouble.py."""
        t, now = trouble.sort(e, s["kind"] == "agent"), self.now()
        with self.db.tx() as c:
            row = c.execute("SELECT tries, status, trouble FROM steps WHERE id=?", (s["id"],)).fetchone()
            if row["status"] != "running":                    # replaced or stopped by the owner while it worked
                return
            old, detail = trouble.read(row["trouble"]), str(e)[:500]
            if t.kind == trouble.WAIT:
                same = old.get("class") == trouble.WAIT and old.get("what") == t.what
                n, since = (old.get("waits", 0), old["since"]) if same else (0, now)
                told = same and old.get("told") or bool(t.tell and n and now - since >= t.tell)
                if told and not old.get("told"):
                    event(c, s["film_id"], f"still waiting after {(now - since) / 3600:.0f} hours: {t}")
                new = {**old, "class": trouble.WAIT, "what": t.what, "reason": str(t), "since": since, "waits": n + 1, "told": told}
                c.execute("UPDATE steps SET status='queued', tries=MAX(tries-1,0), wait_until=?, error=?, trouble=? WHERE id=?", (now + trouble.pause(t, n), detail, js(new), s["id"]))
                return
            used = old.get("used", 0) + 1
            c.execute("UPDATE steps SET error=?, trouble=? WHERE id=?", (detail, js({"used": used, "class": t.kind, "reason": str(t)[:500], "hint": detail}), s["id"]))
            if t.kind == trouble.FIX and row["tries"] < trouble.TRIES:
                c.execute("UPDATE steps SET status='queued', wait_until=? WHERE id=?", (until, s["id"]))
                return
            self._stop(c, s, t, row["tries"])

    def _stop(self, c, s: dict, t: trouble.Trouble, tried: int = 0) -> None:
        c.execute("UPDATE steps SET status='failed' WHERE id=?", (s["id"],))
        f = core.film(c, s["film_id"])
        if f["status"] not in ("writing", "producing"):
            return
        if getattr(t, "propose", "") == "shorter" and not f["parent_id"]:      # the script he approved stays as it is. He gets a new version to approve
            event(c, f["id"], str(t))
            core.start_round(c, f["id"], "writing", production.SHORTER)
            return
        x = trouble.stopped(t, tried)
        core.set_status(c, f["id"], "blocked", x["reason"][:400], {**x, "step": s["name"]})

    # -- running in the background ------------------------------------------------------------------------
    def busy(self) -> bool:
        return bool(self.db.one("SELECT 1 FROM steps s JOIN films f ON f.id=s.film_id WHERE s.status IN('queued','running') AND f.status IN('writing','producing')"))

    def keep_awake(self) -> None:
        """caffeinate -s only acts while the Mac is plugged in, which is exactly the owner's rule."""
        want, on = self.busy(), self.awake is not None and self.awake.poll() is None
        if want and not on:
            import os
            self.awake = subprocess.Popen(["caffeinate", "-s", "-w", str(os.getpid())])
        elif on and not want:
            self.awake.terminate()
            self.awake = None

    def start(self) -> None:
        def loop(kind: str) -> None:
            while not self.stop.is_set():
                try:
                    did = self.tick(kind)
                    if kind == "work":
                        self.keep_awake()
                except Exception as e:  # noqa: BLE001
                    log.exception("runner")
                    faults.record(self.db, "Crew at work", e)
                    did = False
                if not did:
                    self.stop.wait(3)                         # wall-clock times, so sleep and restart do not matter
        for k in ("agent", "work"):
            threading.Thread(target=loop, args=(k,), daemon=True, name=f"luxe-{k}").start()


def usage(db: DB, film_id: int) -> dict:
    """What one item took. The share of the limit is measured before and after each step, so other use of Claude at the same time is included."""
    rows = db.all("SELECT u.* FROM usage u JOIN films f ON f.id=u.film_id WHERE COALESCE(f.parent_id,f.id)=(SELECT COALESCE(parent_id,id) FROM films WHERE id=?)", film_id)
    share = lambda k: round(sum(max(0, r[f"{k}_after"] - r[f"{k}_before"]) for r in rows if r[f"{k}_after"] is not None and r[f"{k}_before"] is not None), 4)
    return {"steps": len(rows), "tokens": sum(r["tokens"] or 0 for r in rows), "five_hour": share("five") if rows else None, "week": share("week") if rows else None}


def output(db: DB, film_id: int, name: str, rnd: int | None = None) -> dict | None:
    r = db.one("SELECT output FROM steps WHERE film_id=? AND name=? AND status='done' AND (? IS NULL OR round=?) ORDER BY round DESC LIMIT 1", film_id, name, rnd, rnd)
    return json.loads(r["output"]) if r else None
