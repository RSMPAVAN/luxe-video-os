"""When the owner has to know. Each alert is one sentence about what is wrong and one about what he can do. It is told once, and it ends by itself."""
from __future__ import annotations

import logging
import shutil
import subprocess
import time

from luxe import backup, config
from luxe.ops import faults, gpu

log = logging.getLogger("luxe")


def _rules(db, watch=None, now: float = 0) -> list[tuple[str, str, str, str]]:
    """(key, level, what, what he can do) for everything that is wrong now."""
    r, out = config.LIMITS["alerts"], []
    if watch:
        silent = r["job_silent_minutes"] * 60
        if watch.now_running and now - watch.now_running[1] > silent:
            out.append((f"job:{watch.now_running[0]}", "problem", f"{watch.now_running[0]} has been stuck for {(now - watch.now_running[1]) / 60:.0f} minutes, and the jobs after it wait.", "Restart the app."))
        for name, j in list(watch.jobs.items()):
            if now - (j["last"] or watch.began) > silent and not (watch.now_running and watch.now_running[0] == name):
                out.append((f"job:{name}", "problem", f"{name} has not worked for {(now - (j['last'] or watch.began)) / 60:.0f} minutes.", "Look at the last fault on this page, then restart the app."))
    for f in db.all("SELECT * FROM ops_faults WHERE in_hour>=? AND last>?", r["fault_repeats"], now - 3600):
        out.append((f"fault:{f['key']}", "problem", f"The same fault came {f['in_hour']} times within an hour in {f['place']}.", "Show this fault to Claude Code and ask for a repair."))
    free = shutil.disk_usage(config.ROOT).free / 1e9
    if free < r["disk_gb"]:
        out.append(("disk", "problem" if free < r["disk_gb"] / 3 else "watch", f"Only {free:.0f} GB are free on this Mac.", "Free some space. New films stop when the disk is full."))
    # a new installation has no copy yet: that is not old
    old = backup.listing()
    if old and now - old[0]["at"] > r["backup_hours"] * 3600:
        out.append(("backup", "problem", f"The last backup is {(now - old[0]['at']) / 3600:.0f} hours old.", "Leave the app open. If this stays, look at Daily backup under the jobs."))
    if (second := backup.second()) and not second.parent.exists():
        out.append(("backup2", "watch", "The disk for the second backup is not connected.", "Connect it, or empty backup_second_folder in config/limits.yaml."))
    if (e := db.one("SELECT passed,total FROM ops_evals ORDER BY id DESC LIMIT 1")) and e["passed"] < e["total"]:
        out.append(("evals", "problem", f"{e['total'] - e['passed']} of {e['total']} rule samples went wrong in the last run.", "Show this page to Claude Code before the next film."))
    lim = db.one("SELECT * FROM claude_limit WHERE id=1")
    if lim["paused"] and lim["kind"] == "signed_out":
        out.append(("claude", "problem", "Claude is signed out, so no script is written.", "Open Terminal, type claude, press Return and sign in. The work goes on by itself."))
    elif lim["paused"] and lim["kind"] in ("down", "slow") and now - (lim["since"] or now) > r["claude_down_minutes"] * 60:
        out.append(("claude", "problem", f"Claude has not answered for {(now - lim['since']) / 60:.0f} minutes.", "Nothing is lost. The work goes on by itself when Claude answers."))
    elif lim["paused"] and lim["kind"] == "seven_day":
        out.append(("claude", "watch", "The weekly Claude limit is used up.", "Wait for the reset. Nothing is lost and nothing is bought."))
    if (card := gpu.colab(now))["state"] in ("lost", "check"):
        out.append(("gpu", "problem", card["sentence"], "A rented machine costs units as long as it runs."))
    for span, key, words in (("%Y-%m-%d", "day_limit_usd", "today"), ("%Y-%m", "month_limit_usd", "this month")):
        cap, used = config.LIMITS[key], spent(db, span, now)
        if cap and used >= cap * r["spend_share"]:
            out.append((f"spend:{key}", "problem" if used >= cap * .999 else "watch", f"${used:.2f} of ${cap:.2f} is spent {words}.", "Paid work stops at the limit. Free work goes on."))
    return out


def spent(db, span: str, now: float) -> float:
    return db.one("SELECT COALESCE(SUM(usd),0) u FROM ledger WHERE strftime(?,at,'unixepoch','localtime')=strftime(?,?,'unixepoch','localtime')", span, span, now)["u"]


def notify(text: str) -> None:
    """A macOS notification. The text is passed as an argument, so nothing in it can become a command."""
    subprocess.run(["osascript", "-e", "on run a", "-e", 'display notification (item 1 of a) with title "LUXE Video OS"', "-e", "end run", text[:200]], capture_output=True, timeout=10)


def tick(db, watch=None, tell=None, now: float | None = None) -> None:
    now = now or time.time()
    found, new = _rules(db, watch, now), []
    with db.tx() as c:
        open_ = {r["key"]: r["id"] for r in c.execute("SELECT id,key FROM ops_alerts WHERE ended IS NULL")}
        for key, level, what, todo in found:
            if key in open_:
                c.execute("UPDATE ops_alerts SET level=?, what=?, todo=? WHERE id=?", (level, what, todo, open_.pop(key)))
                continue
            last = c.execute("SELECT MAX(told) FROM ops_alerts WHERE key=?", (key,)).fetchone()[0]
            quiet = last and now - last < config.LIMITS["alerts"]["quiet_hours"] * 3600
            c.execute("INSERT INTO ops_alerts(key,level,what,todo,since,told) VALUES(?,?,?,?,?,?)", (key, level, what, todo, now, last if quiet else now))
            new += [] if quiet else [what]
        for i in open_.values():
            c.execute("UPDATE ops_alerts SET ended=? WHERE id=?", (now, i))
    for what in new:
        log.warning("alert: %s", what)
        if tell:
            try:
                tell(what)
            except Exception as e:  # noqa: BLE001
                faults.record(db, "Notifications", e)


def pending(db) -> list[dict]:
    """The open alerts, the serious ones first. The daily mail can include them."""
    return [{"id": r["id"], "level": r["level"], "what": r["what"], "do": r["todo"], "since": r["since"]}
            for r in db.all("SELECT * FROM ops_alerts WHERE ended IS NULL ORDER BY level='watch', since")]
