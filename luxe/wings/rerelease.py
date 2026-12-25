"""Every video goes out again after 10 days, except news.

When the owner says a film is posted, the next date is 10 days later, and so on without end. A re-release is prepared by itself:
a hook that was not used yet, a new cover, new texts, and a short look at another moment before the film begins. The spoken words
of the film never change. It is then shown as ready. Posting stays his click."""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Body

from luxe import core, ff
from luxe.config import DATA
from luxe.db import DB, NEWS, event, js
from luxe.wings import postpack

log = logging.getLogger("luxe")
EVERY, AHEAD = 10, 1                                          # days between releases; days before its date that a re-release is prepared
SCHEMA = """
CREATE TABLE IF NOT EXISTS rereleases(id INTEGER PRIMARY KEY, film_id INT NOT NULL REFERENCES films(id), number INT NOT NULL CHECK(number>0), day TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'planned' CHECK(state IN('planned','ready','stopped','posted')), hook INT, file TEXT, taken_out TEXT NOT NULL DEFAULT '[]', why TEXT NOT NULL DEFAULT '',
  tries INT NOT NULL DEFAULT 0, next_try REAL NOT NULL DEFAULT 0, at REAL NOT NULL, posted_at REAL, UNIQUE(film_id,number));
CREATE TRIGGER IF NOT EXISTS no_news_again BEFORE INSERT ON rereleases WHEN EXISTS(SELECT 1 FROM films f LEFT JOIN shows s ON s.id=f.show
  WHERE f.id=NEW.film_id AND (f.kind IN('post','bulletin') OR s.format IN('news','news_bulletin')))
 BEGIN SELECT RAISE(ABORT,'news is never released again'); END;
CREATE TRIGGER IF NOT EXISTS again_after_first BEFORE INSERT ON rereleases WHEN NOT EXISTS(SELECT 1 FROM films f LEFT JOIN shows s ON s.id=f.show
  WHERE f.id=NEW.film_id AND (f.status='released' OR f.kind IN('post','bulletin') OR s.format IN('news','news_bulletin')))
 BEGIN SELECT RAISE(ABORT,'only a posted film can be released again'); END;
CREATE TRIGGER IF NOT EXISTS again_same_film BEFORE UPDATE ON rereleases WHEN NEW.film_id<>OLD.film_id OR NEW.number<>OLD.number OR OLD.state='posted'
 BEGIN SELECT RAISE(ABORT,'a posted re-release cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS again_ready_first BEFORE UPDATE ON rereleases WHEN NEW.state='posted' AND (OLD.state<>'ready' OR NEW.file IS NULL)
 BEGIN SELECT RAISE(ABORT,'this re-release is not ready'); END;
"""
SENTENCE = {"planned": "Planned. It is prepared the day before.", "ready": "Ready. Post it by hand, then press Posted.", "stopped": "Stopped.", "posted": "Posted.",
            "later": "Expected. The date is set when the one before is posted."}


def released(c: sqlite3.Connection, film_id: int, at: float) -> None:
    """A film went out. News is never released again, and a test film is not worth it."""
    f = core.film(c, film_id)
    if f["kind"] in NEWS or f["sample"] or f["format"] in ("news", "news_bulletin"):
        return
    n = c.execute("SELECT COALESCE(MAX(number),0)+1 FROM rereleases WHERE film_id=?", (film_id,)).fetchone()[0]
    if n > 1 and not c.execute("SELECT 1 FROM rereleases WHERE film_id=? AND number=? AND state='posted'", (film_id, n - 1)).fetchone():
        return                                                # the next date is already on the calendar
    day = (datetime.fromtimestamp(at) + timedelta(days=EVERY)).strftime("%Y-%m-%d")
    c.execute("INSERT INTO rereleases(film_id,number,day,at) VALUES(?,?,?,?)", (film_id, n, day, time.time()))
    event(c, film_id, f"goes out again on {day}")


# -- preparing one -------------------------------------------------------------------------------------------
class Stop(Exception):
    """A rule says this one must not go out by itself. The text is for the owner."""


def next_hook(db: DB, film_id: int) -> int:
    """The next hook that was not used yet. When all are used, one more is asked for."""
    with db.tx() as c:
        f = core.film(c, film_id)
        w = core.latest(c, f["parent_id"] or film_id, "script")
    script = json.loads((DATA / w["path"]).read_text())
    first = db.one("SELECT hook FROM packs WHERE film_id=? AND chosen=1", film_id)
    used = {postpack.opening(script), first["hook"] if first else 0} | {r["hook"] for r in db.all("SELECT hook FROM rereleases WHERE film_id=? AND hook IS NOT NULL", film_id)}
    free = [n for n in range(len(postpack.hooks(db, film_id, script))) if n not in used]
    return free[0] if free else postpack.new_hook(db, film_id)


def old_lines(lines: list[dict]) -> list[dict]:
    """Lines of a movie review that are no longer true, such as "releasing this Friday"."""
    from luxe.wings import movies
    if not hasattr(movies, "stale"):
        raise Stop("The check for old movie lines is not ready yet.")
    return [x for x in lines if any(movies.stale(x[k]) for k in ("te", "te_script", "en") if x.get(k))]


def arrange(src: Path, parts: list[tuple[float, float]], out: Path) -> None:
    """Joins pieces of the approved film in the given order. Nothing new is added."""
    out.parent.mkdir(parents=True, exist_ok=True)
    part, n = out.with_suffix(".part.mp4"), len(parts)
    fade = lambda a, b: f"afade=t=in:d=0.04,afade=t=out:st={max(0, b - a - .08):.3f}:d=0.08"
    ff.run("-i", src, "-filter_complex",
           "".join(f"[0:v]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS[v{i}];[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,{fade(a, b)}[a{i}];" for i, (a, b) in enumerate(parts))
           + "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]", "-r", 30,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", 18, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", part)
    part.replace(out)


def pieces(lines: list[dict], end: float, tease: dict | None, out_line: dict | None) -> list[tuple[float, float]]:
    """The look at another moment first, at most 4 seconds, then the film without the line that is no longer true."""
    film = [(0.0, end)] if not out_line else [p for p in ((0.0, out_line["t0"]), (out_line["t1"], end)) if p[1] - p[0] > .05]
    if tease and lines and tease["line"] != lines[0]["line"] and (not out_line or tease["line"] != out_line["line"]):
        film.insert(0, (tease["t0"], min(tease["t1"], tease["t0"] + 4)))
    return film


def prepare(db: DB, rid: int) -> None:
    """Slow: called from a thread. Raises Stop when a rule says no."""
    x = db.one("SELECT * FROM rereleases WHERE id=?", rid)
    with db.tx() as c:
        f, v = core.film(c, x["film_id"]), core.latest(c, x["film_id"], "final")
        w = core.latest(c, f["parent_id"] or f["id"], "script")
    if why := core.blocked_by(db, f, "rerelease"):
        raise Stop(why)
    src = DATA / v["path"]
    if not src.is_file() or core.sha(src) != v["sha256"]:
        raise Stop("The approved film file is missing or was changed.")
    script, meta = json.loads((DATA / w["path"]).read_text()), json.loads(v["meta"])
    lines, gone = postpack.spans(meta, script), []
    if f["format"] == "movie_reviews":
        bad = {b["id"] for b in old_lines(script["lines"])}
        gone = [y for y in lines if y["line"] in bad]
        if len(gone) != len(bad) or len(gone) > 1 or (gone and gone[0]["line"] in (lines[0]["line"], lines[-1]["line"])):
            raise Stop("This review has lines that are no longer true, and they cannot be cut out cleanly. Lines: " + ", ".join(map(str, sorted(bad))) + ".")
    hook = x["hook"] if x["hook"] is not None else next_hook(db, f["id"])
    with db.tx() as c:                                        # saved now, so a second try uses the same one
        c.execute("UPDATE rereleases SET hook=? WHERE id=?", (hook, rid))
    pack = postpack.make(db, f["id"], hook)
    if f["format"] == "movie_reviews" and (texts := old_lines([{"te": t["text"]} for t in pack["copy"]] + [{"te": pack["cover_text"]}])):
        raise Stop("The new post texts say something that is no longer true: " + texts[0]["te"][:120])
    tease = postpack.moment([y for y in lines if y not in gone], pack["hooks"][hook], hook) if lines else None
    out = core.release_folder(f) / f"again {x['number']}" / f"{src.stem}_again{x['number']}.mp4"
    arrange(src, pieces(lines, ff.info(src)["seconds"], tease, gone[0] if gone else None), out)
    with db.tx() as c:
        c.execute("UPDATE rereleases SET state='ready', file=?, taken_out=?, why='' WHERE id=? AND state='planned'", (postpack._rel(out), js([y["te_script"] or y["te"] for y in gone]), rid))
        event(c, f["id"], f"re-release {x['number']} is ready to post")


def due(db: DB, today: date | None = None) -> dict | None:
    until = ((today or date.today()) + timedelta(days=AHEAD)).isoformat()
    return db.one("SELECT * FROM rereleases WHERE state='planned' AND day<=? AND next_try<=? ORDER BY day,id LIMIT 1", until, time.time())


def one(db: DB, today: date | None = None) -> bool:
    x = due(db, today)
    if not x:
        return False
    try:
        prepare(db, x["id"])
    except postpack.Wait as e:
        with db.tx() as c:
            c.execute("UPDATE rereleases SET next_try=?, why=? WHERE id=?", (e.at, str(e), x["id"]))
    except (Stop, core.Refused) as e:
        _stop(db, x, str(e))
    except Exception as e:  # noqa: BLE001 - one bad film must not stop the others
        log.exception("re-release %s", x["id"])
        if x["tries"] + 1 >= postpack.MAX_TRIES:
            _stop(db, x, f"It could not be made. {str(e)[:200]}")
        else:
            with db.tx() as c:
                c.execute("UPDATE rereleases SET tries=tries+1, next_try=?, why=? WHERE id=?", (time.time() + postpack.RETRY, str(e)[:300], x["id"]))
    return True


def _stop(db: DB, x: dict, why: str) -> None:
    with db.tx() as c:
        c.execute("UPDATE rereleases SET state='stopped', why=? WHERE id=?", (why, x["id"]))
        event(c, x["film_id"], f"re-release {x['number']} stopped: {why}")


_worker = postpack.Worker("luxe-rerelease")


def tick(db) -> None:
    # films posted before this page existed
    for r in db.all("SELECT f.id, MAX(e.at) at FROM films f JOIN events e ON e.film_id=f.id AND e.what='released' LEFT JOIN shows s ON s.id=f.show WHERE f.status='released' AND f.kind='film' AND f.sample=0 "
                    "AND COALESCE(s.format,'') NOT IN('news','news_bulletin') AND NOT EXISTS(SELECT 1 FROM rereleases r WHERE r.film_id=f.id) GROUP BY f.id"):
        with db.tx() as c:
            released(c, r["id"], r["at"])
    if due(db):
        _worker.go(one, db)


# -- his clicks ----------------------------------------------------------------------------------------------
def _row(c, rid: int) -> dict:
    x = c.execute("SELECT * FROM rereleases WHERE id=?", (rid,)).fetchone()
    if not x:
        raise core.Refused("There is no such re-release.")
    return dict(x)


def posted(db: DB, rid: int, at: float | None = None) -> None:
    """He posted it by hand. The next date is 10 days after today."""
    with db.tx() as c:
        x = _row(c, rid)
        f = core.film(c, x["film_id"])
    if x["state"] != "ready":
        raise core.Refused("Only a re-release that is ready can be marked as posted.")
    if why := core.blocked_by(db, f, "rerelease"):            # a permission may have ended since it was prepared
        _stop(db, x, why)
        raise core.Refused(why)
    with db.tx() as c:
        if c.execute("UPDATE rereleases SET state='posted', posted_at=? WHERE id=? AND state='ready'", (at or time.time(), rid)).rowcount:
            event(c, f["id"], f"re-release {x['number']} posted")
            released(c, f["id"], at or time.time())


def again(db: DB, rid: int) -> None:
    """After a stop: the owner got the permission or the consent, so it is checked and made once more."""
    with db.tx() as c:
        x = _row(c, rid)
        if x["state"] != "stopped":
            raise core.Refused("This re-release is not stopped.")
        c.execute("UPDATE rereleases SET state='planned', tries=0, next_try=0, why='', day=MAX(day,?) WHERE id=?", (date.today().isoformat(), rid))


def stop(db: DB, rid: int) -> None:
    with db.tx() as c:
        x = _row(c, rid)
        if x["state"] not in ("planned", "ready"):
            raise core.Refused("This re-release is already posted." if x["state"] == "posted" else "This re-release is already stopped.")
    _stop(db, x, "You stopped it.")


def item(db: DB, x: dict) -> dict:
    f = db.one("SELECT f.title,f.show,s.name show_name FROM films f LEFT JOIN shows s ON s.id=f.show WHERE f.id=?", x["film_id"])
    late = x["state"] in ("planned", "ready") and x["day"] < date.today().isoformat()
    return {"id": x["id"], "film_id": x["film_id"], "title": f["title"], "show": f["show"], "show_name": f["show_name"] or f["show"], "type": "again", "number": x["number"], "day": x["day"],
            "state": x["state"], "late": late, "hook": x["hook"], "file": x["file"], "taken_out": json.loads(x["taken_out"]), "posted_at": x["posted_at"], "goes_out_as": "YouTube Short, Reel",
            "sentence": SENTENCE[x["state"]] + (f" {x['why']}" if x["why"] else ""), "link": f"#/pack/{x['film_id']}"}


def waiting(db) -> list[dict]:
    return [{"wing": "rerelease", "title": i["title"], "what": i["sentence"], "link": "#/releases", "since": x["at"], "due": x["day"]}
            for x in db.all("SELECT * FROM rereleases WHERE state IN('ready','stopped') AND why<>'You stopped it.' ORDER BY day") for i in [item(db, x)]]


def calendar(db: DB, start: str, end: str) -> dict:
    """First releases and re-releases by day. What lies further ahead than the next date is only expected, and says so."""
    try:
        a, b = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        raise core.Refused("Write the dates like 2027-01-15.") from None
    if b < a or (b - a).days > 366:
        raise core.Refused("Choose a range of at most one year.")
    out: list[dict] = []
    say = {"released": "Posted.", "in_reserve": "Ready. Post it by hand, then press Posted.", "script_wait": "The script waits for your yes.", "final_wait": "The film waits for your yes.",
           "blocked": "Stopped. It needs a look."}
    for f in db.all("SELECT f.*, s.name show_name, s.format, (SELECT at FROM events WHERE film_id=f.id AND what='released' ORDER BY id DESC LIMIT 1) posted_at FROM films f LEFT JOIN shows s ON s.id=f.show "
                    "WHERE f.kind<>'post' AND f.sample=0 AND f.status NOT IN('rejected','expired')"):
        due, hour = (f["due"] or "")[:10], (f["due"] or "")[11:16]
        if f["format"] == "movie_reviews":
            from luxe.wings import movies
            if at := movies.release_at(db, f["id"]):          # Friday 2 pm, Sunday 6 pm
                due, hour = datetime.fromtimestamp(at).strftime("%Y-%m-%d %H:%M").split()
        day = datetime.fromtimestamp(f["posted_at"]).strftime("%Y-%m-%d") if f["status"] == "released" and f["posted_at"] else due
        out.append({"id": None, "film_id": f["id"], "title": f["title"], "show": f["show"], "show_name": f["show_name"] or f["show"], "type": "first", "number": 0, "day": day,
                    "time": hour, "state": "posted" if f["status"] == "released" else "ready" if f["status"] == "in_reserve" else "making", "posted_at": f["posted_at"] if f["status"] == "released" else None,
                    "late": f["status"] != "released" and bool(day) and day < date.today().isoformat(), "sentence": say.get(f["status"], "The crew is working on it."), "link": f"#/film/{f['id']}"})
    for x in db.all("SELECT * FROM rereleases WHERE why<>'You stopped it.' OR day BETWEEN ? AND ?", start, end):
        i = item(db, x)
        i["day"] = datetime.fromtimestamp(x["posted_at"]).strftime("%Y-%m-%d") if x["posted_at"] else x["day"]
        out.append(i)
        if x["state"] in ("planned", "ready"):
            d, n = max(date.fromisoformat(x["day"]), date.today()) + timedelta(days=EVERY), x["number"] + 1
            while d <= b:
                out.append({**i, "id": None, "number": n, "day": d.isoformat(), "state": "later", "late": False, "hook": None, "file": None, "taken_out": [], "sentence": SENTENCE["later"]})
                d, n = d + timedelta(days=EVERY), n + 1
    days: dict[str, list] = {}
    for x in sorted((x for x in out if start <= x["day"] <= end), key=lambda x: (x["day"], x["type"] != "first", x["film_id"])):
        days.setdefault(x["day"], []).append(x)
    return {"what": "First releases, and every film again after 10 days. News is never released again.", "from": start, "to": end, "every_days": EVERY,
            "needs_you": sum(x["state"] in ("ready", "stopped") for v in days.values() for x in v), "days": [{"date": d, "items": v} for d, v in days.items()]}


def router(db) -> APIRouter:
    r = APIRouter()

    @r.get("/releases")
    def releases(start: str = "", end: str = ""):
        t = date.today()
        return calendar(db, start or t.isoformat(), end or (t + timedelta(days=30)).isoformat())

    def shown(rid: int) -> dict:
        with db.tx() as c:
            x = _row(c, rid)
        i = item(db, x)
        i["steps"] = [{"name": n, "state": s} for n, s in zip(("Date set", "New hook, cover and texts", "Ready to post", "Posted"),
                      {"planned": ("done", "next", "later", "later"), "ready": ("done", "done", "now", "next"), "stopped": ("done", "blocked", "later", "later"), "posted": ("done",) * 4}[x["state"]])]
        i["next"] = {"planned": f"It is prepared the day before {x['day']}.", "ready": "After you press Posted, the next one is set for 10 days later.", "stopped": "Solve the reason, then press Check again.",
                     "posted": "The next one is already on the calendar."}[x["state"]]
        return {**i, "pack": postpack.view(db, x["film_id"], x["hook"]) if x["hook"] is not None and x["state"] != "stopped" else None}

    @r.get("/releases/{rid}")
    def show(rid: int):
        return shown(rid)

    @r.post("/releases/{rid}")
    def act(rid: int, b: dict = Body()):
        do = {"posted": posted, "again": again, "stop": stop}.get(b.get("action"))
        if not do:
            raise core.Refused("Choose Posted, Check again or Stop.")
        do(db, rid)
        return shown(rid)

    return r
