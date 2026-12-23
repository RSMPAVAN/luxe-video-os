"""What the News Desk screen shows. The shape is fixed in docs/API.md, GET /news."""
from __future__ import annotations

import time

from luxe.db import DB
from news.db import config, feeds, setup
from news.desk import next_bulletin

WAITING = ("idea_wait", "script_wait", "final_wait")


def status(s: dict) -> str:
    """watching, verified, blocked, waiting or published. An approved post that is not out yet still reads verified."""
    if s["film"] in WAITING:
        return "waiting"
    if s["film"] == "released":
        return "published"
    if s["film"] == "blocked":
        return "blocked"
    return s["status"]


def feed_note(f: dict, live: set[str], state: dict | None) -> str:
    if f["id"] in live:
        return (state or {}).get("note") or f.get("note", "")
    if not f.get("works"):
        return "Off. " + (f["terms_note"] if f["terms_note"].startswith(("No feed", "The site refuses", "The feed page", "Feed holds", "The file opens")) else f.get("note", ""))
    return "Off. " + f["terms_note"]


def screen(db: DB, now: float | None = None) -> dict:
    from luxe.server import item
    from news.collector import live as live_feeds
    setup(db)
    now, conf, rows = now or time.time(), config(), feeds()
    due, by_id = next_bulletin(now, conf).timestamp(), {f["id"]: f for f in rows}
    stories = db.all("SELECT s.*, f.status film FROM news_stories s LEFT JOIN films f ON f.id=s.film_id WHERE s.updated>? OR f.status IN('final_wait','blocked') "
                     "ORDER BY f.status='final_wait' DESC, s.status='blocked', s.score DESC, s.updated DESC LIMIT 60", now - 36 * 3600)
    items: dict[int, list] = {}
    if stories:
        for r in db.all(f"SELECT * FROM news_items WHERE story_id IN({','.join(str(s['id']) for s in stories)}) ORDER BY at DESC"):
            f = by_id.get(r["feed"], {})
            items.setdefault(r["story_id"], []).append({"outlet": f.get("outlet", r["feed"]), "title": r["title"], "link": r["link"], "at": r["at"], "official": bool(f.get("official"))})
    live, state = {f["id"] for f in live_feeds(rows, conf)}, {r["id"]: r for r in db.all("SELECT * FROM news_feeds")}
    return {"clock": {"next": due, "script_by": due - conf["clock"]["script_by"] * 60, "final_by": due - conf["clock"]["final_by"] * 60},
            "stories": [{"id": s["id"], "title": s["title"], "area": s["area"], "status": status(s), "sources": items.get(s["id"], []), "updated": s["updated"]} for s in stories],
            "drafts": [item(db, f) for f in db.all("SELECT * FROM films WHERE kind IN('post','bulletin') AND status IN('idea_wait','script_wait','final_wait') ORDER BY since, id")],
            "feeds": [{"outlet": f["outlet"], "address": f["url"], "group": f["group"], "works": f["id"] in live and bool(state.get(f["id"], {"ok": 1})["ok"]),
                       "checked": state.get(f["id"], {}).get("checked") or time.mktime(time.strptime(f["checked"], "%Y-%m-%d %H:%M")), "note": feed_note(f, live, state.get(f["id"]))} for f in rows]}
