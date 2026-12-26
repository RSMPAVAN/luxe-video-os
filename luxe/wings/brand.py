"""Brand studio: request, story builder, the way of a brand film, and the brand's own yes.

The owner approves first, then the brand. So PRODUCTION is empty: his yes to a script starts nothing. The making starts when the
brand's yes is recorded with their email (answer()), and the database refuses every earlier start. See brand_data.py for the rules."""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Body, Form, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse

from luxe import claude, core, production, story
from luxe.config import DATA
from luxe.db import DB, event, js
from luxe.ops import untrusted
from luxe.wings import brand_data as d
from luxe.wings import brand_rules as rules
from luxe.wings import characters, requests

log = logging.getLogger("luxe")
SCHEMA = d.SCHEMA

# ---------------------------------------------------------------------------------------------- the film engine
# The facts are the brand's own sentences and the idea is already chosen, so these two steps need no agent and no web
WRITING = [["research", "work", "Researcher"], ["ideas", "work", "Story Writer"], ["script", "agent", "Dialogue Writer"], ["check", "agent", "Script Supervisor"]]
REWRITING = WRITING[2:]
FACT_CHECK = story.FACT_CHECK
PRODUCTION: list = []
finish = story.finish


def _snap(db: DB, f: dict) -> dict:
    """The request behind a film, with what the owner changed later on the page Request details."""
    s = d.of_film(db, f)
    if not s:
        raise RuntimeError("This brand film has no request behind it")
    more = requests.details(db, f["id"])
    for k in ("must_say", "never_say"):
        s[k] = list(dict.fromkeys([*s[k], *(more.get(k) or [])]))
    return s


def brief(db: DB, f: dict) -> str:
    """What the writer must know. Text of the brand is given as data."""
    s = _snap(db, f)
    who = [characters.get(db, i) for i in s["characters"]]
    style = next((x["name"] for x in d.STYLES if x["id"] == s["style"]), s["style"])
    form = {"brand": s["brand"], "business": s["business_type"], "product": s["product"], "what the video should say": s["context"], "for whom": s["audience"], "mood": s["moods"],
            "must say, word for word": s["must_say"], "never say": s["never_say"], "place": s["place"], "props": s["props"], "music mood": s["music"], "other wishes": s["elements"],
            "pictures they sent": [{"kind": x["kind"], "name": x["name"], "note": x["note"]} for x in s["files"] if x["kind"] in rules.FILE_KINDS]}
    return (f"\nThe request of the brand. {untrusted.wrap('request of the brand', form)}\nStyle: {style}. Length: about {s['length']} seconds, so about {round((s['length'] - 5) * 1.5)} Telugu words in all; this goes before any other length.\n"
            f"The characters. They keep their nature: {js([{k: c[k] for k in ('name', 'nature', 'wants', 'look')} for c in who]) if who else 'invent the few people the story needs'}\n"
            "A must-say point stands word for word in te, te_script or en of one line, in the language the brand wrote it.\n")


def _album(db: DB, f: dict, s: dict) -> None:
    """The brand's own characters go into the album of this brand's show, with the sheet the owner approved. No other show sees it."""
    al = production.album(f)
    for i in s["characters"]:
        x, sheet = characters.get(db, i), characters.sheet(db, i)
        if x["ours"]:
            continue
        if not sheet or x["brand_id"] != s["brand_id"]:
            raise RuntimeError(f"{x['name']} may not be used in this film")
        al["people"][i] = {"id": i, "label": x["name"], "look": x["look"], "must": ["the same face, body, clothes and colours as on the sheet"], "real_name": "", "file": sheet["path"], "speaker": x["name"],
                           **({"voice": {"voice": x["voice"], "size": 1.0}} if x["voice"] else {})}
    production._album(f).write_text(json.dumps(al, ensure_ascii=False, indent=1))


def _exact_shots(plan: dict, script: dict) -> dict:
    """Lines that show a file of the brand: nothing is drawn for them, the real file is put in when the shots are made."""
    own = {x["id"] for x in script["lines"] if x.get("brand_file")}
    for x in plan["shots"]:
        if x["line"] in own:
            x.update(who=[], poses=[], picture="An empty, plain, softly lit cream wall. Nothing else.", movement="Nothing moves.", camera="push_in" if x["camera"] != "pull_back" else "pull_back")
    return plan


def agent(db: DB, f: dict, s: dict) -> claude.Reply:
    snap = _snap(db, f)
    if s["name"] == "recheck":
        old = core.DATA / production.prev(db, f, "script")["path"]
        return rules.recheck(snap, story._edited(f), json.loads(old.read_text()))
    if s["name"] == "plan":
        _album(db, f, snap)
    r = story.agent(db, f, s)
    if s["name"] == "plan" and r.ok:
        r.data = _exact_shots(r.data, production.script_of(db, f))
    if s["name"] == "check" and r.ok:
        return rules.check(snap, r, story._facts(db, f), f"{story.HOUSE}\n{story._rules(f)}\n{brief(db, f)}",
                           lambda text: story._written(db, f, text, story.CHECKED))
    return r


def exact(src: Path, size: tuple[int, int], to: Path) -> None:
    """The brand's picture, whole and with its own shape and colours, on a plain ground. It is only made larger or smaller."""
    from PIL import Image
    w, h = size
    top, bottom = (.12, .65) if h > w else (.08, .75)         # clear of the app's buttons and of the subtitles
    with Image.open(src) as i:
        pic = i.convert("RGBA")
    k = min(w * .8 / pic.width, h * (bottom - top) / pic.height)
    small = pic.convert("RGBa").resize((16, 16), Image.Resampling.BOX)
    raw = small.convert("RGBA").tobytes()
    px = [p for p in zip(raw[::4], raw[1::4], raw[2::4], raw[3::4]) if p[3] > 40]
    light = sum(p[0] * .3 + p[1] * .59 + p[2] * .11 for p in px) / max(1, len(px))
    ground = Image.new("RGB", size, (38, 34, 31) if pic.getextrema()[3][0] < 250 and light > 150 else (246, 240, 229))
    pic = pic.resize((max(1, round(pic.width * k)), max(1, round(pic.height * k))), Image.Resampling.LANCZOS)
    ground.paste(pic, ((w - pic.width) // 2, round(h * (top + bottom) / 2 - pic.height / 2)), pic)
    ground.save(to)


def _put_in(db: DB, f: dict, s: dict, out: dict) -> dict:
    """The shots of the brand's pictures, tall and wide, made from the file itself."""
    from luxe import editions
    from luxe.runner import output
    snap, script = _snap(db, f), production.script_of(db, f)
    if gone := rules.untouched(snap):
        raise RuntimeError(f"A file of the brand is not the one they sent: {', '.join(gone)}")
    show, have = {x["id"]: x["brand_file"] for x in script["lines"] if x.get("brand_file")}, {x["id"]: x for x in snap["files"]}
    move = {n: x["camera"] for n, x in enumerate(output(db, f["id"], "plan", s["round"])["shots"], 1)}
    used = []
    for t in out["timeline"]:
        if t["line"] not in show:
            continue
        x = have[show[t["line"]]]
        for key, shape in (("file", editions.TALL), ("wide", editions.WIDE)):
            size, sec = editions.SIZE[shape], t["t1"] - t["t0"]
            name = production._key("brand", x["sha256"], size, round(sec * production.FPS), move[t["shot"]])
            still, clip = production._made("brand_stills", f"{name}.png"), production._made("shots", f"{name}.mp4")
            if not clip.exists():
                exact(DATA / x["path"], size, still)
                production.camera(still, sec, move[t["shot"]], clip, size)
            t[key] = production._rel(clip)
        t.update(sha256=core.sha(DATA / t["file"]), brand_file=x["id"])
        used.append(t["shot"])
    out["camera_only"] = [n for n in out.get("camera_only", []) if n not in used]
    return out


def work(db: DB, f: dict, s: dict) -> dict:
    if s["name"] == "research":
        got = rules.sentences(_snap(db, f))
        if not got:
            raise RuntimeError("The brand wrote nothing about its product")
        return {"facts": got, "careful": ""}
    if s["name"] == "ideas":
        x, both = _snap(db, f), []
        if i := x["idea"]:
            both = [{"hook": i["hook"], "story": i["story"], "why_it_holds": i["why_it_holds"], "risk": i["risk"]}]
        else:
            both = [{"hook": "", "story": x["story_text"], "why_it_holds": "It is the brand's own story. Keep what happens in it.", "risk": ""}]
        return {"options": both, "pick": 1, "why": "the owner chose it" if x["idea"] else "the brand wrote it"}
    out = story.work(db, f, s)
    if s["name"] == "motion":
        return _put_in(db, f, s, out)
    if s["name"] == "checks":
        snap, script = _snap(db, f), production.script_of(db, f)
        gone, bad = rules.untouched(snap), rules.spoken_problems(snap, script)
        out["checks"] += [{"check": "brand's pictures unchanged", "ok": not gone, "value": ", ".join(gone) or f"{sum(x['kind'] in rules.FILE_KINDS for x in snap['files'])} files as they came"},
                          {"check": "must say and never say", "ok": not bad, "value": " ".join(bad) or "as the brand asked"}]
    return out


# ---------------------------------------------------------------------------------------------- for the other parts
def allowed(db: DB, film_id: int, what: str) -> str:
    """Why this step is not allowed, or "". While the film waits for the owner, only his own yes is asked for: the brand comes after him."""
    f = db.one("SELECT f.*, s.format FROM films f LEFT JOIN shows s ON s.id=f.show WHERE f.id=?", film_id)
    link = db.one("SELECT * FROM brand_films WHERE film_id=?", (f["parent_id"] or film_id)) if f else None
    if not f or (f["format"] != "brand" and not link):
        return ""
    if not link:
        return "This brand film has no request behind it, so it cannot go on."
    r = d.get(db, link["request_id"])
    if what in ("script", "final") and (r["state"] not in ("accepted", "delivered", "posted") or r["film_id"] != link["film_id"]):
        return "This request was stopped or started again, so this film is not used any more."
    if what == "script":
        return "" if f["status"] == "script_wait" or d.said_yes(db, film_id, "script") else "The brand has not approved this script yet."
    if not d.said_yes(db, film_id, "script"):
        return "The brand has not approved this script yet."
    if what == "final" and f["status"] == "final_wait":
        return ""
    if not d.said_yes(db, film_id, "final"):
        return "The brand has not given its final yes to this film yet."
    return "The brand has not agreed to releases every 10 days." if what == "rerelease" and not r["rerelease"] else ""


def post_label(db: DB, film_id: int) -> str:
    """The words that must stand with a post by LUXE, or "" if the brand posts it itself."""
    b = db.one("SELECT r.posted_by, b.name FROM brand_films x JOIN brand_requests r ON r.id=x.request_id JOIN brands b ON b.id=r.brand_id JOIN films f ON x.film_id=COALESCE(f.parent_id,f.id) WHERE f.id=?", film_id)
    return f"Paid promotion with {b['name']}" if b and b["posted_by"] == "luxe" else ""


def waiting(db: DB) -> list[dict]:
    """What needs the owner and is not a script or a film: those are in the approval list already."""
    skip = {"draft", "declined", "script_owner", "film_owner", "blocked", "rejected"}
    return [{"wing": "brand", "title": f"{x['brand']}: {x['product'] or 'brand film'}", "what": x["need"], "link": f"#/{'story' if x['state'].startswith('story') else 'brand'}/{x['id']}", "since": x["since"]}
            for x in d.listing(db)["requests"] if x["need"] and x["state"] not in skip]


# ---------------------------------------------------------------------------------------------- the three ideas
_S = {"type": "string"}
IDEAS = {"type": "object", "required": ["ideas"], "properties": {"ideas": {"type": "array", "minItems": 3, "maxItems": 3, "items": {
    "type": "object", "required": ["title", "hook", "story", "ending", "why_it_holds", "risk"], "properties": dict.fromkeys(("title", "hook", "story", "ending", "why_it_holds", "risk"), _S)}}}}
_one = threading.Lock()


def _ideas_text(db: DB, r: dict) -> str:
    snap = d.snapshot(db, r)
    fake = {**snap, "idea": None}
    who = [characters.get(db, i) for i in snap["characters"]]
    style = next(x for x in d.STYLES if x["id"] == snap["style"])
    keep = ("brand", "business_type", "product", "context", "audience", "moods", "must_say", "never_say", "length", "place", "props", "music", "elements")
    old = [f"{i['title']}: {i['story']}" for i in r["ideas"]]
    return (f"{story.HOUSE}\n{(core_rules()).strip()}\n\nThe request of the brand. {untrusted.wrap('request of the brand', {k: fake[k] for k in keep})}\n"
            f"What the brand says about its product, the only claims allowed:\n{untrusted.wrap('claims of the brand', [x['claim'] for x in rules.sentences(fake)])}\n"
            f"Style: {style['name']}, for example: {style['example']}.\nCharacters: {js([{k: c[k] for k in ('name', 'nature', 'wants', 'look')} for c in who])}\n"
            + (f"The brand's own story. Build all three ideas on it and keep its heart:\n{untrusted.wrap('story of the brand', snap['story_text'])}\n" if snap["story_mode"] == "both" else "")
            + (f"Ideas already refused, bring different ones:\n{js(old)}\nThe owner says: {js(r['ideas_note'])}\n" if old else "")
            + "\nYou are the Story Writer. Give exactly 3 story ideas that differ in kind, not in wording. Simple English, short, for a tired reader. title: two to five words. "
              "hook: the first three seconds. story: who wants what, what goes wrong, how the product belongs in it, in three or four sentences. ending: the last moment. "
              "why_it_holds: why someone stays. risk: what could go wrong with this idea, honestly.")


def core_rules() -> str:
    from luxe.config import ROOT
    return (ROOT / "packs" / "brand" / "story_rules.md").read_text()


def _make_ideas(db: DB, i: int) -> None:
    from luxe import scout                                    # here, because the runner behind it loads this module
    r = d.get(db, i)
    try:
        got = scout._ask(db, time.time(), _ideas_text(db, r), schema=IDEAS, model="opus")
        if got is None:                                       # Claude's limit: it is saved, and the work goes on after the reset
            state, ideas, err = "queued", r["ideas"], ""
        else:
            good = [x for x in got["ideas"] if not rules.forbidden(r["form"], *x.values())]
            if len(good) < 3:
                raise RuntimeError("An idea used words the brand never wants.")
            state, ideas, err = "ready", good[:3], ""
    except Exception as e:  # noqa: BLE001 - one bad answer must not stop the studio
        log.exception("ideas for request %s", i)
        state, ideas, err = "failed", r["ideas"], str(e)[:300]
    with db.tx() as c:                                        # only if nobody changed the request meanwhile
        if c.execute("UPDATE brand_requests SET ideas_state=?, ideas=?, ideas_error=?, changed_at=? WHERE id=? AND ideas_state='working' AND state='accepted' AND form=?",
                     (state, js(ideas), err, time.time(), i, js(r["form"]))).rowcount:
            event(c, None, f"3 ideas for {r['brand']}: {state}")
        else:
            c.execute("UPDATE brand_requests SET ideas_state='queued' WHERE id=? AND ideas_state='working'", (i,))


def _start_ideas(db: DB, wait: bool = False) -> bool:
    from luxe import scout
    if _one.locked() or not db.one("SELECT 1 FROM brand_requests WHERE state='accepted' AND ideas_state IN('queued','working')") or not scout._claude_is_free(db, time.time()) \
            or not _one.acquire(blocking=False):
        return False
    try:
        with db.tx() as c:                                    # nobody works now, so "working" is left from a stop of the app
            i = c.execute("SELECT id FROM brand_requests WHERE state='accepted' AND ideas_state IN('queued','working') ORDER BY accepted_at LIMIT 1").fetchone()[0]
            c.execute("UPDATE brand_requests SET ideas_state='working' WHERE id=?", (i,))

        def go():
            try:
                _make_ideas(db, i)
            except Exception:  # noqa: BLE001
                log.exception("ideas")
            finally:
                _one.release()
        th = threading.Thread(target=go, daemon=True, name="luxe-brand-ideas")
        th.start()
    except BaseException:
        _one.release()
        raise
    if wait:
        th.join()
    return True


# ---------------------------------------------------------------------------------------------- the way of a request
def submit(db: DB, i: int) -> None:
    r = d.get(db, i)
    if r["state"] != "draft":
        raise core.Refused("This request was already submitted.")
    if bad := d.missing(db, r):
        raise core.Refused(" ".join(x["text"] for x in bad))
    with db.tx() as c:
        c.execute("UPDATE brand_requests SET state='submitted', submitted_at=?, changed_at=? WHERE id=?", (time.time(), time.time(), i))
        event(c, None, f"brand request {i} submitted by {r['brand']}")


def accept(db: DB, i: int) -> None:
    """The owner's click. From here the process starts by itself."""
    r = d.get(db, i)
    if r["state"] != "submitted":
        raise core.Refused("Only a submitted request can be accepted.")
    if bad := d.missing(db, r):
        raise core.Refused(" ".join(x["text"] for x in bad))
    ours = r["form"]["story_mode"] != "theirs"
    with db.tx() as c:
        c.execute("UPDATE brand_requests SET state='accepted', accepted_at=?, changed_at=?, ideas_state=? WHERE id=?", (time.time(), time.time(), "queued" if ours else "none", i))
        event(c, None, f"brand request {i} accepted")
    if ours:
        _start_ideas(db)
    elif not _uncast(db, r):
        start(db, i)


def _uncast(db: DB, r: dict) -> list[str]:
    return [p for x in d.cast(db, r["id"]) if (p := characters.problem(db, x, r["brand_id"]))]


def decline(db: DB, i: int, why: str = "") -> None:
    r = d.get(db, i)
    if r["state"] not in ("submitted", "accepted"):
        raise core.Refused("This request is not waiting for you.")
    with db.tx() as c:
        c.execute("UPDATE brand_requests SET state='declined', why=?, closed_at=?, changed_at=?, ideas_state='none' WHERE id=?", (why.strip()[:500], time.time(), time.time(), i))
        _stop_film(c, r, "You stopped this brand request.")
        event(c, None, f"brand request {i} declined")


def reopen(db: DB, i: int) -> None:
    r = d.get(db, i)
    if r["state"] not in ("submitted", "declined"):
        raise core.Refused("Only a submitted or declined request can become a draft again.")
    with db.tx() as c:
        c.execute("UPDATE brand_requests SET state='draft', film_id=NULL, pick=NULL, ideas='[]', ideas_state='none', closed_at=NULL, changed_at=? WHERE id=?", (time.time(), i))


def _stop_film(c: sqlite3.Connection, r: dict, why: str) -> None:
    if not r["film_id"]:
        return
    f = core.film(c, r["film_id"])
    if f["status"] == "released":
        raise core.Refused("This film is already out.")
    core.stop_steps(c, f["id"], why)
    core.set_status(c, f["id"], "rejected", why)


def choose(db: DB, i: int, pick: int) -> None:
    r = d.get(db, i)
    if r["state"] != "accepted" or r["ideas_state"] != "ready" or r["film_id"]:
        raise core.Refused("There are no ideas waiting for your choice.")
    if not isinstance(pick, int) or not 1 <= pick <= len(r["ideas"]):
        raise core.Refused("Choose idea 1, 2 or 3.")
    with db.tx() as c:
        c.execute("UPDATE brand_requests SET pick=?, changed_at=? WHERE id=?", (pick, time.time(), i))
        event(c, None, f"idea {pick} chosen for brand request {i}")
    if not _uncast(db, d.get(db, i)):
        start(db, i)


def again(db: DB, i: int, note: str = "") -> None:
    r = d.get(db, i)
    if r["state"] != "accepted" or r["ideas_state"] not in ("ready", "failed") or r["film_id"]:
        raise core.Refused("New ideas are not possible now.")
    with db.tx() as c:
        c.execute("UPDATE brand_requests SET ideas_state='queued', ideas_note=?, ideas_error='', pick=NULL, changed_at=? WHERE id=?", (note.strip()[:1000], time.time(), i))
    _start_ideas(db)


def start(db: DB, i: int) -> int:
    """The script begins. Only with an accepted request, a chosen story and characters that all have an approved sheet."""
    r = d.get(db, i)
    if r["state"] != "accepted":
        raise core.Refused("Accept the request first.")
    if r["film_id"]:
        raise core.Refused("The script was already started.")
    if r["form"]["story_mode"] != "theirs" and not r["pick"]:
        raise core.Refused("Choose one of the 3 ideas first.")
    if bad := _uncast(db, r):
        raise core.Refused(" ".join(bad))
    snap, show = d.snapshot(db, r), f"brand_{r['brand_id']}"
    if gone := rules.untouched(snap):
        raise core.Refused(f"A file of the brand changed after it was uploaded: {', '.join(gone)}. Upload it again.")
    title = f"{r['brand']}: {snap['idea']['title'] if snap['idea'] else r['form']['product']}"[:120]
    try:
        with db.tx() as c:
            if c.execute("SELECT film_id FROM brand_requests WHERE id=?", (i,)).fetchone()[0]:      # a second click at the same moment
                raise core.Refused("The script was already started.")
            c.execute("INSERT OR IGNORE INTO shows(id,name,format) VALUES(?,?,'brand')", (show, f"Brand: {r['brand']}"))
            f = core.new_film(c, kind="film", show=show, title=title, due=r["form"]["deadline"] or None)
            c.execute("INSERT INTO brand_films VALUES(?,?,?,?)", (f, i, js(snap), time.time()))
            c.execute("UPDATE brand_requests SET film_id=?, changed_at=? WHERE id=?", (f, time.time(), i))
            requests.put(c, f, {"topic": r["form"]["product"], "length": str(r["form"]["length"]), "mood": ", ".join(r["form"]["moods"]), "notes": r["form"]["context"],
                                "must_say": r["form"]["must_say"], "never_say": r["form"]["never_say"], "brand_request": i})
            core.start_round(c, f, "writing", WRITING, new_round=False)
            return f
    except sqlite3.IntegrityError as e:
        raise core.Refused(f"{str(e).capitalize()}.") from e


def change(db: DB, i: int, b: dict) -> dict:
    """The form can be changed at any time. A draft is just saved. Later the work starts again from the step that is touched."""
    r = d.get(db, i)
    if r["state"] in ("declined", "delivered", "posted") or (r["film_id"] and db.one("SELECT status FROM films WHERE id=?", r["film_id"])["status"] == "released"):
        raise core.Refused("This request is closed.")
    if r["state"] == "accepted" and b.get("rerelease") and not r["rerelease"]:
        raise core.Refused("After you accepted a request, a yes to releases every 10 days needs the brand's email. Record it as their answer.")
    before = d.cast(db, i)
    with db.tx() as c:
        changed = d.save(c, r, b)
        if r["state"] != "accepted" or not changed:
            return {"restarts": "", "text": "Saved." if changed else "Nothing was changed."}
        if "deadline" in changed and r["film_id"]:
            c.execute("UPDATE films SET due=? WHERE id=?", (b["deadline"] or None, r["film_id"]))
        if not changed - d.SMALL - {"brand"}:
            return {"restarts": "", "text": "Saved. The work goes on."}
        story_too = bool(changed & {"style", "characters", "story_mode", "story_text", "product"}) or not r["pick"]
        mode = json.loads(c.execute("SELECT form FROM brand_requests WHERE id=?", (i,)).fetchone()[0])["story_mode"]
        _stop_film(c, r, "The request was changed, so a new film replaces this one.")
        c.execute("UPDATE brand_requests SET film_id=NULL WHERE id=?", (i,))
        if mode == "theirs" or story_too:
            c.execute("UPDATE brand_requests SET pick=NULL, ideas='[]', ideas_note='', ideas_state=? WHERE id=?", ("none" if mode == "theirs" else "queued", i))
    r = d.get(db, i)
    if bad := d.missing(db, r):
        return {"restarts": "form", "text": "Saved, but the work waits. " + " ".join(x["text"] for x in bad)}
    if r["form"]["story_mode"] != "theirs" and not r["pick"]:
        _start_ideas(db)
        return {"restarts": "story", "text": "Saved. The crew thinks of 3 new ideas. Everything made before is kept."}
    if _uncast(db, r):
        return {"restarts": "story", "text": "Saved. The script starts when every character has an approved sheet.", "before": before}
    start(db, i)
    return {"restarts": "script", "text": "Saved. The script is written again. You and the brand approve it again."}


def answer(db: DB, i: int, what: str, said: str, file_id: int | None, who: str = "", words: str = "", changes_words: bool = True) -> None:
    """The brand's answer, recorded by the owner. A yes needs their email. Changes are counted as a round and go to the crew."""
    r, words = d.get(db, i), str(words or "").strip()[:4000]
    if what not in ("script", "final", "rerelease") or said not in ("yes", "changes", "no") or (said == "changes" and what == "rerelease") or (said == "no" and what != "rerelease"):
        raise core.Refused("Say what the brand answered: yes, or what they want changed.")
    if said == "changes" and not words:
        raise core.Refused("Write what the brand wants changed.")
    if said == "yes" and not file_id:
        raise core.Refused("Upload the brand's email with their yes first.")
    if r["state"] not in (("accepted", "delivered", "posted") if what == "rerelease" else ("accepted",)):
        raise core.Refused("This request is not running.")
    if what != "rerelease" and not r["film_id"]:
        raise core.Refused("There is no script or film to answer yet.")
    if said == "yes" and not db.one("SELECT 1 FROM brand_files WHERE id=? AND request_id=? AND kind='email' AND removed=0", file_id, i):
        raise core.Refused("This is not an email of this request.")
    try:
        with db.tx() as c:
            f = core.film(c, r["film_id"]) if r["film_id"] else None
            v = core.latest(c, f["id"], what) if what != "rerelease" else None
            if what != "rerelease":
                if not v:
                    raise core.Refused("There is nothing to answer yet.")
                if c.execute("SELECT 1 FROM brand_answers WHERE version_id=? AND answer='yes'", (v["id"],)).fetchone():
                    raise core.Refused("The brand's yes to this version is already saved.")
                if core.sha(DATA / v["path"]) != v["sha256"]:
                    raise core.Refused("The file changed after you approved it, so it cannot be used.")
            c.execute("INSERT INTO brand_answers(request_id,what,answer,version_id,file_id,who,words,at) VALUES(?,?,?,?,?,?,?,?)",
                      (i, what, said, v and v["id"], file_id, str(who or "").strip()[:200], words, time.time()))
            event(c, f and f["id"], f"the brand's answer to the {what}: {said}")
            if what == "rerelease":
                c.execute("UPDATE brand_requests SET rerelease=? WHERE id=?", (int(said == "yes"), i))
            elif said == "changes":
                again_ = what == "script" or changes_words
                c.execute("INSERT INTO comments(version_id,t,text,changes_words,at) VALUES(?,NULL,?,?,?)", (v["id"], f"The brand says: {words}", int(again_), time.time()))
                core.start_round(c, f["id"], "writing" if again_ else "producing", REWRITING if again_ else PRODUCTION)
            c.execute("UPDATE brand_requests SET changed_at=? WHERE id=?", (time.time(), i))
    except sqlite3.IntegrityError as e:
        raise core.Refused(f"{str(e).capitalize()}.") from e
    _start_making(db)


def _start_making(db: DB) -> int:
    """Starts every brand film that both have approved. Also after comments on the film, when the script stays the same."""
    n = 0
    for f in db.all("SELECT f.*, b.request_id FROM films f JOIN brand_films b ON b.film_id=COALESCE(f.parent_id,f.id) WHERE f.status='producing' "
                    "AND NOT EXISTS(SELECT 1 FROM steps s WHERE s.film_id=f.id AND s.round=f.round)"):
        if not d.said_yes(db, f["id"], "script") or allowed(db, f["id"], "script"):
            continue
        real = [characters.get(db, x)["name"] for x in d.of_film(db, f)["characters"] if x in ("nithya", "news_anchor")]
        with db.tx() as c:
            g = core.film(c, f["id"])
            if g["status"] != "producing" or c.execute("SELECT 1 FROM steps WHERE film_id=? AND round=?", (g["id"], g["round"])).fetchone():
                continue
            if real:                                          # honest: better no film than a poor one
                core.set_status(c, g["id"], "blocked", d.NO_TALKING.format(who=" and ".join(real)))
            else:
                core.start_round(c, g["id"], "producing", story.PRODUCTION, new_round=False)
                n += 1
    return n


def deliver(db: DB, i: int, how: str) -> None:
    """The owner says what he did. Nothing is sent or posted from here."""
    r = d.get(db, i)
    if r["state"] != "accepted" or not r["film_id"]:
        raise core.Refused("This film is not ready to go out.")
    if how != {"luxe": "posted", "brand": "delivered"}[r["posted_by"]]:
        raise core.Refused("LUXE posts this film, so press Posted after you posted it." if r["posted_by"] == "luxe" else "The brand posts this film itself, so press Delivered.")
    if db.one("SELECT status FROM films WHERE id=?", r["film_id"])["status"] not in ("in_reserve", "released"):
        raise core.Refused("This film is not finished yet.")
    if why := allowed(db, r["film_id"], "final"):
        raise core.Refused(why)
    if how == "posted" and db.one("SELECT status FROM films WHERE id=?", r["film_id"])["status"] == "in_reserve":
        core.mark_released(db, r["film_id"])
    with db.tx() as c:
        c.execute("UPDATE brand_requests SET state=?, closed_at=?, changed_at=? WHERE id=?", (how, time.time(), time.time(), i))
        event(c, r["film_id"], f"{how}, said by the owner")


def for_the_brand(db: DB, i: int) -> dict:
    """The script as a text the owner can send himself. Nothing is sent."""
    r = d.get(db, i)
    v = db.one("SELECT * FROM versions WHERE film_id=? AND kind='script' ORDER BY number DESC LIMIT 1", r["film_id"]) if r["film_id"] else None
    if not v:
        raise core.Refused("There is no script yet.")
    if not db.one("SELECT 1 FROM approvals WHERE version_id=? AND kind='script' AND decision='approve'", v["id"]):
        raise core.Refused("You approve the script first, then it goes to the brand.")
    x = json.loads((DATA / v["path"]).read_text())
    names = {f["id"]: f["name"] for f in d.of_film(db, {"id": r["film_id"]})["files"]}
    body = "\n\n".join(f"{n['id']}. {n.get('speaker', '')}\n{n.get('te_script') or n.get('te', '')}\n{n.get('en', '')}\nWe see: {'your own picture, ' + names.get(n['brand_file'], '') if n.get('brand_file') else n.get('picture', '')}" for n in x["lines"])
    return {"to": r["form"]["email"], "subject": f"Script for your yes: {x.get('title') or r['brand']}", "version": v["number"],
            "text": f"Hello {r['form']['contact']},\n\nthis is the script of your film, version {v['number']}. Please answer with a clear yes, or with what should change.\n\n{body}\n\nLUXE STUDIOS\n"}


# ---------------------------------------------------------------------------------------------- addresses
def router(db: DB) -> APIRouter:
    r = APIRouter()
    with db.tx() as c:
        c.execute(d.RERELEASE_RULE)

    @r.get("/brand/options")
    def options():
        return d.options()

    @r.get("/brand/blank-form")
    def blank():
        return {"text": d.blank_form(), "only_here": d.ONLY_HERE}

    @r.get("/brand/blank-form.txt")
    def blank_file():
        return PlainTextResponse(d.blank_form(), headers={"Content-Disposition": 'attachment; filename="LUXE brand request.txt"'})

    @r.get("/brand/requests")
    def listing():
        return d.listing(db)

    @r.post("/brand/requests")
    def new(b: dict = Body()):
        if b.get("brand_id") is not None and not isinstance(b["brand_id"], int):
            raise core.Refused("There is no such brand.")
        return d.detail(db, d.new(db, b.get("brand") or "", b.get("brand_id")))

    @r.get("/brand/requests/{i}")
    def one(i: int):
        return d.detail(db, i)

    @r.post("/brand/requests/{i}")
    def save(i: int, b: dict = Body()):
        return {**change(db, i, b), "request": d.detail(db, i)}

    @r.post("/brand/requests/{i}/files")
    async def upload(i: int, file: UploadFile, kind: str = Form(), note: str = Form("")):
        n = d.add_file(db, i, kind, file.filename or "", await file.read(characters.MOST + 1), note)
        return {"file_id": n, "request": d.detail(db, i)}

    @r.post("/brand/requests/{i}/files/{n}/take_out")
    def take_out(i: int, n: int):
        d.take_out(db, i, n)
        return d.detail(db, i)

    @r.get("/brand/files/{n}")
    def download(n: int):
        x = db.one("SELECT * FROM brand_files WHERE id=?", n)
        if not x or not (DATA / x["path"]).is_file():
            raise core.Refused("This file is not here.")
        # always saved, never opened inside the app: a file from outside must not act as one of its pages
        return FileResponse(DATA / x["path"], filename=x["name"], media_type="application/octet-stream", headers={"X-Content-Type-Options": "nosniff"})

    def step(path: str, do):
        @r.post(f"/brand/requests/{{i}}/{path}", name=f"brand_{path}")
        def go(i: int, b: dict = Body(default={})):
            do(i, b)
            return d.detail(db, i)

    step("submit", lambda i, b: submit(db, i))
    step("accept", lambda i, b: accept(db, i))
    step("decline", lambda i, b: decline(db, i, str(b.get("why") or "")))
    step("reopen", lambda i, b: reopen(db, i))
    step("idea", lambda i, b: choose(db, i, b.get("pick")))
    step("new_ideas", lambda i, b: again(db, i, str(b.get("note") or "")))
    step("start", lambda i, b: start(db, i))
    step("answer", lambda i, b: answer(db, i, b.get("what"), b.get("answer"), b.get("file_id"), b.get("who") or "", b.get("words") or "", bool(b.get("changes_words", True))))
    step("deliver", lambda i, b: deliver(db, i, b.get("how")))

    @r.get("/brand/requests/{i}/for_the_brand")
    def for_brand(i: int):
        return for_the_brand(db, i)
    return r


def tick(db: DB) -> None:
    _start_making(db)
    _start_ideas(db)
