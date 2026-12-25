"""The News Editor's rules in plain code: which stories become posts today, and when a bulletin starts. No AI here."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta

from luxe import core, packs
from luxe.db import DB, event
from news import grouping
from news.db import CLOSE, OPENING, PARTS, config, feeds  # noqa: F401 - the parts are looked up here by others


def _day_start(now: float) -> float:
    return datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def start_post(c, s: dict, now: float) -> int:
    from news import post
    i = core.new_film(c, kind="post", show="news", title=s["title"], due=time.strftime("%Y-%m-%d", time.localtime(now)), careful=s["careful"])
    c.execute("UPDATE news_stories SET film_id=? WHERE id=?", (i, s["id"]))
    core.start_round(c, i, "writing", post.RESEARCH, new_round=False)
    return i


def still_safe(c, s: dict, by_id: dict) -> bool:
    """Looked at again at the moment of starting, because the rules may be newer than the story."""
    items = [dict(r) for r in c.execute("SELECT * FROM news_items WHERE story_id=?", (s["id"],))]
    kind, why = grouping.safe_subject(items, by_id) if items else ("", "Left out: no reports")
    if not kind:
        c.execute("UPDATE news_stories SET status='blocked', why=? WHERE id=?", (why, s["id"]))
    return bool(kind)


OUT = ("expired", "rejected", "blocked")


def told_already(c, s: dict, now: float, days: float) -> int:
    """The number of a story we already made a post of that is about the same event, or 0. Two reports of one event can end up as two stories."""
    mine = [grouping.prepare(dict(r)) for r in c.execute("SELECT * FROM news_items WHERE story_id=?", (s["id"],))]
    theirs: dict[int, list] = {}
    for r in c.execute("SELECT i.* FROM news_items i JOIN news_stories s ON s.id=i.story_id JOIN films f ON f.id=s.film_id WHERE s.id<>? AND f.kind='post' AND f.status NOT IN('expired','rejected','blocked') "
                       "AND s.updated>? ORDER BY i.at", (s["id"], now - days * 86400)):
        theirs.setdefault(r["story_id"], []).append(grouping.prepare(dict(r)))
    if not mine or not theirs:
        return 0
    w = grouping.Weights([x["keys"] for m in theirs.values() for x in m] + [x["keys"] for x in mine])
    conf = {**config(), "window_hours": days * 24}
    return next((k for x in mine if (k := grouping.best(x, theirs, w, conf))), 0)


def start_posts(db: DB, now: float | None = None) -> list[int]:
    """At least one new picture post every hour when there is a good story: the most important one, but spread over areas and subjects. Inside the numbers in config.yaml."""
    if "news" not in packs.ENGINES:                           # the core does not know this show yet
        return []
    now, conf, made, by_id = now or time.time(), config(), [], {f["id"]: f for f in feeds()}
    hour = datetime.fromtimestamp(now).replace(minute=0, second=0, microsecond=0).timestamp()
    with db.tx() as c:
        rows = [dict(r) for r in c.execute("SELECT s.id, s.area, f.status, e.at FROM events e JOIN films f ON f.id=e.film_id JOIN news_stories s ON s.film_id=f.id WHERE f.kind='post' AND e.what='planned' AND e.at>=?",
                                           (min(_day_start(now), hour),))]
        subject = lambda sid: grouping.safe_subject([dict(r) for r in c.execute("SELECT * FROM news_items WHERE story_id=?", (sid,))], by_id)
        # a story the Verifier stopped also used Claude: it counts as a try, but the hour stays open for the next one
        day = [r for r in rows if r["at"] >= _day_start(now)]
        good, areas, subjects = [r for r in day if r["status"] not in OUT], [r["area"] for r in day if r["status"] not in OUT], [subject(r["id"])[0] for r in day if r["status"] not in OUT]
        this = [r for r in rows if r["at"] >= hour]
        room = conf["posts_per_hour"] - sum(r["status"] not in OUT for r in this)
        tries = min(conf["tries_per_hour"] - len(this), conf["tries_per_day"] - len(day), conf["stories_per_day"] - len(good))
        waiting = c.execute("SELECT COUNT(*) FROM films WHERE kind='post' AND status IN('planned','writing','producing','final_wait')").fetchone()[0]
        room = min(room, tries, conf["waiting_max"] - waiting)
        found = []
        if room > 0:
            for s in c.execute("SELECT * FROM news_stories WHERE status='verified' AND film_id IS NULL AND score>=? AND updated>=? ORDER BY score DESC, updated DESC LIMIT 80",
                               (conf["min_score"], now - conf["max_age_hours"] * 3600)).fetchall():
                if still_safe(c, dict(s), by_id):
                    found.append({**dict(s), "subject": subject(s["id"])[0]})
        while room > 0 and found:
            # importance first; every post of today on the same subject or area makes a story a little less urgent
            s = max(found, key=lambda s: (s["score"] - 7 * subjects.count(s["subject"]) - 3 * areas.count(s["area"]), s["updated"]))
            found.remove(s)
            if areas.count(s["area"]) >= conf["per_area_per_day"] or subjects.count(s["subject"]) >= conf["per_subject_per_day"]:
                continue
            if old := told_already(c, s, now, conf["same_story_days"]):
                c.execute("UPDATE news_stories SET status='blocked', why=?, held_with=999 WHERE id=?", (f"Left out: we already posted this (story {old})", s["id"]))
                continue
            made.append(start_post(c, s, now))
            areas.append(s["area"])
            subjects.append(s["subject"])
            room -= 1
    return made


def next_bulletin(now: float, conf: dict | None = None) -> datetime:
    clock = (conf or config())["clock"]
    t = datetime.fromtimestamp(now)
    times = [(t + timedelta(days=d)).replace(hour=int(h[:2]), minute=int(h[3:]), second=0, microsecond=0) for d in (0, 1) for h in clock["next"]]
    return min(x for x in times if x > t)


def covers(due: datetime, conf: dict) -> tuple[float, float]:
    """The hours a bulletin tells about: from the closing of the last story list to the closing of this one, so nothing falls between two bulletins.
    In the owner's words: the morning covers 9 pm to 9 am, and what comes after the email goes into the next one."""
    end = due.timestamp() - conf["clock"]["list_closes"] * 60
    return end - 12 * 3600, end


def line_up(c, now: float, since: float) -> list[dict]:
    """Which story goes where, by importance. An empty part stays empty: we never fill time with a weak story, and never tell one in two bulletins."""
    conf, out, used = config(), [], set()
    rows = [dict(r) for r in c.execute("SELECT * FROM news_stories WHERE status='verified' AND score>=? AND updated>=? AND id NOT IN(SELECT l.story_id FROM news_lineups l JOIN films f ON f.id=l.film_id "
                                        "WHERE f.status NOT IN('expired','rejected','blocked')) ORDER BY score DESC, updated DESC", (conf["min_score"] - 10, since))]
    by_id = {f["id"]: f for f in feeds()}
    rows = [s for s in rows if still_safe(c, s, by_id)]
    for part, seconds in PARTS:
        fit = [s for s in rows if s["id"] not in used and (part == "main" or s["area"] == part or part == "india" and s["area"] == "central")]
        take = fit[:1] if part in ("main", "world") else fit[:2]
        for s in take:
            used.add(s["id"])
            out.append({"part": part, "story": s["id"], "seconds": seconds // len(take)})
    return out


def start_bulletin(db: DB, now: float | None = None, force: bool = False) -> int | None:
    """At 6:30 the story list closes and the script starts, so that the film is ready and emailed by 8. force is for tests and practice runs."""
    conf, now = config(), now or time.time()
    if "news_bulletin" not in packs.ENGINES or not (conf["bulletins"] or force):
        return None
    from news import anchor, bulletin
    due = next_bulletin(now, conf)
    if not force and (due.timestamp() - now > conf["clock"]["list_closes"] * 60 or not anchor.ready()[0]):
        return None                                           # without an anchor that moves, a script would use Claude for nothing. The screen says so
    key = due.strftime("%Y-%m-%d %H:%M")
    with db.tx() as c:
        if c.execute("SELECT 1 FROM films WHERE kind='bulletin' AND due=?", (key,)).fetchone():
            return None
        lines = line_up(c, now, now - 14 * 3600 if force else covers(due, conf)[0])
        if len(lines) < 3:
            return None
        careful = [c.execute("SELECT careful FROM news_stories WHERE id=?", (x["story"],)).fetchone()[0] for x in lines]
        from news.words import merge_careful
        i = core.new_film(c, kind="bulletin", show="bulletin", title=f"News Bulletin, {due.strftime('%d %b, %I %p').replace(' 0', ' ')}", due=key, careful=merge_careful(*careful))
        _write_line_up(c, i, lines)
        core.start_round(c, i, "writing", bulletin.WRITING, new_round=False)
    return i


def _write_line_up(c, film_id: int, lines: list[dict]) -> None:
    c.execute("DELETE FROM news_lineups WHERE film_id=?", (film_id,))
    for n, x in enumerate(lines, 1):
        c.execute("INSERT INTO news_lineups(film_id,pos,part,story_id,seconds) VALUES(?,?,?,?,?)", (film_id, n, x["part"], x["story"], x["seconds"]))


# -- after the email ----------------------------------------------------------------------------------------
TIME_RULE = "went out by the time rule: no answer by its time"


def _final(c, film_id: int) -> dict | None:
    return core.latest(c, film_id, "final")


def major_news(db: DB, now: float) -> int | None:
    """News after the email goes into the next bulletin, unless it is major. Then the story leads this one, as long as there is time to make the film again."""
    from news import bulletin
    conf, by_id = config(), {f["id"]: f for f in feeds()}
    with db.tx() as c:
        for f in c.execute("SELECT * FROM films WHERE kind='bulletin' AND status='final_wait'").fetchall():
            due, v = _time(f["due"]), _final(c, f["id"])
            if now > due - conf["clock"]["major_until"] * 60 or c.execute("SELECT 1 FROM news_majors WHERE film_id=?", (f["id"],)).fetchone() or _he_spoke(c, f["id"]):
                continue
            for s in c.execute("SELECT * FROM news_stories WHERE status='verified' AND score>=? AND first_at>=? AND id NOT IN(SELECT story_id FROM news_lineups) ORDER BY score DESC", (conf["major_score"], v["made_at"])).fetchall():
                if not still_safe(c, dict(s), by_id) or s["careful"]:
                    continue
                old = [{"part": r["part"], "story": r["story_id"], "area": r["area"]} for r in c.execute("SELECT l.part,l.story_id,s.area FROM news_lineups l JOIN news_stories s ON s.id=l.story_id WHERE l.film_id=? ORDER BY pos", (f["id"],))]
                for x in old:                                 # the story that led goes to the part of its own area
                    x["part"] = {"central": "india"}.get(x["area"], x["area"]) if x["part"] == "main" else x["part"]
                lines = [{"part": "main", "story": s["id"], "seconds": dict(PARTS)["main"]}]
                for part, sec in PARTS[1:]:
                    take = [x for x in old if x["part"] == part][:1 if part == "world" else 2]
                    lines += [{"part": part, "story": x["story"], "seconds": sec // len(take)} for x in take]
                _write_line_up(c, f["id"], lines)
                c.execute("INSERT INTO news_majors(film_id,story_id,at) VALUES(?,?,?)", (f["id"], s["id"], now))
                event(c, f["id"], f"Major news after the email, the bulletin is made again: {s['title'][:120]}")
                core.start_round(c, f["id"], "writing", bulletin.WRITING)
                return f["id"]
    return None


def _he_spoke(c, film_id: int) -> bool:
    """He said no or wrote a comment to this bulletin. From then on only his own yes sends it out."""
    return bool(c.execute("SELECT 1 FROM approvals WHERE film_id=? AND decided_by='owner' AND decision<>'approve'", (film_id,)).fetchone())


def _time(due: str) -> float:
    return time.mktime(time.strptime(due, "%Y-%m-%d %H:%M"))


def keep_the_old_one(db: DB, now: float) -> None:
    """The new version with the major story is not ready in time: the version he got by email goes out, and the story leads the next bulletin."""
    with db.tx() as c:
        for m in c.execute("SELECT m.*, f.due FROM news_majors m JOIN films f ON f.id=m.film_id WHERE m.left_out=0 AND f.status IN('writing','producing','blocked')").fetchall():
            v, script = _final(c, m["film_id"]), core.latest(c, m["film_id"], "script")
            if now < _time(m["due"]) or not v or not v["checks_ok"] or not c.execute("SELECT 1 FROM approvals WHERE version_id=? AND decision='approve'", (script["id"],)).fetchone():
                continue
            c.execute("UPDATE steps SET status='failed', error='not ready in time' WHERE film_id=? AND status IN('queued','running')", (m["film_id"],))
            c.execute("DELETE FROM news_lineups WHERE film_id=? AND story_id=?", (m["film_id"], m["story_id"]))
            c.execute("UPDATE news_majors SET left_out=1 WHERE film_id=?", (m["film_id"],))
            core.set_status(c, m["film_id"], "final_wait", "the version with the major story was not ready in time, the emailed one is used")


def time_rule(db: DB, now: float) -> list[int]:
    """The owner did not answer: the bulletin goes out at its time through core.by_time, which writes it down as the time rule, never as his approval.
    The triggers in news/db.py hold the same limits, so another caller of core.by_time cannot go around them."""
    conf, out = config(), []
    for f in db.all("SELECT * FROM films WHERE kind='bulletin' AND status='final_wait' AND due IS NOT NULL ORDER BY due"):
        due = _time(f["due"])
        if now < due:
            continue
        with db.tx() as c:
            v, spoke = _final(c, f["id"]), _he_spoke(c, f["id"])
            if now > due + conf["too_late_hours"] * 3600:
                core.set_status(c, f["id"], "expired", "It is too late for this news")
                continue
        if spoke or now < v["made_at"] + conf["owner_minutes"] * 60:
            continue
        try:
            core.by_time(db, f["id"], datetime.fromtimestamp(now))
            out.append(f["id"])
        except core.Refused as e:                             # a check, a changed file or the database said no: it keeps waiting for him, and the reason is written down once
            why = f"did not go out by itself: {e}"
            with db.tx() as c:
                if not c.execute("SELECT 1 FROM events WHERE film_id=? AND what=?", (f["id"], why)).fetchone():
                    event(c, f["id"], why)
    return out


def clock(db: DB, now: float | None = None) -> None:
    now = now or time.time()
    major_news(db, now)
    keep_the_old_one(db, now)
    time_rule(db, now)
