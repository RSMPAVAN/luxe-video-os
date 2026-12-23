"""The News Editor's rules in plain code: which stories become posts today, and when a bulletin starts. No AI here."""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from luxe import core, packs
from luxe.db import DB
from news import grouping
from news.db import config, feeds

PARTS = [("main", 70), ("andhra", 55), ("telangana", 55), ("india", 45), ("world", 35)]     # seconds, from section 4 of the design
OPENING, CLOSE = 25, 15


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


def start_posts(db: DB, now: float | None = None) -> list[int]:
    """Starts posts for the most important new stories, inside the daily numbers in config.yaml."""
    if "news" not in packs.ENGINES:                           # the core does not know this show yet
        return []
    now, conf, made, by_id = now or time.time(), config(), [], {f["id"]: f for f in feeds()}
    with db.tx() as c:
        # a story the Verifier stopped also used Claude, so it counts
        today = [r["area"] for r in c.execute("SELECT s.area FROM events e JOIN films f ON f.id=e.film_id JOIN news_stories s ON s.film_id=f.id "
                                              "WHERE f.kind='post' AND e.what='planned' AND e.at>=?", (_day_start(now),))]
        waiting = c.execute("SELECT COUNT(*) FROM films WHERE kind='post' AND status IN('planned','writing','producing','final_wait')").fetchone()[0]
        for s in c.execute("SELECT * FROM news_stories WHERE status='verified' AND film_id IS NULL AND score>=? AND updated>=? ORDER BY score DESC, updated DESC",
                           (conf["min_score"], now - conf["max_age_hours"] * 3600)).fetchall():
            if len(today) >= conf["stories_per_day"] or waiting >= conf["waiting_max"]:
                break
            if today.count(s["area"]) >= conf["per_area_per_day"]:
                continue
            if not still_safe(c, dict(s), by_id):
                continue
            i = start_post(c, dict(s), now)
            today.append(s["area"])
            waiting += 1
            made.append(i)
    return made


def next_bulletin(now: float, conf: dict | None = None) -> datetime:
    clock = (conf or config())["clock"]
    t = datetime.fromtimestamp(now)
    times = [(t + timedelta(days=d)).replace(hour=int(h[:2]), minute=int(h[3:]), second=0, microsecond=0) for d in (0, 1) for h in clock["next"]]
    return min(x for x in times if x > t)


def line_up(c, now: float, since: float) -> list[dict]:
    """Which story goes where, by importance. An empty part stays empty: we never fill time with a weak story."""
    conf, out, used = config(), [], set()
    rows = [dict(r) for r in c.execute("SELECT * FROM news_stories WHERE status='verified' AND score>=? AND updated>=? ORDER BY score DESC, updated DESC", (conf["min_score"] - 10, since))]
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
    """At 7:15 the story list closes and the script starts. force is for tests and practice runs."""
    conf, now = config(), now or time.time()
    if "news_bulletin" not in packs.ENGINES or not (conf["bulletins"] or force):
        return None
    from news import bulletin
    due = next_bulletin(now, conf)
    if not force and due.timestamp() - now > conf["clock"]["list_closes"] * 60:
        return None
    key = due.strftime("%Y-%m-%d %H:%M")
    with db.tx() as c:
        if c.execute("SELECT 1 FROM films WHERE kind='bulletin' AND due=?", (key,)).fetchone():
            return None
        lines = line_up(c, now, now - 14 * 3600)
        if len(lines) < 3:
            return None
        careful = [c.execute("SELECT careful FROM news_stories WHERE id=?", (x["story"],)).fetchone()[0] for x in lines]
        from news.words import merge_careful
        i = core.new_film(c, kind="bulletin", show="bulletin", title=f"News Bulletin, {due.strftime('%d %b, %I %p').replace(' 0', ' ')}", due=key, careful=merge_careful(*careful))
        for n, x in enumerate(lines, 1):
            c.execute("INSERT INTO news_lineups(film_id,pos,part,story_id,seconds) VALUES(?,?,?,?,?)", (i, n, x["part"], x["story"], x["seconds"]))
        core.start_round(c, i, "writing", bulletin.WRITING, new_round=False)
    return i
