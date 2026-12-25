"""What the News Desk shows. GET /news is described in docs/API.md, everything in docs/api/news.md. Every answer says what a thing is, where it stands, what is needed and what comes next."""
from __future__ import annotations

import json
import subprocess
import time

from luxe import core
from luxe.config import DATA
from luxe.db import DB
from news import anchor, channels
from news.db import config, feeds, setup
from news.desk import TIME_RULE, next_bulletin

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
    return {"bulletin": bulletin(db, now), "posts": posts(db, now), "channels": channels.listing(),
            "clock": {"next": due, "list_closes": due - conf["clock"]["list_closes"] * 60, "email_by": due - conf["clock"]["email_by"] * 60, "script_by": due - conf["clock"]["script_by"] * 60, "final_by": due - conf["clock"]["final_by"] * 60},
            "stories": [{"id": s["id"], "title": s["title"], "area": s["area"], "status": status(s), "sources": items.get(s["id"], []), "updated": s["updated"]} for s in stories],
            "drafts": [item(db, f) for f in db.all("SELECT * FROM films WHERE kind IN('post','bulletin') AND status IN('idea_wait','script_wait','final_wait') ORDER BY since, id")],
            "feeds": [{"outlet": f["outlet"], "address": f["url"], "group": f["group"], "works": f["id"] in live and bool(state.get(f["id"], {"ok": 1})["ok"]),
                       "checked": state.get(f["id"], {}).get("checked") or time.mktime(time.strptime(f["checked"], "%Y-%m-%d %H:%M")), "note": feed_note(f, live, state.get(f["id"]))} for f in rows]}


# -- picture posts ------------------------------------------------------------------------------------------
POST_STEPS = (("checked", "Facts checked"), ("written", "Written in three languages"), ("made", "Six pictures made"), ("ready", "Ready"), ("posted", "Posted"))
STOPPED = ("expired", "rejected", "blocked")


def _steps(names: tuple, done: int, stopped: bool = False) -> list[dict]:
    return [{"id": i, "name": n, "state": "done" if k < done else ("stopped" if stopped else "now") if k == done else "next"} for k, (i, n) in enumerate(names)]


def _why(db: DB, f: dict) -> str:
    if f["status"] == "blocked":
        return f["blocked_why"]
    e = db.one("SELECT what FROM events WHERE film_id=? AND what LIKE ? ORDER BY id DESC LIMIT 1", f["id"], f["status"] + "%")
    return e["what"].partition(": ")[2] if e else ""


def _folder(f: dict) -> str | None:
    found = sorted((DATA / "release").glob(f"*_{f['id']}_{f['language']}")) if f["status"] in ("in_reserve", "released") else []
    return str(found[-1]) if found else None


def post(db: DB, f: dict) -> dict:
    v = db.one("SELECT * FROM versions WHERE film_id=? AND kind='final' ORDER BY number DESC LIMIT 1", f["id"])
    s = db.one("SELECT * FROM news_stories WHERE film_id=?", f["id"]) or {}
    meta, have = json.loads(v["meta"]) if v else {}, {r["name"] for r in db.all("SELECT name FROM steps WHERE film_id=? AND status='done'", f["id"])}
    done = 5 if f["status"] == "released" else 4 if f["status"] in ("in_reserve", "approved") else 2 if "standards" in have and f["status"] == "producing" else 1 if "research" in have else 0
    langs = {}
    for x in meta.get("files", []):
        langs.setdefault(x["lang"], {"text": meta["texts"][x["lang"]]})[{"wide": "16:9", "tall": "9:16"}[x["shape"]]] = "/files/" + x["file"]
    stopped = f["status"] in STOPPED
    return {"id": f["id"], "title": f["title"], "area": s.get("area", ""), "status": f["status"], "state": channels.state(f["status"]), "why": _why(db, f) if stopped else "", "at": v["made_at"] if v else f["since"],
            "steps": _steps(POST_STEPS, done, stopped), "languages": langs, "folder": _folder(f), "links": meta.get("links", []), "checks": json.loads(v["checks"]) if v else [],
            "photo": {k: meta["photo"][k] for k in ("name", "credit", "page")} if meta.get("photo") else None, "can_pull_back": f["status"] not in ("released", "rejected", "expired"),
            "needs_you": "" if f["status"] != "final_wait" else "Look at it and decide.",
            "next": {"in_reserve": "Post it by hand from its folder. When Instagram is connected, it goes out by itself.", "released": "Nothing more to do.", "expired": "Nothing. The desk takes the next good story.",
                     "rejected": "Nothing. It stays out.", "blocked": "Nothing goes out. The reason is shown."}.get(f["status"], "It finishes by itself, usually within some minutes.")}


def posts(db: DB, now: float) -> dict:
    """The posts of today, newest first, and what the hour is doing."""
    conf, start = config(), time.mktime((*time.localtime(now)[:3], 0, 0, 0, 0, 0, -1))
    rows = [post(db, f) for f in db.all("SELECT * FROM films WHERE kind='post' AND (since>=? OR due=?) ORDER BY id DESC", start, time.strftime("%Y-%m-%d", time.localtime(now)))]
    ready = [x for x in rows if x["status"] in ("in_reserve", "released")]
    left = db.one("SELECT COUNT(*) n FROM news_stories WHERE status='verified' AND film_id IS NULL AND score>=? AND updated>=?", conf["min_score"], now - conf["max_age_hours"] * 3600)["n"]
    return {"today": [x for x in rows if x["status"] not in STOPPED], "left_out": [{"id": x["id"], "title": x["title"], "state": x["state"], "why": x["why"]} for x in rows if x["status"] in STOPPED],
            "ready": len(ready), "good_stories_waiting": left, "next_at": (int(now) // 3600 + 1) * 3600 if time.localtime(now).tm_gmtoff % 3600 == 0 else start + (int(now - start) // 3600 + 1) * 3600,
            "note": "Every hour the most important new story becomes one post. No approval is needed. Nothing is posted by the program while no account is connected."}


# -- the bulletin -------------------------------------------------------------------------------------------
B_STEPS = (("list", "Stories chosen"), ("script", "Script checked"), ("film", "Film made"), ("checks", "Anchor and copyright checked"), ("you", "Emailed to you"), ("out", "Goes out"))


def bulletin(db: DB, now: float) -> dict:
    conf, due = config(), next_bulletin(now)
    key, at, c = due.strftime("%Y-%m-%d %H:%M"), due.timestamp(), conf["clock"]
    f = db.one("SELECT * FROM films WHERE kind='bulletin' AND due=?", key)
    ok, why = anchor.ready()
    out = {"name": "Morning bulletin" if due.hour < 12 else "Night bulletin", "covers": "9 pm to 9 am" if due.hour < 12 else "9 am to 9 pm", "id": f and f["id"], "goes_out_at": at, "email_by": at - c["email_by"] * 60,
           "list_closes": at - c["list_closes"] * 60, "decide_until": at, "anchor_ready": ok, "stories": [], "video": None, "checks": [], "text": "", "folder": None, "needs_you": ""}
    hour = lambda t: time.strftime("%I:%M %p", time.localtime(t)).lstrip("0").lower()
    if not f:
        rows = db.all("SELECT id,title,area,score FROM news_stories WHERE status='verified' AND score>=? AND updated>=? ORDER BY score DESC LIMIT 8", conf["min_score"] - 10, at - 12 * 3600 - c["list_closes"] * 60)
        state = ("stopped", why) if not ok else ("planned", f"The stories are collected until {hour(out['list_closes'])}.") if now < out["list_closes"] else ("no_stories", "There are fewer than three good stories, so there is no bulletin this time.")
        return {**out, "state": state[0], "say": state[1], "candidates": rows, "steps": _steps(B_STEPS, 0, state[0] != "planned"),
                "next": f"The film is emailed to you by {hour(out['email_by'])}." if state[0] == "planned" else "The hourly picture posts go on. The next try is for the bulletin after this one.",
                "last": last_bulletin(db, key)}
    v = db.one("SELECT * FROM versions WHERE film_id=? AND kind='final' ORDER BY number DESC LIMIT 1", f["id"])
    script, meta = db.one("SELECT 1 FROM versions WHERE film_id=? AND kind='script'", f["id"]), json.loads(v["meta"]) if v else {}
    spoke = db.one("SELECT decision FROM approvals WHERE film_id=? AND decided_by='owner' AND kind='final' ORDER BY id DESC LIMIT 1", f["id"])
    s = f["status"]
    say, need, nxt, done = {
        "writing": ("The script is being written and checked.", "", f"The film is emailed to you by {hour(out['email_by'])}.", 1),
        "script_wait": ("The script did not pass its news checks by itself.", "Read the script and decide.", "Without your yes there is no bulletin.", 1),
        "producing": ("The film is being made.", "", f"It is emailed to you by {hour(out['email_by'])}.", 2),
        "final_wait": (("The changed film is ready.", "Say yes. After your comment it goes out only with your yes.", "Nothing goes out without your yes.", 4) if spoke and spoke["decision"] != "approve" else
                       ("The film is ready and waits for your answer.", "Approve it, reject it or write a comment. You may also do nothing.", f"If you do not answer, it goes out at {hour(at)}.", 4)),
        "approved": ("Ready.", "", f"It goes out at {hour(at)}.", 5), "in_reserve": (channels.READY + ".", "", "Post it by hand from its folder at its time, until YouTube is connected.", 5), "released": ("Posted.", "", "Nothing more to do.", 6),
        "rejected": ("You stopped it. It does not go out.", "", "The next bulletin is made as planned.", 4), "expired": ("It was left out. " + _why(db, f), "", "The next bulletin is made as planned.", 1),
        "blocked": (f["blocked_why"], "", "It does not go out like this. The picture posts go on.", 3 if v else 2)}.get(s, ("Next in line.", "", "It starts by itself.", 0))
    return {**out, "state": s, "say": say, "needs_you": need, "next": nxt, "steps": _steps(B_STEPS, done, s in STOPPED),
            "stories": db.all("SELECT l.part, l.seconds, s.id, s.title, s.area FROM news_lineups l JOIN news_stories s ON s.id=l.story_id WHERE l.film_id=? ORDER BY pos", f["id"]), "has_script": bool(script),
            "version_id": v and v["id"], "video": {k: "/files/" + p for k, p in meta.get("editions", {}).items()} or None, "timeline": meta.get("timeline", []), "text": meta.get("caption", ""),
            "checks": json.loads(v["checks"]) if v else [], "folder": _folder(f), "how": how(db, f["id"]), "last": last_bulletin(db, key)}


def how(db: DB, film_id: int) -> str:
    """Who let it out, in the plain truth."""
    a = db.one("SELECT * FROM approvals WHERE film_id=? AND kind='final' AND decision='approve' ORDER BY id DESC LIMIT 1", film_id)
    return "" if not a else "You approved it" if a["decided_by"] == "owner" else "It " + TIME_RULE if a["decided_by"] == "time rule" else "Passed its checks"


def last_bulletin(db: DB, before: str) -> dict | None:
    f = db.one("SELECT * FROM films WHERE kind='bulletin' AND due<? ORDER BY due DESC LIMIT 1", before)
    return f and {"id": f["id"], "title": f["title"], "due": f["due"], "state": channels.state(f["status"]), "why": _why(db, f) if f["status"] in STOPPED else "", "how": how(db, f["id"])}


def router(db: DB):
    """The desk's own addresses, under /api. luxe/server.py has to include this router."""
    from fastapi import APIRouter
    r = APIRouter()
    setup(db)

    def item_(i: int) -> dict:
        f = db.one("SELECT * FROM films WHERE id=? AND kind IN('post','bulletin')", i)
        if not f:
            raise core.Refused("There is no such news item.")
        return f

    @r.get("/news/posts")
    def posts_():
        return posts(db, time.time())

    @r.get("/news/posts/{i}")
    def post_(i: int):
        f = item_(i)
        if f["kind"] != "post":
            raise core.Refused("This is a bulletin, not a picture post.")
        return post(db, f)

    @r.get("/news/bulletin")
    def bulletin_():
        return bulletin(db, time.time())

    @r.get("/news/channels")
    def channels_():
        return {"channels": channels.listing()}

    @r.post("/news/{i}/open")
    def open_(i: int):
        """Opens the ready folder in the Finder of this Mac."""
        folder = _folder(item_(i))
        if not folder:
            raise core.Refused("This item has no ready folder yet.")
        subprocess.run(["/usr/bin/open", folder], check=False, timeout=20)
        return {"ok": True, "folder": folder}

    @r.post("/news/{i}/post/{channel}")
    def send(i: int, channel: str):
        return {"ok": True, "address": channels.post(db, item_(i)["id"], channel)}

    return r
