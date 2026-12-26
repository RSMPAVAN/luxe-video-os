"""The page of the system in one answer. An unknown value is null, never a guess. Address and names: docs/api/system.md"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta

from luxe import backup, claude, config, core
from luxe.db import DB
from luxe.ops import alerts, evals, gpu, store

DAY = "strftime('%Y-%m-%d',{},'unixepoch','localtime')"


def _p(xs: list[float], q: float) -> float | None:
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(len(xs) * q))], 3) if xs else None


def _jobs(db: DB, watch, runner, live: bool) -> list[dict]:
    have = {r["name"]: r for r in db.all("SELECT * FROM ops_jobs")}
    have.update({n: {"name": n, **j} for n, j in list(watch.jobs.items())} if watch else {})
    midnight = (datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp()
    out = []
    for n, j in have.items():
        soon = j["tried"] + 20 if live and j.get("tried") else None
        busy = watch and watch.now_running and watch.now_running[0] == n
        out.append({"name": n, "ok": None if j["ok"] is None else bool(j["ok"]), "last": j["last"], "next": midnight if n == "Daily backup" and j["ok"] and live else soon,
                    "note": "working now" if busy else j["note"]})
    for kind, n in (("agent", "Writing and checking with Claude"), ("work", "Making voices, pictures and films")):
        last = db.one("SELECT MAX(ended) t FROM steps WHERE kind=? AND status='done'", kind)["t"]
        now = runner.began.get(kind) if runner else None
        out.append({"name": n, "ok": True if last else None, "last": last, "next": None, "note": f"working on: {now[0]}" if now else "nothing to do now" if live else "not running"})
    return out


def _cost(db: DB, days: int, now: float) -> dict:
    since = (datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)).timestamp()
    # tokens of the crew's steps are in usage; calls of the wings outside a step only in ops_calls
    used = "SELECT at,film_id,tokens FROM usage WHERE at>=? UNION ALL SELECT at,film_id,tokens FROM ops_calls WHERE step_id IS NULL AND at>=?"
    usd = {r["d"]: r["u"] for r in db.all(f"SELECT {DAY.format('at')} d, SUM(usd) u FROM ledger WHERE at>=? GROUP BY d", since)}
    tok = {r["d"]: r["t"] for r in db.all(f"SELECT {DAY.format('at')} d, SUM(tokens) t FROM ({used}) GROUP BY d", since, since)}
    names = [(datetime.fromtimestamp(since) + timedelta(days=n)).strftime("%Y-%m-%d") for n in range(days)]
    both = f"""WITH m AS (SELECT film_id, 0 usd, tokens FROM ({used}) WHERE film_id IS NOT NULL UNION ALL SELECT film_id, usd, 0 FROM ledger WHERE at>=?),
      r AS (SELECT COALESCE(f.parent_id,f.id) root, SUM(m.usd) usd, SUM(m.tokens) tokens FROM m JOIN films f ON f.id=m.film_id GROUP BY root)"""
    shows = db.all(both + " SELECT COALESCE(s.name,f.show) show, SUM(r.usd) usd, SUM(r.tokens) tokens, COUNT(*) films FROM r JOIN films f ON f.id=r.root LEFT JOIN shows s ON s.id=f.show"
                   " GROUP BY f.show ORDER BY usd DESC, tokens DESC", since, since, since)
    dear = db.all(both + " SELECT f.id film_id, f.title, r.usd, r.tokens, (SELECT ROUND(SUM(s.ended-s.started),1) FROM steps s JOIN films k ON k.id=s.film_id WHERE COALESCE(k.parent_id,k.id)=f.id"
                  " AND s.status='done' AND s.started IS NOT NULL) seconds FROM r JOIN films f ON f.id=r.root ORDER BY r.usd DESC, r.tokens DESC LIMIT 8", since, since, since)
    return {"today": round(alerts.spent(db, "%Y-%m-%d", now), 4), "month": round(alerts.spent(db, "%Y-%m", now), 4), "day_cap": config.LIMITS["day_limit_usd"],
            "month_cap": config.LIMITS["month_limit_usd"], "film_cap": config.LIMITS["film_limit_usd"],
            "days": [{"day": d, "usd": round(usd.get(d) or 0, 4), "tokens": tok.get(d) or 0} for d in names], "by_show": shows, "services": _services(db, now), "dear": dear}


def _services(db: DB, now: float) -> list[dict]:
    lim = db.one("SELECT * FROM claude_limit WHERE id=1")

    def share(k: str) -> float | None:                          # a value from before the reset says nothing about now
        return None if lim[k] is None or (lim[f"{k}_resets"] and lim[f"{k}_resets"] < now) else round(lim[k] * 100, 1)
    seen = f"Seen {time.strftime('%d %b %H:%M', time.localtime(lim['seen']))}." if lim["seen"] else "Not known until the next task."
    out = [{"name": "Claude plan", "used": share("five"), "limit": 100, "unit": "percent of 5 hours", "note": seen},
           {"name": "Claude plan, week", "used": share("week"), "limit": 100, "unit": "percent of the week", "note": seen}]
    voices, today = config.DATA / "cache" / "gemini", datetime.fromtimestamp(now).date()
    n = sum(datetime.fromtimestamp(p.stat().st_mtime).date() == today for p in voices.glob("*.wav")) if voices.is_dir() else None
    out.append({"name": "Gemini voice", "used": n, "limit": None, "unit": "requests today", "note": "Counted from the voice files made today. Google does not tell us its limit."})
    log, units = config.DATA / "motion" / "units.jsonl", None
    if log.is_file():
        units = 0.0
        for x in log.read_text().splitlines():
            try:
                d = json.loads(x)
                units += d["units_at_most"] if time.strftime("%Y-%m", time.localtime(d["at"])) == time.strftime("%Y-%m", time.localtime(now)) else 0
            except (ValueError, KeyError, TypeError):
                continue
    out.append({"name": "Colab", "used": None if units is None else round(units, 1), "limit": None, "unit": "units this month", "note": "At most this much, from our own log. What is left is shown only by Google."})
    return out


def _quality(db: DB) -> dict:
    last, hist = evals.latest(db), db.all("SELECT at,passed,total FROM ops_evals ORDER BY id DESC LIMIT 30")
    said = db.all("SELECT a.film_id,a.kind,a.decision FROM approvals a JOIN films f ON f.id=a.film_id WHERE a.decided_by='owner' AND a.kind IN('script','final') AND f.sample=0 ORDER BY a.id")
    first: dict = {}
    for a in said:
        first.setdefault((a["film_id"], a["kind"]), a["decision"])
    why: dict[str, list] = {}
    for x in db.all("SELECT c.text FROM comments c JOIN versions v ON v.id=c.version_id JOIN films f ON f.id=v.film_id WHERE f.sample=0 ORDER BY c.id"):
        why.setdefault(re.sub(r"[\W_]+", " ", x["text"].lower()).strip()[:80], [x["text"][:160], 0])[1] += 1
    return {"ran": last["at"] if last else None, "running": evals.running(), "passed": last["passed"] if last else 0, "total": last["total"] if last else 0,
            "groups": last["groups"] if last else [], "history": hist[::-1],
            "owner": {"approved_first_time": sum(v == "approve" for v in first.values()), "decided": len(first), "sent_back": sum(a["decision"] == "rework" for a in said),
                      "reasons": [{"text": t, "n": n} for t, n in sorted(why.values(), key=lambda x: -x[1])[:8]]}}


def _speed(db: DB, watch, since: float) -> list[dict]:
    by: dict[str, list] = {}
    rows = [(r["name"], r["seconds"], r["ok"]) for r in db.all("SELECT name,seconds,ok FROM ops_speed WHERE at>=?", since)]
    rows += [x[1:] for x in list(watch.speeds) if x[0] >= since] if watch else []
    rows += [(f"Step: {r['name']}", r["s"], r["status"] == "done") for r in
             db.all("SELECT name,status,ended-started s FROM steps WHERE started>=? AND ended>=started AND status='done'", since)]
    for r in db.all("SELECT name,COUNT(*) n FROM steps WHERE started>=? AND status='failed' AND (trouble<>'' OR tries>=3) GROUP BY name", since):
        by.setdefault(f"Step: {r['name']}", [[], 0])[1] += r["n"]
    for name, sec, ok in rows:
        x = by.setdefault(name, [[], 0])
        x[0].append(sec)
        x[1] += not ok
    out = [{"name": n, "n": len(s) or bad, "p50": _p(s, .5), "p95": _p(s, .95), "errors": bad} for n, (s, bad) in by.items()]
    return sorted(out, key=lambda x: -(x["p95"] or 0))[:40]


def _tested() -> float | None:
    p = backup.folder() / "restore_tested.json"
    try:
        return float(json.loads(p.read_text())["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def system(db: DB, watch=None, runner=None, health: list | None = None, days: int = 7, live: bool = True) -> dict:
    now, days = time.time(), max(1, min(90, days))
    open_, copies = alerts.pending(db), backup.listing()
    lim = db.one("SELECT * FROM claude_limit WHERE id=1")
    waits = claude.sentence(lim)
    q = lambda kind: db.one("SELECT COUNT(*) n FROM steps s JOIN films f ON f.id=s.film_id WHERE s.kind=? AND s.status IN('queued','running') AND f.status IN('writing','producing')", kind)["n"]
    failed = db.one("SELECT COUNT(*) n FROM steps s JOIN films f ON f.id=s.film_id WHERE s.status='failed' AND s.round=f.round AND f.status='blocked'")["n"]
    state = "problem" if any(a["level"] == "problem" for a in open_) else "watch" if open_ or waits or failed else "good"
    text = open_[0]["what"] + (f" There {'is' if len(open_) == 2 else 'are'} {len(open_) - 1} more." if len(open_) > 1 else "") if open_ else waits or (
        f"{failed} step{' has' if failed == 1 else 's have'} stopped and need{'s' if failed == 1 else ''} a look." if failed else "Everything works.")
    return {"state": state, "sentence": text, "since": watch.began if watch else None, "version": config.version(), "mode": "test copy" if config.STAGING else config.MODE, "alerts": open_,
            "claude": {"paused": bool(lim["paused"]), "kind": lim["kind"], "sentence": waits, "next_try": lim["next_try"]}, "jobs": _jobs(db, watch, runner, live),
            "queue": {"agent": q("agent"), "work": q("work"), "waiting": len(core.waiting(db)), "failed": failed}, "cost": _cost(db, days, now), "gpu": gpu.cards(), "quality": _quality(db),
            "speed": _speed(db, watch, now - days * 86400),
            "faults": [{"id": r["id"], "where": r["place"], "what": r["what"], "n": r["n"], "first": r["first"], "last": r["last"], "film_id": r["film_id"]}
                       for r in db.all("SELECT * FROM ops_faults WHERE last>=? ORDER BY last DESC LIMIT 50", now - days * 86400)],
            "health": health or [], "backup": {"last": copies[0]["at"] if copies else None, "copies": len(copies), "restore_tested": _tested()}}


def trace(db: DB, film_id: int) -> dict:
    """What happened to one film, step by step."""
    if not db.one("SELECT 1 FROM films WHERE id=?", film_id):
        raise core.Refused("There is no such item.")
    out = []
    for s in db.all("SELECT * FROM steps WHERE film_id=? ORDER BY round,id", film_id):
        u = db.one("SELECT SUM(tokens) t FROM usage WHERE step_id=?", s["id"])["t"]
        paid = db.one("SELECT COALESCE(SUM(usd),0) u FROM ledger WHERE film_id=? AND agent=? AND at BETWEEN ? AND ?", film_id, s["agent"], s["started"] or 0, s["ended"] or time.time())["u"] if s["started"] else 0
        models = db.all("SELECT DISTINCT model FROM ops_calls WHERE step_id=?", s["id"])
        out.append({"name": s["name"], "agent": s["agent"], "kind": s["kind"], "round": s["round"], "started": s["started"], "ended": s["ended"], "status": s["status"],
                    "tokens": u or 0, "usd": round(paid, 4), "model": ", ".join(m["model"] for m in models), "tries": s["tries"], "error": s["error"] or ""})
    return {"spans": out}


def call_sink(db: DB):
    """Writes one line for each Claude call. The prompt and the answer are never kept here."""
    def write(x: dict) -> None:
        from luxe.ops.logs import clean
        with db.tx() as c:
            c.execute("INSERT INTO ops_calls(at,film_id,step_id,model,tokens,usd_estimate,seconds,ok,error) VALUES(?,?,?,?,?,?,?,?,?)",
                      (x["at"], x["film_id"], x["step_id"], x["model"], x["tokens"], x["usd"], x["seconds"], int(x["ok"]), clean(x["error"], 300)))
    return write
