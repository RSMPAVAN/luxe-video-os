"""Request details: change them any time and restart from the affected step.

RULES is the one table that says which step a change touches. The page shows the result of plan() before anything happens,
and change() does exactly that and nothing more. Versions, comments and old details are never removed."""
from __future__ import annotations

import json
import re
import sqlite3
import time
from datetime import date

from fastapi import APIRouter, Body

from luxe import core
from luxe.config import LIMITS
from luxe.db import DB, NEWS, event, js

SCHEMA = """
CREATE TABLE IF NOT EXISTS request_details(film_id INTEGER PRIMARY KEY REFERENCES films(id), details TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS request_changes(id INTEGER PRIMARY KEY, film_id INT NOT NULL REFERENCES films(id), before TEXT NOT NULL, after TEXT NOT NULL, restarts TEXT NOT NULL, at REAL NOT NULL);
CREATE TRIGGER IF NOT EXISTS request_changes_no_edit BEFORE UPDATE ON request_changes BEGIN SELECT RAISE(ABORT,'request_changes cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS request_changes_no_delete BEFORE DELETE ON request_changes BEGIN SELECT RAISE(ABORT,'request_changes cannot be changed'); END;
"""
# field: (name on the screen, the first step it touches, help)
RULES = {
    "title": ("Title", "names", "Only the name changes."),
    "date": ("Date", "calendar", "Only the calendar changes."),
    "picture_notes": ("Notes on the pictures", "pictures", "How it should look. The words stay."),
    "language": ("Language", "voice", "The voices and subtitles change. The words are already written in both languages."),
    "length": ("Length in seconds", "script", "The script is written again to fit."),
    "mood": ("Mood", "script", "For example funny, calm, tense."),
    "notes": ("Notes on the story", "script", "Anything the writer should know."),
    "must_say": ("Must say", "script", "Words or facts that have to be in the film."),
    "never_say": ("Never say", "script", "Words or subjects that must not be in the film."),
    "format": ("Way of telling", "script", "Only for explainers. One of the ways in the list of the show, for example Before and after."),
    "comment": ("The viewer's comment", "script", "Only for an explainer that answers a real comment. Copy the comment word by word."),
    "topic": ("Topic", "research", "New topic, new facts."),
    "show": ("Show", "research", "Another show has its own rules, so the work starts from the beginning."),
}
ORDER = ("calendar", "names", "voice", "pictures", "script", "research")     # later in this list means more is done again
LISTS = ("must_say", "never_say")
OWN_PAGES = {"podcasts": "The Encounter", "brand": "Brand request", "movie_reviews": "Movies", "animals": "Animal stories", "potta_man": "Potta Man"}


# -- for the other wings --------------------------------------------------------------------------------------
def details(db: DB, film_id: int) -> dict:
    r = db.one("SELECT d.details FROM films f JOIN request_details d ON d.film_id IN(f.id,f.parent_id) WHERE f.id=? ORDER BY d.film_id=f.id DESC LIMIT 1", film_id)
    return json.loads(r["details"]) if r else {}


def put(c: sqlite3.Connection, film_id: int, details: dict, restarts: str = "") -> None:
    old = c.execute("SELECT details FROM request_details WHERE film_id=?", (film_id,)).fetchone()
    c.execute("INSERT INTO request_details VALUES(?,?,?) ON CONFLICT(film_id) DO UPDATE SET details=excluded.details, at=excluded.at", (film_id, js(details), time.time()))
    c.execute("INSERT INTO request_changes(film_id,before,after,restarts,at) VALUES(?,?,?,?,?)", (film_id, old[0] if old else "{}", js(details), restarts, time.time()))


def brief(db: DB, film_id: int, part: str = "words") -> str:
    """The details as text for a prompt. part: words (writers) or pictures (the planner of the shots)."""
    d = details(db, film_id)
    keys = ("picture_notes", "mood") if part == "pictures" else ("mood", "length", "notes", "must_say", "never_say")
    return "\n".join(f"{RULES[k][0]}: {'; '.join(d[k]) if isinstance(d[k], list) else d[k]}" for k in keys if d.get(k))


def problems(d: dict, lines: list[dict]) -> list[str]:
    """What the script does not keep from the details, for the page. Code can only find the words themselves, not their meaning."""
    texts = {x.get("id"): " ".join(str(x.get(k) or "") for k in ("te", "te_script", "en")).lower() for x in lines}
    out = [f"Line {n} says “{w}”, which you asked never to say." for w in d.get("never_say") or [] for n, t in texts.items() if says(t, w)]
    return out + [f"“{w}” was not found in the script word for word." for w in d.get("must_say") or [] if not any(says(t, w) for t in texts.values())]


def says(text: str, words: str) -> bool:
    """Whole words, also with a Telugu ending. "art" is not found in "part"."""
    return bool(words.strip()) and bool(re.search(rf"(?<![^\W_])(?<![\u0c00-\u0c7f]){re.escape(words.strip().lower())}", text.lower()))


# -- the details as the owner sees them -----------------------------------------------------------------------
def full(c: sqlite3.Connection, f: dict) -> dict:
    """Every film has details. What nobody wrote down comes from the film and its calendar row."""
    row = c.execute("SELECT * FROM calendar_rows WHERE id=?", (f["row_id"],)).fetchone() if f["row_id"] else None
    saved = c.execute("SELECT details FROM request_details WHERE film_id=?", (f["id"],)).fetchone()
    saved = json.loads(saved[0]) if saved else {}
    base = {"topic": (row and row["topic"]) or f["title"], "length": "", "mood": "", "notes": (row and row["notes"]) or "", "picture_notes": "", "must_say": [], "never_say": []}
    return {**base, **saved, "title": f["title"], "show": f["show"], "language": f["language"], "date": f["due"] or ""}


def clean(c: sqlite3.Connection, f: dict, new: dict) -> dict:
    out = {}
    for k, v in new.items():
        if k not in RULES:
            raise core.Refused(f"There is no detail called {k}.")
        if k in LISTS:
            v = [x.strip() for x in (v if isinstance(v, list) else re.split(r"[\n;]", str(v or ""))) if str(x).strip()]
        else:
            v = str(v if v is not None else "").strip()
        out[k] = v
    for k in ("title", "topic"):
        if k in out and not 2 <= len(out[k]) <= 200:
            raise core.Refused(f"Write a {k} of 2 to 200 letters.")
    if len(js(out)) > 20_000:
        raise core.Refused("These details are too long.")
    if out.get("length") and not re.fullmatch(r"\d{1,4}", out["length"]):
        raise core.Refused("Write the length as a number of seconds, like 45.")
    if "language" in out and out["language"] != f["language"] and out["language"] not in LIMITS.get("languages", ["te"]):
        raise core.Refused("Films are in Telugu only for now. English starts once Telugu works well.")
    if "date" in out and out["date"] != (f["due"] or ""):
        try:
            if not re.fullmatch(r"\d{4}-\d\d-\d\d( \d\d:\d\d)?", out["date"]) or date.fromisoformat(out["date"][:10]) < date.today():
                raise ValueError
        except ValueError:
            raise core.Refused("Write a date from today on, like 2027-01-15.") from None
        if f["row_id"] and c.execute("SELECT 1 FROM calendar_rows WHERE show=? AND date=? AND id<>? AND sample=0", (out.get("show") or f["show"], out["date"][:10], f["row_id"])).fetchone():
            raise core.Refused("This show already has a film on this date.")
    own = c.execute("SELECT * FROM stories WHERE film_id=? AND show='explainers'", (f["id"],)).fetchone()
    if own and own["topic"]:                                  # three linked parts: they keep their topic and their order
        if out.get("topic", own["topic"]) not in (own["topic"], full(c, f)["topic"]):
            raise core.Refused("This film is one of three linked parts, so its topic cannot change alone. Stop it, or change the title or the notes.")
        d = out.get("date", "")[:10]
        if d and c.execute("SELECT 1 FROM stories WHERE show='explainers' AND topic=? AND dropped=0 AND date IS NOT NULL AND ((part<? AND date>=?) OR (part>? AND date<=?))",
                           (own["topic"], own["part"], d, own["part"], d)).fetchone():
            raise core.Refused("The three parts must go out in their order. Choose a date between the part before and the part after.")
    if "show" in out and out["show"] != f["show"]:
        to = c.execute("SELECT format FROM shows WHERE id=?", (out["show"],)).fetchone()
        if not to:
            raise core.Refused("There is no such show.")
        for x in (f["format"], to[0]):
            if x in OWN_PAGES:
                raise core.Refused(f"A film of {OWN_PAGES[x]} has its own plan, so it cannot move to or from another show.")
        if to[0].startswith("news"):
            raise core.Refused("A film cannot become news.")
    return out


def _restart(c: sqlite3.Connection, f: dict, stage: str) -> list | None:
    """The steps to do again, or None when the work has not reached that step, so it will simply use the new details."""
    from luxe import packs
    if f["status"] in ("planned", "idea_wait") or stage in ("calendar", "names"):
        return None
    now = {r["name"]: r["status"] for r in c.execute("SELECT name,status FROM steps WHERE film_id=? AND round=?", (f["id"], f["round"]))}
    if stage in ("voice", "pictures"):
        plan = packs.production(f, rework=True)
        begun = f["status"] in ("producing", "final_wait", "approved", "in_reserve") or (f["status"] == "blocked" and plan[0][0] in now)
        return plan if begun and now.get(plan[0][0]) != "queued" else None
    write, plan = packs.writing(f), packs.rewriting(f)
    if stage == "research":
        plan = write
    elif plan != write:                                       # a script can only be written again if the steps before it are done
        before = [s[0] for s in write[:next((n for n, s in enumerate(write) if s[0] == plan[0][0]), 0)]]
        done = {r[0] for r in c.execute("SELECT DISTINCT name FROM steps WHERE film_id=? AND status='done'", (f["id"],))}
        if any(b not in done for b in before):
            return None
    return plan if now.get(plan[0][0]) != "queued" else None


def plan(c: sqlite3.Connection, f: dict, new: dict) -> dict:
    """Says beforehand what will be done again."""
    if why := closed(f):
        raise core.Refused(why)
    new, old = clean(c, f, new), full(c, f)
    changed = [k for k in new if new[k] != old.get(k)]
    if not changed:
        raise core.Refused("Nothing was changed.")
    stage = max((RULES[k][1] for k in changed), key=ORDER.index)
    after = dict(f)
    if "show" in changed:
        after = {**f, "show": new["show"], "format": c.execute("SELECT format FROM shows WHERE id=?", (new["show"],)).fetchone()[0]}
    steps = _restart(c, after, stage)
    words = bool(steps) and stage in ("script", "research")
    say = {"script": "The script is written again. The research is kept.", "research": "The work starts again from the research.",
           "pictures": "The pictures are planned again. Every shot that does not change is used again.", "voice": "The voices, subtitles and edit are made again."}.get(stage, "")
    text = say if steps else {"calendar": "Only the calendar changes. Nothing is made again.", "names": "Only the name changes. Nothing is made again."}.get(
        stage, "Nothing has to be made again. The work has not reached this step yet, so it uses the new details.")
    if words:
        text += " You approve the new script before anything is filmed."
    elif steps:
        text += " You approve the new film before it goes out."
    child = c.execute("SELECT 1 FROM films WHERE parent_id=? AND status NOT IN('rejected','expired')", (f["id"],)).fetchone()
    if steps and child:
        text += " The other language version keeps the old words until it is made again."
    return {"changed": [{"id": k, "name": RULES[k][0], "before": old.get(k), "after": new[k], "touches": RULES[k][1]} for k in changed], "restarts_from": stage if steps else "none",
            "again": [_step(s[0]) for s in steps or []], "steps": steps or [], "needs_script_approval": words, "needs_film_approval": bool(steps),
            "versions_kept": c.execute("SELECT COUNT(*) FROM versions WHERE film_id=?", (f["id"],)).fetchone()[0], "sentence": text}


def _step(name: str) -> str:
    from luxe.journey import STEPS
    return (STEPS.get(name) or ("", "", name.replace("_", " ")))[2]


def closed(f: dict) -> str:
    """Why the details cannot change any more, or ""."""
    if f["kind"] in NEWS:
        return "News has no request details."
    if f["parent_id"]:
        return "This is the other language version. Change the details of the Telugu film."
    return {"released": "This film is already posted, so its details cannot change. Start a new film instead.", "rejected": "This film was stopped for good.",
            "expired": "This film has expired."}.get(f["status"], "")


def change(db: DB, film_id: int, new: dict, confirm: str = "") -> dict:
    """confirm: the restarts_from he saw. If the film moved on since, he is asked again."""
    try:
        return _change(db, film_id, new, confirm)
    except sqlite3.IntegrityError as e:                       # a rule of a show, for example two stories of one kind in a row
        raise core.Refused(str(e).capitalize() + ".") from e


def _change(db: DB, film_id: int, new: dict, confirm: str) -> dict:
    with db.tx() as c:
        f = core.film(c, film_id)
        p = plan(c, f, new)
        if p["restarts_from"] != "none" and confirm != p["restarts_from"]:
            raise core.Refused(("The film has moved on since you looked. " if confirm else "") + p["sentence"] + " Confirm this first.")
        d = {k: x["after"] for x in p["changed"] for k in [x["id"]]}
        saved = c.execute("SELECT details FROM request_details WHERE film_id=?", (film_id,)).fetchone()
        put(c, film_id, {**(json.loads(saved[0]) if saved else {}), **d}, p["restarts_from"])
        title = d.get("title") or d.get("topic") or f["title"]
        c.execute("UPDATE films SET title=?, show=?, language=?, due=? WHERE id=?", (title, d.get("show", f["show"]), d.get("language", f["language"]), d.get("date", f["due"]), film_id))
        if f["row_id"]:
            c.execute("UPDATE calendar_rows SET date=COALESCE(?,date), topic=COALESCE(?,topic), show=COALESCE(?,show), notes=COALESCE(?,notes) WHERE id=?",
                      (d["date"][:10] if d.get("date") else None, d.get("topic"), d.get("show"), d.get("notes"), f["row_id"]))
            if d.get("date"):                                 # the numbered shows keep the date of each episode as well
                c.execute("UPDATE stories SET date=? WHERE row_id=?", (d["date"][:10], f["row_id"]))
        event(c, film_id, "you changed the details: " + ", ".join(x["name"].lower() for x in p["changed"]))
        if p["steps"]:
            if p["restarts_from"] != "research":              # the crew already knows how to change only what a comment asks for
                v = core.latest(c, film_id, "final") or core.latest(c, film_id, "script")
                if v:
                    for x in p["changed"]:
                        if x["touches"] in ("calendar", "names"):
                            continue
                        now = "; ".join(x["after"]) if isinstance(x["after"], list) else x["after"]
                        c.execute("INSERT INTO comments(version_id,t,text,changes_words,at) VALUES(?,NULL,?,?,?)",
                                  (v["id"], f"{x['name']} changed to: {now or '(nothing)'}. Keep everything that this does not touch.", int(p["needs_script_approval"]), time.time()))
            core.stop_steps(c, film_id, "the details changed")
            core.start_round(c, film_id, "writing" if p["needs_script_approval"] else "producing", p["steps"])
    return {k: v for k, v in p.items() if k != "steps"}


def router(db) -> APIRouter:
    r = APIRouter()

    def one(c, film_id: int) -> dict:
        return core.film(c, film_id)

    @r.get("/request/{film_id}")
    def show(film_id: int):
        from luxe import journey, packs
        with db.tx() as c:
            f = one(c, film_id)
            why, d = closed(f), full(c, f)
        length = next((p.get("length") for p in packs.all_packs() if p["id"] == f["format"]), "")
        return {"what": "The details of this film. Change them at any time; the work starts again only from the step a change touches.",
                "film": {k: f[k] for k in ("id", "title", "show", "status", "due", "kind")}, "journey": journey.short(db, f), "can_change": not why, "why_not": why,
                "fields": [{"id": k, "name": n, "value": d.get(k), "touches": t, "help": h, "list": k in LISTS} for k, (n, t, h) in RULES.items()], "usual_length": length or "",
                "shows": db.all("SELECT id,name FROM shows WHERE format NOT IN('news','news_bulletin','podcasts','brand','movie_reviews','animals','potta_man') ORDER BY name"),
                "history": [{"at": x["at"], "restarted_from": x["restarts"] or "none", "changed": [k for k, v in json.loads(x["after"]).items() if json.loads(x["before"]).get(k) != v]}
                            for x in db.all("SELECT * FROM request_changes WHERE film_id=? ORDER BY id DESC LIMIT 50", film_id)],
                "versions": db.all("SELECT id,kind,number,path,change_plan,made_at FROM versions WHERE film_id=? ORDER BY id DESC", film_id)}

    @r.post("/request/{film_id}/check")
    def check(film_id: int, b: dict = Body()):
        with db.tx() as c:
            p = plan(c, one(c, film_id), b.get("details") or {})
        return {k: v for k, v in p.items() if k != "steps"}

    @r.post("/request/{film_id}")
    def save(film_id: int, b: dict = Body()):
        return change(db, film_id, b.get("details") or {}, str(b.get("confirm") or ""))

    return r


def tick(db) -> None:
    return None
