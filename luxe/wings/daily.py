"""The weekly plan of the three story shows: which episode is due on which day, and everything a page needs to show about it.

It only fills the calendar, a few days ahead. luxe/calendar.py starts the films, and the owner approves every script and film."""
from __future__ import annotations

import json
import time
from datetime import date, timedelta

from fastapi import APIRouter

from luxe.config import DATA, load
from luxe.core import Refused
from luxe.db import event
from luxe.wings import memory

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_plan(id INTEGER PRIMARY KEY CHECK(id=1), first_day TEXT NOT NULL, started REAL NOT NULL, running INT NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS on_hold(id INTEGER PRIMARY KEY, film_id INT REFERENCES films(id), row_id INT REFERENCES calendar_rows(id), was TEXT NOT NULL DEFAULT '',
  blocked_why TEXT NOT NULL DEFAULT '', since REAL, why TEXT NOT NULL, at REAL NOT NULL, undone REAL);
CREATE TRIGGER IF NOT EXISTS on_hold_no_delete BEFORE DELETE ON on_hold BEGIN SELECT RAISE(ABORT,'what was set aside is never deleted'); END;
"""
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
NAMES = {"animals": "Animal stories", "potta_man": "Potta Man", "explainers": "Explainers"}
WHAT = {"animals": "A new one-minute story every day about a dog, a cat, a cow and a buffalo in one house.",
        "potta_man": "One video every day. Potta Man answers hurtful remarks with calm satire.",
        "explainers": "Short 3D stories on unusual topics, on Monday, Wednesday and Saturday. Every topic has three episodes, and each one leads into the next."}
OLD_SHOWS = ("explainers", "animals", "potta_man", "kohinoor", "tenali", "locked_room", "chess_machine")
OPEN = ("planned", "idea_wait", "writing", "script_wait", "producing", "final_wait", "blocked")
SEASONS = {1: "cool winter mornings, fog", 2: "mild days, dry leaves", 3: "the first heat", 4: "strong summer sun, mango season", 5: "the hottest weeks, hot wind, sudden summer rain",
           6: "the first monsoon rain", 7: "monsoon, puddles and mud", 8: "heavy rain, green fields", 9: "late rain, humid evenings", 10: "clear skies after the rain", 11: "the first cold nights",
           12: "winter fog and cold mornings"}


def week() -> dict:
    return load("week")


# -- festivals ------------------------------------------------------------------------------------------------
def festivals() -> list[dict]:
    return [{"rank": 2, "story": True, "moon": False, "see": "", "note": "", **f, "date": str(f["date"])} for f in load("festivals")["festivals"]]


def story_days() -> dict[str, dict]:
    """Festival days that get a festival story. The same type never comes two days in a row, so of two days next to each other the more important one wins."""
    out: dict[str, dict] = {}
    for f in sorted((f for f in festivals() if f["story"]), key=lambda f: (f["rank"], f["date"])):
        d = date.fromisoformat(f["date"])
        if not {str(d - timedelta(1)), str(d), str(d + timedelta(1))} & set(out):
            out[f["date"]] = f
    return out


# -- choosing the next episode ------------------------------------------------------------------------------------
def _behind(made: dict[str, int], targets: dict[str, int], allowed) -> str | None:
    """The one furthest behind its target: the smallest share done, counted as if this episode were made."""
    left = [k for k in targets if allowed(k)]
    return min(left, key=lambda k: ((made[k] + 1) / targets[k], list(targets).index(k))) if left else None


def _choose(c, show: str, day: str) -> dict | None:
    """What the episode of this day is. None if no more episode is needed or allowed."""
    q = lambda sql, a=(): [dict(r) for r in c.execute(sql, a)]
    if show == "explainers":
        return _next_part(c, q)
    t, by = memory.topics(show), memory.topics(show)["by"]
    made = memory.counts(q, show)
    if t.get("target") and sum(made.values()) >= t["target"]:
        return None
    named = q("SELECT * FROM stories WHERE show=? AND named=1 AND date IS NULL AND film_id IS NULL ORDER BY episode LIMIT 1", (show,))
    if named:
        return {"named": named[0], "topic": named[0]["title"], by: named[0][by], "lead": named[0]["lead"]}
    n = q("SELECT COALESCE(MAX(episode),0)+1 n FROM stories WHERE show=?", (show,))[0]["n"]
    d = date.fromisoformat(day)
    near = q(f"SELECT s.* FROM stories s WHERE s.show=? AND s.date IN(?,?) AND NOT {memory._gone}", (show, str(d - timedelta(1)), str(d + timedelta(1))))
    no = {r[by] for r in near} if by in memory.TURNS.get(show, ()) else set()
    out = {"topic": f"{NAMES[show]}, episode {n}"}
    if show == "animals":
        fest = story_days()
        today = fest.get(day)
        # the days before a festival belong to it too, but the festival day itself must stay free of the same type the day before
        soon = next((f for k in range(2, 6) if (f := fest.get(str(d + timedelta(k))))), None)
        if today and "Festivals" not in no:
            out["type"] = "Festivals"
        else:
            tomorrow = str(d + timedelta(1)) in fest
            out["type"] = _behind(made, t["targets"], lambda k: k not in no and (k != "Festivals" or (soon and not tomorrow)))
        f = today or (soon if out["type"] == "Festivals" else None)
        leads = [x for x in ((today or {}).get("leads") or t["leads"]) if x not in {r["lead"] for r in near}] or [x for x in t["leads"] if x not in {r["lead"] for r in near}]
        have = {r["lead"]: r["n"] for r in q("SELECT lead, COUNT(*) n FROM stories WHERE show=? AND date IS NOT NULL GROUP BY 1", (show,))}
        out["lead"] = min(leads, key=lambda x: (have.get(x, 0), t["leads"].index(x)))
        out["festival"] = f["name"] if f else ""
        notes = [f"Season: {SEASONS[d.month]}."]
        if f:
            when = "Today is" if f is today else f"In a few days, on {f['date']}, it is"
            notes.append(f"{when} {f['name']}. What can be seen: {f['see']}. The fun comes from food, decorations and chaos, never from gods or prayers. {f['note'] if 'Never' in f['note'] else ''}".strip())
            if out["type"] != "Festivals":
                notes.append(f"The festival is only the background: the story itself is of the type {out['type']}.")
        out["notes"] = " ".join(notes)
    else:
        after = t.get("after") or {}
        out[by] = _behind(made, t["targets"], lambda k: k not in no and n > after.get(k, 0))
    return out if out.get(by) else None


def _next_part(c, q) -> dict | None:
    """The next episode of an explainer. A topic that has begun is finished first, then the owner's list, then a new topic."""
    sql = """SELECT * FROM stories s WHERE show='explainers' AND date IS NULL AND film_id IS NULL AND dropped=0
      ORDER BY NOT EXISTS(SELECT 1 FROM stories o WHERE o.show='explainers' AND o.topic=s.topic AND o.date IS NOT NULL),
      (SELECT MIN(episode) FROM stories o WHERE o.show='explainers' AND o.topic=s.topic), part LIMIT 1"""
    if not (s := q(sql)):
        t = memory.topics("explainers")
        n = q("SELECT COALESCE(MAX(episode),0)+1 n FROM stories WHERE show='explainers'")[0]["n"]
        area, k = _behind(memory.counts(q, "explainers"), t["targets"], lambda k: True), memory.pick_format(q, n)
        for part in range(1, memory.PARTS + 1):
            memory.add(c, "explainers", topic=f"topic {n}", part=part, area=area, format=k)
        s = q(sql)
    s = s[0]
    if _blocked(c, s["topic"]):
        return None
    notes = "" if s["named"] or s["part"] > 1 else (f"Choose an unusual topic from the area {s['area']}, with a surprising angle, one real object and enough for {memory.PARTS} episodes. "
                                                    f"Avoid overused topics such as {', '.join(memory.topics('explainers')['avoid'])}.")
    return {"named": s, "topic": f"{s['title'] or 'Explainers, new ' + s['topic']} ({s['part']} of {memory.PARTS})", "area": s["area"], "notes": notes}


def _blocked(c, topic: str) -> bool:
    """The first topic is the test. Until the owner approved its three finished films no other topic starts. If he rejects its first episode, the next topic becomes the test."""
    return not c.execute(memory.TOPIC_DONE).fetchone() and bool(c.execute(
        f"SELECT 1 FROM stories s WHERE s.show='explainers' AND s.date IS NOT NULL AND s.topic<>? AND NOT {memory._gone}", (topic,)).fetchone())


def _mend(c) -> None:
    """After a rejected episode. The first one: the topic is dropped. A later one: it is planned again, and the ones after it wait for it."""
    for s in c.execute(f"SELECT s.* FROM stories s WHERE s.show='explainers' AND {memory._gone}").fetchall():
        if s["part"] > 1 and c.execute("SELECT 1 FROM stories WHERE show='explainers' AND topic=? AND part=? AND id>?", (s["topic"], s["part"], s["id"])).fetchone():
            continue                                          # planned again already
        for x in c.execute("SELECT * FROM stories WHERE show='explainers' AND topic=? AND part>? AND dropped=0 AND film_id IS NULL AND NOT EXISTS(SELECT 1 FROM films f WHERE f.row_id=stories.row_id)",
                           (s["topic"], s["part"])).fetchall():
            if x["row_id"]:
                c.execute("INSERT INTO on_hold(row_id,why,at) VALUES(?,'An earlier episode of this topic was rejected.',?)", (x["row_id"], time.time()))
            c.execute("UPDATE stories SET date=NULL, row_id=NULL, dropped=? WHERE id=?", (int(s["part"] == 1), x["id"]))
        if s["part"] > 1:
            memory.add(c, "explainers", topic=s["topic"], part=s["part"], title=s["title"], area=s["area"], lead=s["lead"], format=s["format"], named=s["named"])


def may_start(c, row) -> bool:
    """Asked before a film starts, also for a day the owner put into the calendar himself. No other topic during the test, and no episode before the one it continues is written."""
    if row["show"] != "explainers":
        return True
    s = c.execute("SELECT * FROM stories WHERE row_id=?", (row["id"],)).fetchone()
    if not s:
        return not _blocked(c, "")
    return s["part"] == 1 or bool(c.execute("SELECT 1 FROM stories s JOIN films f ON f.id=s.film_id WHERE s.show='explainers' AND s.topic=? AND s.part=? AND s.written=1 AND f.status NOT IN('writing','rejected','expired')",
                                            (s["topic"], s["part"] - 1)).fetchone())


def plan_days(db, today: date | None = None) -> int:
    """Fills the calendar for the next few days. Days that have a row already are left alone."""
    today, w, n = today or date.today(), week(), 0
    with db.tx() as c:
        p = c.execute("SELECT * FROM daily_plan WHERE id=1").fetchone()
        if not p or not p["running"]:
            return 0
        _mend(c)
        first = max(today, date.fromisoformat(p["first_day"]))
        day = first
        while day <= today + timedelta(w["days_ahead"]):
            for show, x in w["plan"].items():
                if DAYS[day.weekday()] in x["days"] and _add(c, show, str(day)):
                    n += 1
            day += timedelta(1)
    return n


def _add(c, show: str, day: str) -> bool:
    from luxe.calendar import HELD
    if c.execute(f"SELECT 1 FROM calendar_rows WHERE date=? AND show=? AND sample=0 AND id NOT IN({HELD})", (day, show)).fetchone():
        return False
    e = _choose(c, show, day)
    if not e:
        return False
    row = c.execute("INSERT INTO calendar_rows(date,show,topic,languages,platforms,notes) VALUES(?,?,?,'Telugu','YouTube, Instagram',?)", (day, show, e["topic"], e.get("notes") or "")).lastrowid
    if e.get("named"):
        c.execute("UPDATE stories SET date=?, row_id=? WHERE id=?", (day, row, e["named"]["id"]))
    else:
        memory.add(c, show, date=day, row_id=row, type=e.get("type") or "", area=e.get("area") or "", lead=e.get("lead") or "", format=e.get("format") or "", festival=e.get("festival") or "")
    event(c, None, f"planned {e['topic']} for {day}")
    return True


def tick(db) -> None:
    plan_days(db)


# -- the old plan goes aside, and can come back ------------------------------------------------------------------
def start_plan(db, first_day: str | date) -> dict:
    """Puts the films and rows of the old plan on hold and starts the daily plan. Nothing is deleted. undo_plan() brings everything back."""
    try:
        first = date.fromisoformat(str(first_day))
    except ValueError as e:
        raise Refused("Write the first day like 2026-12-29.") from e
    if first < date.today():
        raise Refused("The first day is in the past.")
    now, why = time.time(), "On hold. The old plan was set aside when the new daily plan started."
    with db.tx() as c:
        p = c.execute("SELECT * FROM daily_plan WHERE id=1").fetchone()
        if p and p["running"]:
            raise Refused(f"The daily plan is already running, since {p['first_day']}.")
        old = f"(r.show IN({','.join('?' * len(OLD_SHOWS))}) OR (r.show='movie_reviews' AND r.topic='Dada'))"
        rows = [r["id"] for r in c.execute(f"SELECT r.id FROM calendar_rows r WHERE r.sample=0 AND {old} AND r.id NOT IN(SELECT row_id FROM stories WHERE row_id IS NOT NULL) "
                                           "AND r.id NOT IN(SELECT row_id FROM on_hold WHERE undone IS NULL AND row_id IS NOT NULL)", OLD_SHOWS)]
        films, held = 0, []
        for r in rows:
            fs = c.execute("SELECT * FROM films WHERE row_id=?", (r,)).fetchall()
            if any(f["status"] not in (*OPEN, "rejected", "expired") for f in fs):
                continue                                      # the owner approved this film: it stays where it is
            held.append(r)
            c.execute("INSERT INTO on_hold(row_id,why,at) VALUES(?,?,?)", (r, why, now))
            for f in fs:
                if f["status"] not in OPEN:
                    continue
                films += 1
                c.execute("INSERT INTO on_hold(film_id,was,blocked_why,since,why,at) VALUES(?,?,?,?,?,?)", (f["id"], f["status"], f["blocked_why"], f["since"], why, now))
                # a step that runs at this moment must not finish into a film that is on hold
                c.execute("UPDATE steps SET status='queued', tries=MAX(tries-1,0) WHERE film_id=? AND status='running'", (f["id"],))
                c.execute("UPDATE films SET status='expired', blocked_why='' WHERE id=?", (f["id"],))
                event(c, f["id"], f"expired: {why}")
        memory.fill(c)
        c.execute("INSERT INTO daily_plan(id,first_day,started,running) VALUES(1,?,?,1) ON CONFLICT(id) DO UPDATE SET first_day=excluded.first_day, started=excluded.started, running=1", (str(first), now))
        event(c, None, f"the new daily plan starts on {first}, {films} films and {len(held)} calendar rows of the old plan are on hold")
    return {"first_day": str(first), "films_on_hold": films, "rows_on_hold": len(held), "planned_now": plan_days(db)}


def undo_plan(db) -> dict:
    """Brings the old plan back as it was. New films already started stay; new days not started yet are set aside."""
    now = time.time()
    with db.tx() as c:
        p = c.execute("SELECT * FROM daily_plan WHERE id=1").fetchone()
        if not p or not p["running"]:
            raise Refused("The daily plan is not running, so there is nothing to undo.")
        c.execute("UPDATE daily_plan SET running=0 WHERE id=1")
        back = c.execute("SELECT * FROM on_hold WHERE undone IS NULL AND at=(SELECT started FROM daily_plan WHERE id=1)").fetchall()
        films = 0
        for h in back:
            if h["film_id"]:
                films += 1
                c.execute("UPDATE films SET status=?, blocked_why=?, since=? WHERE id=?", (h["was"], h["blocked_why"], h["since"], h["film_id"]))
                event(c, h["film_id"], f"{h['was'].replace('_', ' ')}: back from on hold")
            c.execute("UPDATE on_hold SET undone=? WHERE id=?", (now, h["id"]))
        idle = c.execute("SELECT * FROM stories WHERE film_id IS NULL AND row_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM films f WHERE f.row_id=stories.row_id)").fetchall()
        for s in idle:
            c.execute("INSERT INTO on_hold(row_id,why,at) VALUES(?,'The daily plan was undone before this day started.',?)", (s["row_id"], now))
            if s["named"] or s["show"] == "explainers":
                c.execute("UPDATE stories SET date=NULL, row_id=NULL WHERE id=?", (s["id"],))
            else:
                c.execute("DELETE FROM stories WHERE id=?", (s["id"],))     # only a reserved place, no story was written
        event(c, None, f"the daily plan was undone, {films} films of the old plan are back")
    return {"films_back": films, "rows_back": sum(1 for h in back if h["row_id"]), "new_days_set_aside": len(idle)}


# -- the message at 9 am ---------------------------------------------------------------------------------------------
def _script(db, film_id: int) -> tuple[dict | None, dict | None]:
    v = db.one("SELECT * FROM versions WHERE film_id=? AND kind='script' ORDER BY number DESC LIMIT 1", film_id)
    p = DATA / v["path"] if v else None
    return v, json.loads(p.read_text()) if p and p.exists() else None


def morning(db, day: str | None = None) -> dict:
    """What goes into the one message at 9 am: the animal story and the Potta Man screenplay of this day. The mail itself is sent elsewhere."""
    day = day or date.today().isoformat()
    ready, missing = [], []
    for show in ("animals", "potta_man"):
        s = db.one("SELECT s.*, f.id film, f.status FROM stories s LEFT JOIN films f ON f.row_id=s.row_id AND f.parent_id IS NULL WHERE s.show=? AND s.date=?", show, day)
        if not s:
            missing.append({"show": show, "show_name": NAMES[show], "why": "Nothing is planned for this day."})
            continue
        v, script = _script(db, s["film"]) if s["film"] else (None, None)
        if not script or s["status"] in ("writing", "planned"):
            why = {"writing": "It is still being written.", "blocked": "The writing stopped and needs a look.", "rejected": "You rejected this story."}.get(s["status"], "The writing has not started yet.")
            missing.append({"show": show, "show_name": NAMES[show], "film_id": s["film"], "episode": s["episode"], "why": why})
            continue
        ready.append({"show": show, "show_name": NAMES[show], "film_id": s["film"], "version_id": v["id"], "episode": s["episode"], "title": script.get("title") or s["title"],
                      "kind": s["type"] or s["area"], "lead": s["lead"], "festival": s["festival"], "needs_yes": s["status"] == "script_wait", "status": s["status"],
                      "link": f"#/film/{s['film']}", "script": script})
    subject = " and ".join(f"{x['show_name']} {x['episode']}" for x in ready)
    return {"date": day, "at": "09:00", "subject": f"Screenplays for today: {subject}" if ready else "No screenplay is ready today", "ready": ready, "missing": missing, "complete": not missing}


# -- what the pages show ------------------------------------------------------------------------------------------------
ORDER = [("planned", "Planned"), ("written", "Screenplay written"), ("yes_script", "Your yes to the screenplay"), ("made", "Film made"), ("yes_final", "Your yes to the film"), ("posted", "Posted")]
AT = {None: 0, "planned": 0, "idea_wait": 0, "writing": 1, "script_wait": 2, "producing": 3, "final_wait": 4, "approved": 5, "in_reserve": 5, "released": 6}


def _steps(status: str | None) -> list[dict]:
    """Six steps with done, now or next. Unclear ones stay next: nothing is called posted unless it was."""
    here = 1 if status in (None, "planned", "idea_wait") else AT.get(status, -1)
    return [{"id": i, "name": n, "state": "done" if k < here else "now" if k == here and status not in (None, "planned", "idea_wait", "approved", "in_reserve") else "next"} for k, (i, n) in enumerate(ORDER)]


def _sentence(s: dict) -> tuple[str, str, str]:
    """state, a plain sentence, what the owner decides."""
    st, due = s["status"], s["date"]
    if not due:
        return "named", ("Episode of a topic that comes later. It has no date yet." if s["show"] == "explainers" else "You named this story. It has no date yet."), ""
    if not st or st == "planned":
        return "planned", f"Planned for {due}. The writing starts by itself.", ""
    return {"writing": ("writing", "The crew is writing the screenplay.", ""), "script_wait": ("script_wait", "The screenplay is ready and waits for you.", "Read the screenplay, then approve it, comment on it or reject it."),
            "producing": ("producing", "You approved the screenplay. The film is being made.", ""), "final_wait": ("final_wait", "The film is ready and waits for you.", "Watch the film, then approve it, comment on it or reject it."),
            "approved": ("ready", "You approved the film. It is being put into the release folder.", ""), "in_reserve": ("ready", "Ready in the release folder. It is not posted: no account is connected yet.", ""),
            "released": ("posted", "Posted.", ""), "blocked": ("blocked", f"Stopped. {s['blocked_why']}".strip(), "Look at why it stopped."),
            "rejected": ("rejected", "You rejected this story. It stays in the memory and does not count.", ""), "expired": ("on_hold", "On hold.", "")}.get(st, (st, st.replace("_", " "), ""))


def _episode(s: dict) -> dict:
    state, text, decide = _sentence(s)
    link = f"#/film/{s['film']}" if s["film"] else ""
    return {**{k: s[k] for k in ("episode", "date", "title", "type", "area", "lead", "place", "problem", "twist", "ending", "punchline", "festival")}, **({"topic": s["topic"], "part": s["part"], "parts": memory.PARTS} if s["show"] == "explainers" else {}), "format": memory.formats()["use"].get(s["format"], {}).get("name", ""), "title": s["title"] or s["row_topic"] or "Story to be written",
            "film_id": s["film"], "state": state, "sentence": text, "needed": decide, "link": link, "steps": _steps(s["status"])}


def _stories(db, show: str) -> list[dict]:
    return db.all("SELECT s.*, r.topic row_topic, f.id film, f.status, f.blocked_why FROM stories s LEFT JOIN calendar_rows r ON r.id=s.row_id LEFT JOIN films f ON (f.id=s.film_id OR (s.film_id IS NULL AND f.row_id=s.row_id AND f.parent_id IS NULL)) "
                  "WHERE s.show=? AND s.dropped=0 ORDER BY s.episode", show)


def _plan(db) -> dict:
    p = db.one("SELECT * FROM daily_plan WHERE id=1")
    held = db.one("SELECT COUNT(film_id) films, COUNT(row_id) n_rows FROM on_hold WHERE undone IS NULL")
    run = bool(p and p["running"])
    return {"running": run, "first_day": p["first_day"] if p else None, "on_hold": {"films": held["films"], "days": held["n_rows"]}, "can_undo": run,
            "sentence": f"The daily plan runs since {p['first_day']}." if run and p["first_day"] <= date.today().isoformat() else f"The daily plan starts on {p['first_day']}." if run else "The daily plan has not started yet."}


def room(db, show: str, q: str = "") -> dict:
    if show not in NAMES:
        raise Refused("There is no such show.")
    t, today = memory.topics(show), date.today().isoformat()
    all_ = [(s, _episode(s)) for s in _stories(db, show)]
    alive = [(s, e) for s, e in all_ if s["date"] and s["status"] not in ("rejected", "expired")]
    n = lambda k, sts: sum(1 for s, _ in alive if (k is None or s[t["by"]] == k) and s["status"] in sts)
    made, late = ("approved", "in_reserve", "released"), ("script_wait", "producing", "final_wait")
    fixed = bool(t.get("target"))
    groups = [{"name": k, "target": v if fixed else None, "made": n(k, made), "in_work": n(k, (*late, "writing", "blocked")), "planned": n(k, (None, "planned"))} for k, v in t["targets"].items()]
    # the nearest one from today on; if there is none, the first one that is not finished
    nxt = next((e for s, e in sorted(alive, key=lambda x: x[0]["date"]) if s["date"] >= today and s["status"] not in made), None) or next((e for s, e in alive if s["status"] not in made), None)
    p = _plan(db)
    waits = show == "explainers" and p["running"] and not db.one(memory.TOPIC_DONE)
    needed = [{"episode": e["episode"], "title": e["title"], "what": e["needed"], "link": e["link"]} for _, e in alive if e["needed"]]
    if not p["running"]:
        then = p["sentence"]
    elif waits:
        then = f"{nxt['title']} is the test topic, in {memory.PARTS} episodes. Other topics start after you approve all {memory.PARTS} films." if nxt else "The next topic will be the test."
    elif needed:
        then = "The next screenplays are written while these wait for you."
    else:
        then = f"The next screenplay is ready by 9 am on {nxt['date']}." if nxt else "The next days are planned by themselves."
    want = memory.words(q)
    stories = [e for s, e in reversed(all_) if not q.strip() or q.strip().lower() in " ".join(str(v) for k, v in e.items() if isinstance(v, str)).lower()
               or (want and want <= memory.words(" ".join(s[k] for k in memory.FIELDS)))]
    return {"show": show, "name": NAMES[show], "what": WHAT[show], "plan": p, "days": week()["plan"][show]["days"], "ready_at": week()["plan"][show]["ready"],
            "next": nxt, "needed": needed, "then": then,
            "progress": {"by": t["by"], "target": t.get("target"), "made": n(None, made), "in_work": n(None, (*late, "writing", "blocked")), "planned": n(None, (None, "planned")), "groups": groups},
            "stories": stories, "stories_total": len(all_)}


def upcoming(today: date | None = None, limit: int = 6) -> list[dict]:
    today = today or date.today()
    chosen = story_days()
    out = []
    for f in festivals():
        if f["date"] >= str(today):
            out.append({"date": f["date"], "name": f["name"], "faith": f["faith"], "moon": f["moon"], "festival_story": f["date"] in chosen, "note": f["note"],
                        "sentence": f"{f['name']} is on {f['date']}" + (", or a day earlier or later, because it depends on seeing the moon." if f["moon"] else ".")})
    return out[:limit]


def router(db) -> APIRouter:
    r = APIRouter()

    @r.get("/rooms")
    def rooms():
        keep = ("show", "name", "what", "days", "ready_at", "next", "needed", "then", "progress")
        return {"plan": _plan(db), "rooms": [{k: x[k] for k in keep} for x in (room(db, s) for s in NAMES)], "festivals": upcoming(limit=4)}

    @r.get("/rooms/{show}")
    def one(show: str, q: str = ""):
        more = {"formats": [{"id": k, "name": v["name"], "shape": v["shape"], "needs": v.get("needs", "")} for k, v in memory.formats()["use"].items()]} if show == "explainers" else {}
        return {**room(db, show, q[:200]), **more, "festivals": upcoming(limit=6) if show == "animals" else []}

    @r.get("/week")
    def week_():
        return {"week": week()["week"], "festivals": upcoming(limit=50), "plan": _plan(db)}

    @r.get("/morning")
    def morning_(day: str = ""):
        try:
            return morning(db, date.fromisoformat(day).isoformat() if day else None)
        except ValueError as e:
            raise Refused("Write the day like 2026-12-29.") from e

    @r.post("/plan/undo")
    def undo():
        return undo_plan(db)

    return r
