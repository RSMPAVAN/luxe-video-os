"""What to do when a step goes wrong. Every fault is one of three kinds, and the kind is saved as data, never read out of a text.

wait   it passes by itself: no network, a busy service, no free card, the Mac slept. The step waits, each time longer, and loses no try.
fix    another try can work, if something changes first: new pictures, simpler words, or an agent that is told what was wrong. At most three tries.
owner  no try can help: a key, money, a wrong file, or a fault in the program. It stops at once and says what is needed.

A step raises one of the three classes below. sort() decides for everything else."""
from __future__ import annotations

import errno
import json
import sqlite3
import subprocess

WAIT, FIX, OWNER = "wait", "fix", "owner"
TRIES = 3                                                    # different tries of one step before it stops
LONGEST, TELL, CUTS = 3600.0, 12 * 3600.0, 5                 # seconds: the longest pause, and when he is told. Then: stops of the app inside one step
AGAIN = "Press Try again when this is solved."
# a finished film that failed one of these checks is made again from this step. Other checks need a person first
REDO = {"properly animated": "motion", "wide film: every picture is wide": "pictures"}


class Trouble(Exception):
    kind = FIX

    def __init__(self, why: str, question: str = "", again: bool = True):
        super().__init__(why)
        self.question, self.again = question, again


class Fixable(Trouble):
    """The next try must be different. Pictures look at s['variant'], an agent reads what was wrong."""


class Ask(Trouble):
    """propose: "shorter" writes a shorter script for his approval, where the film has a script of its own."""
    kind = OWNER

    def __init__(self, why: str, question: str = AGAIN, again: bool = True, propose: str = ""):
        super().__init__(why, question, again)
        self.propose = propose


class Later(Trouble):
    """Not possible now, and nobody's fault. grow: each pause is twice as long as the one before, up to an hour.
    tell: after so many seconds he is told; the step goes on asking. None for a wait that is planned, like the release of a movie."""
    kind = WAIT

    def __init__(self, seconds: float, why: str, *, grow: bool = True, tell: float | None = TELL, what: str = ""):
        super().__init__(why)
        self.seconds, self.grow, self.tell, self.what = seconds, grow, tell, what


def sort(e: Exception, agent: bool = False) -> Trouble:
    """The kind of any other fault. A fault nobody knows is not tried again: the same step would only fail the same way."""
    from luxe import claude, core
    if isinstance(e, Trouble):
        return e
    text = str(e).strip() or type(e).__name__
    if isinstance(e, claude.TooLong):
        return Ask(text, "The task for Claude has to become shorter first.")
    if isinstance(e, core.Refused):                           # an answer of an agent that breaks a rule can be written better. A refused payment cannot
        return Fixable(text) if agent else Ask(text)
    if getattr(e, "passing", False):                          # a tool that was killed from outside, for example when the memory was full
        return Later(300, text, what="tool")
    if isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT):
        return Ask("The disk of the Mac is full.", "Make some room on the disk, then press Try again.")
    if isinstance(e, sqlite3.OperationalError) and ("locked" in text or "busy" in text):
        return Later(60, "The database is busy.", what="database")
    if isinstance(e, (ConnectionError, TimeoutError, subprocess.TimeoutExpired)) or type(e).__name__ in ("URLError", "gaierror", "ConnectError", "ReadTimeout", "ConnectTimeout"):
        return Later(120, "The network or a service does not answer.", what="network")
    if type(e) in (RuntimeError, ValueError) and not getattr(e, "technical", False):       # our own code said it in words
        return Ask(text)
    return Ask("Something in the program does not work. The details are saved.", "This has to be repaired first. Then press Try again.")


def read(text: str | None) -> dict:
    return json.loads(text) if text else {}


def pause(t: Later, before: int) -> float:
    return min(t.seconds * 2 ** min(before, 12), max(t.seconds, LONGEST)) if t.grow else t.seconds


def stopped(t: Trouble, tried: int = 0) -> dict:
    """What is saved with a film that stops."""
    if t.kind == FIX:
        return {"class": FIX, "reason": f"{tried} different tries did not work. {t}" if tried > 1 else str(t), "question": t.question or "Shall the crew try new ways? Press Try again.", "can_try_again": True}
    return {"class": OWNER, "reason": str(t), "question": t.question, "can_try_again": t.again}


def checks(bad: list[str]) -> dict:
    """A finished film that did not pass. It can be made again only if every fault has a step that can mend it."""
    redo = [REDO[x] for x in bad if x in REDO]
    can = len(redo) == len(bad)
    return {"class": OWNER, "reason": "Checks failed: " + ", ".join(bad), "can_try_again": can, "redo": ("pictures" if "pictures" in redo else "motion") if can else "",
            "question": "Shall the crew make this part again? Press Try again." if can else "Look at the film and at these checks."}


def of(db, f: dict) -> dict | None:
    """For the screens: why this film stands still, or None. See docs/api/trouble.md."""
    out = lambda **k: {"class": OWNER, "stopped": True, "reason": "", "question": "", "can_try_again": False, "next_try_at": None, "waiting_since": None, "told": False, "step": None, **k}
    if f["status"] == "blocked":
        t = read(f.get("trouble"))
        if not t:
            return out(reason=f["blocked_why"] or "No reason was saved.")
        return out(**{k: v for k, v in t.items() if k != "redo"})
    if f["status"] not in ("writing", "producing"):
        return None
    lim = db.one("SELECT * FROM claude_limit WHERE id=1")
    rows = db.all("SELECT name,kind,status,wait_until,trouble FROM steps WHERE film_id=? AND round=? AND status<>'done' ORDER BY id", f["id"], f["round"])
    if any(s["status"] == "running" for s in rows):
        return None
    s = next(iter(rows), None)
    if not s:
        return None
    if s["kind"] == "agent" and lim["paused"]:
        from luxe import claude
        return out(**{"class": WAIT}, stopped=False, step=s["name"], reason=claude.sentence(lim), next_try_at=lim["next_try"], waiting_since=lim["since"])
    t = read(s["trouble"])
    if t.get("class") != WAIT or not s["wait_until"]:
        return None
    return out(**{"class": WAIT}, stopped=False, step=s["name"], reason=t["reason"], next_try_at=s["wait_until"], waiting_since=t.get("since"), told=bool(t.get("told")))
