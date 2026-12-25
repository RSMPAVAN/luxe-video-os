"""Collects headlines from the feeds that passed the tester. Plain code, no AI, no full articles."""
from __future__ import annotations

import calendar
import hashlib
import html
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime

import feedparser
import httpx

from luxe.db import DB
from news.db import config, feeds

log = logging.getLogger("luxe.news")
logging.getLogger("httpx").setLevel(logging.WARNING)           # one line for every feed every ten minutes fills the log
AGENT = "LuxeNewsDesk/1.0 (feed reader; plain HTTP client)"
WIRE = re.compile(r"(?:^|[\s(\[,/–—-])(PTI|ANI|UNI|IANS|Reuters|AFP|AP|పీటీఐ|ఏఎన్ఐ|యూఎన్ఐ)(?=[)\],:/–—]|\s*[-–—:]|\.?$)")
WIRE_EN = {"పీటీఐ": "PTI", "ఏఎన్ఐ": "ANI", "యూఎన్ఐ": "UNI"}


def live(all_feeds: list[dict] | None = None, conf: dict | None = None) -> list[dict]:
    ok = {"open", "silent"} | ({"personal"} if (conf or config())["allow_personal_terms"] else set())
    return [f for f in (feeds() if all_feeds is None else all_feeds) if f.get("works") and f["terms"] in ok]


def clean(s: str, n: int = 400) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(s or "")))
    s = re.sub(r"[\x00-\x1f\x7f\u200b\u2028-\u202e\u2060-\u206f\ufeff]", " ", s)
    s = re.sub(r"\s+", " ", re.sub(r"The post .{0,300}? appeared first on .*$", "", s)).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def _ndma(body: str) -> list[dict]:
    """NDMA's feed arrives as a web page with one <dd> link and one time for each alert."""
    out = []
    for link, title, when in re.findall(r'<dd>\s*<a href="([^"]+)">(.*?)</a>\s*</dd>\s*<dt>.*?<span class="comments">([^<]*)</span>', body, re.S):
        try:
            at = parsedate_to_datetime(when.strip()).timestamp()
        except (ValueError, TypeError):
            continue
        out.append({"title": clean(title, 300), "link": html.unescape(link), "summary": "", "at": at, "guid": html.unescape(link)})
    return out


HINDI = re.compile(r"[\u0900-\u0963\u0966-\u097f]")            # the desk reads Telugu and English only


def parse(feed: dict, body: bytes, now: float) -> list[dict]:
    if feed.get("format") == "ndma":
        return [x for x in _ndma(body.decode("utf-8", "replace")) if not HINDI.search(x["title"])]
    out = []
    for e in feedparser.parse(body).entries[:120]:
        title, link = clean(e.get("title", ""), 300), (e.get("link") or "").strip()
        if not title or HINDI.search(title) or not link.startswith(("http://", "https://")):
            continue
        t = e.get("published_parsed") or e.get("updated_parsed")
        at = min(calendar.timegm(t), now) if t else now       # PIB gives no time: the time we first saw it
        summary = clean(e.get("summary", ""))
        m = WIRE.search(" ".join((e.get("author", ""), summary[:60], summary[-40:])))
        out.append({"title": title, "link": link, "summary": "" if summary == title else summary, "at": at, "guid": e.get("id") or link,
                    "agency": WIRE_EN.get(m[1], m[1]) if m else ""})
    return out


def fetch(client: httpx.Client, f: dict, state: dict) -> dict:
    h = {k: v for k, v in (("If-None-Match", state.get("etag")), ("If-Modified-Since", state.get("modified"))) if v}
    try:
        r = client.get(f["url"], headers=h)
    except httpx.HTTPError as e:
        return {"feed": f, "error": f"{type(e).__name__}: {e}"[:200]}
    if r.status_code == 304:
        return {"feed": f, "same": True}
    if r.status_code != 200:
        wait = r.headers.get("retry-after", "")
        return {"feed": f, "error": f"HTTP {r.status_code}", "wait": int(wait) if wait.isdigit() else 0}
    return {"feed": f, "body": r.content, "etag": r.headers.get("etag"), "modified": r.headers.get("last-modified")}


def client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": AGENT}, timeout=25, follow_redirects=True)


def store(db: DB, f: dict, items: list[dict], now: float) -> int:
    """New items only. An item whose headline changed is updated, and the change is written in the story's log."""
    new = 0
    oldest = now - config()["window_hours"] * 3600
    with db.tx() as c:
        for x in items:
            if x["at"] < oldest:
                continue
            guid = hashlib.sha256(x["guid"].encode()).hexdigest()[:24]
            old = c.execute("SELECT * FROM news_items WHERE feed=? AND guid=?", (f["id"], guid)).fetchone()
            if not old:
                c.execute("INSERT INTO news_items(feed,guid,title,link,summary,at,got,agency) VALUES(?,?,?,?,?,?,?,?)",
                          (f["id"], guid, x["title"], x["link"], x["summary"], x["at"], now, x.get("agency", "")))
                new += 1
            elif (old["title"], old["summary"]) != (x["title"], x["summary"]):
                c.execute("UPDATE news_items SET title=?, summary=? WHERE id=?", (x["title"], x["summary"], old["id"]))
                if old["story_id"]:
                    c.execute("INSERT INTO news_story_log(story_id,at,title,what) VALUES(?,?,?,?)",
                              (old["story_id"], now, old["title"], f"{f['outlet']} changed its headline or summary. Before: {old['title']} {old['summary']}"))
                    c.execute("UPDATE news_stories SET updated=? WHERE id=?", (now, old["story_id"]))
    return new


def collect(db: DB, now: float | None = None) -> int:
    """Opens the feeds whose time has come. Returns how many new items arrived."""
    now = now or time.time()
    state = {r["id"]: r for r in db.all("SELECT * FROM news_feeds")}
    due = [f for f in live() if state.get(f["id"], {}).get("next_at", 0) <= now]
    if not due:
        return 0
    with client() as h, ThreadPoolExecutor(6) as pool:
        replies = list(pool.map(lambda f: fetch(h, f, state.get(f["id"], {})), due))
    new = 0
    for r in replies:
        f, s = r["feed"], state.get(r["feed"]["id"], {})
        fails, note, ok = 0, "", 1
        if "error" in r:
            fails, note, ok = s.get("fails", 0) + 1, r["error"], 0
        elif not r.get("same"):
            try:
                items = parse(f, r["body"], now)
                new += store(db, f, items, now)
                if not items:
                    note = "The feed is empty"
            except Exception as e:  # noqa: BLE001 - one broken feed must not stop the others
                log.exception("feed %s", f["id"])
                fails, note, ok = s.get("fails", 0) + 1, str(e)[:200], 0
        # a feed that fails is asked less and less often, at most every six hours
        wait = max(r.get("wait", 0), min(6 * 3600, f["every"] * 60 * 2 ** min(fails, 6)))
        with db.tx() as c:
            c.execute("INSERT INTO news_feeds(id,etag,modified,next_at,checked,ok,note,fails) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                      "etag=excluded.etag, modified=excluded.modified, next_at=excluded.next_at, checked=excluded.checked, ok=excluded.ok, note=excluded.note, fails=excluded.fails",
                      (f["id"], r.get("etag") or s.get("etag"), r.get("modified") or s.get("modified"), now + wait, now, ok, note, fails))
    return new


def tidy(db: DB, now: float) -> None:
    """Old items that no post used are removed."""
    with db.tx() as c:
        old = now - config()["keep_days"] * 86400
        c.execute("DELETE FROM news_items WHERE at<? AND id NOT IN(SELECT item_id FROM news_claims) AND (story_id IS NULL OR story_id IN(SELECT id FROM news_stories WHERE film_id IS NULL))", (old,))


def tick(db: DB, now: float | None = None) -> int:
    """One pass of the desk: collect, group, score, start posts and bulletins. Safe to call every minute from a background thread.

    Nothing here uses Claude. It only saves steps, which the runner does later."""
    from news import desk, grouping
    from news.db import setup
    now = now or time.time()
    setup(db)
    new = collect(db, now)
    if new:
        grouping.group(db, now)
        tidy(db, now)
    desk.start_posts(db, now)
    desk.start_bulletin(db, now)
    desk.clock(db, now)
    return new
