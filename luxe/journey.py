"""The journey of one film or news item: which stage it is in, who works there, and what each stage really made.

It only reads. Everything shown comes from saved steps, versions, approvals, comments and events. Nothing is guessed."""
from __future__ import annotations

import json
import sqlite3

from luxe import trouble
from luxe.config import DATA
from luxe.db import DB, NEWS

# id, name, who does it, what happens there
FILM = [
    ("idea", "Idea", "You", "You choose the show, the topic and the date in the calendar."),
    ("research", "Research", "Researcher", "The Researcher searches the web, opens the pages and keeps only facts with a source."),
    ("story", "Story", "Story Writer", "The Story Writer thinks of different ideas and picks the strongest one."),
    ("script", "Script", "Dialogue Writer", "The Dialogue Writer writes every line. The Script Supervisor checks it."),
    ("yes_script", "Your yes to the script", "You", "You read the script. Nothing is filmed before you approve it."),
    ("places", "Characters and places", "Production Designer", "The crew makes a picture of every character and place, so they look the same in each shot."),
    ("shots", "Shots", "Animation Director", "The crew makes each shot of the film."),
    ("sound", "Voice and sound", "Dubbing Artist", "The crew makes the voices, the music and the sounds."),
    ("edit", "Edit", "Editor", "The Editor joins the shots, the voices and the sound into one film."),
    ("checks", "Checks", "Script Supervisor", "The finished film is measured: length, sound level, studio mark and ending."),
    ("yes_final", "Your yes to the film", "You", "You watch the film. Nothing goes out before you approve it."),
    ("ready", "Ready to post", "You", "The film waits in the release folder. You post it by hand."),
    ("posted", "Posted", "You", "The film is out."),
]
NEWS_STAGES = [
    ("found", "Found", "News Editor", "The desk collects reports about the same story."),
    ("checked", "Checked", "Verifier", "The Verifier compares the reports. A story needs two independent sources, or one official one."),
    ("written", "Written", "Telugu News Writer", "The story is written in Telugu, Hindi and English. The Standards Editor reads it and looks for a reason to stop it."),
    ("designed", "Designed", "Visual Editor", "The picture or video is made and checked."),
    ("ready", "Ready to post", "You", "It waits in the release folder. You post it by hand, or pull it back."),
    ("posted", "Posted", "You", "The story is out."),
]
# The one table from step names to stages: step name -> (stage of a film, stage of a news item, what the agent is doing).
# None: it belongs to the stage of the step before it. A name that is not here still shows up, in the same way.
STEPS = {
    "research": ("research", "checked", "looking for facts and opening the sources"),
    "ideas": ("story", "written", "writing different ideas and choosing one"),
    "script": ("script", "written", "writing the script"),
    "check": ("script", "written", "checking every line of the script"),
    "recheck": ("script", "written", "checking the lines you changed"),
    "shorten": ("script", "written", "making the script shorter, because the voices cannot say it in time"),
    "write": ("script", "written", "writing the words"),
    "standards": ("script", "written", "reading the words and looking for a reason to stop them"),
    "reader": ("script", None, "reading it as a stranger and looking for a reason to stop it"),
    "talk": ("research", "checked", "reading what people say about the movie"),
    "opinions": ("script", "written", "checking that every opinion is a real one"),
    "gate": ("places", "designed", "asking for the guest's permission, face and voice"),
    "cards": ("shots", "designed", "making the pictures of the stories"),
    "anchor": ("shots", "designed", "making the anchor"),
    "cast": ("places", "designed", "choosing the characters"),
    "characters": ("places", "designed", "making pictures of the characters"),
    "places": ("places", "designed", "making pictures of the places"),
    "looks": ("places", "designed", "making pictures of the characters and places"),
    "design": ("places", "designed", "planning the look"),
    "picture": ("shots", "designed", "making the picture"),
    "shot_plan": ("shots", "designed", "planning the shots"),
    "plan": ("places", "designed", "planning the shots, the characters and the places"),
    "pictures": ("shots", "designed", "making the pictures"),
    "shots": ("shots", "designed", "making the shots"),
    "motion": ("shots", "designed", "making the pictures move"),
    "voice": ("sound", "designed", "making the voices"),
    "music": ("sound", "designed", "making the music"),
    "sound": ("sound", "designed", "making the sounds"),
    "mix": ("sound", "designed", "balancing voices, music and sounds"),
    "subtitles": ("edit", "designed", "placing the subtitles"),
    "edit": ("edit", "designed", "joining everything into one film"),
    "video": ("edit", "designed", "making the video"),
    "checks": ("checks", "designed", "measuring the finished film"),
    "score": ("checks", "designed", "scoring the finished film"),
}
FROM_PARENT = ("idea", "research", "story", "script", "yes_script")       # an English version uses the Telugu film's script
MEDIA = {".png": "image", ".jpg": "image", ".mp4": "video", ".wav": "sound", ".mp3": "sound"}
YES = {"yes_script": "script", "yes_final": "final"}


def _placed(steps: list[dict], col: int) -> list[dict]:
    """Gives every step its stage."""
    last = {}
    for s in steps:
        known = STEPS.get(s["name"])
        s["known"] = bool(known)
        s["stage"] = (known and known[col]) or last.get(s["round"], "checked" if col else "script")
        last[s["round"]] = s["stage"]
    return steps


def _load(db: DB, f: dict) -> dict:
    news = f["kind"] in NEWS
    root = f["parent_id"] or f["id"]
    q = "SELECT id,film_id,round,name,kind,agent,status,output,error,started,ended FROM steps WHERE film_id=? ORDER BY round,id"
    steps = _placed(db.all(q, f["id"]), int(news))
    if root != f["id"]:
        steps = [s for s in _placed(db.all(q, root), 0) if s["stage"] in FROM_PARENT] + [s for s in steps if s["stage"] not in FROM_PARENT]
    a = db.all("SELECT * FROM approvals WHERE film_id=? OR (film_id=? AND kind='script') ORDER BY id", f["id"], root)
    v = db.all("SELECT id,film_id,kind,number,change_plan,checks,meta,made_at FROM versions WHERE film_id=? OR (film_id=? AND kind='script') ORDER BY id", f["id"], root)
    return {"news": news, "root": root, "steps": steps, "approvals": a, "versions": v}


def _approved(d: dict, kind: str) -> bool:
    last = next((v for v in reversed(d["versions"]) if v["kind"] == kind), None)
    return bool(last) and any(a["version_id"] == last["id"] and a["decision"] == "approve" for a in d["approvals"])


def _here(f: dict, d: dict, ids: list[str]) -> tuple[str, str, dict | None]:
    """The stage it is in now, the state of that stage, and the step that decides it."""
    news, st = d["news"], f["status"]
    mine = [s for s in d["steps"] if s["film_id"] == f["id"] and s["round"] == f["round"]]
    todo = next((s for s in mine if s["status"] != "done"), None)
    failed = next((s for s in mine if s["status"] == "failed"), None)
    after = "written" if news else "places"
    if st == "planned":
        return ids[0], "done", None
    if st == "idea_wait":
        return ids[0], "waiting", None
    if st in ("script_wait", "final_wait"):
        return ({"script_wait": "written", "final_wait": "ready"} if news else {"script_wait": "yes_script", "final_wait": "yes_final"})[st], "waiting", None
    if st in ("writing", "producing"):
        if todo:
            return todo["stage"], "now" if todo["status"] == "running" else "queued", todo
        if st == "writing":
            return ids[1], "next", None
        return "designed" if news else after, "next", None
    if st in ("approved", "in_reserve"):
        return "ready", "ready", None
    if st == "released":
        return "posted", "done", None
    if st == "blocked":
        checks = next((v["checks"] for v in reversed(d["versions"]) if v["kind"] == "final" and v["film_id"] == f["id"]), "[]")
        if failed or todo:
            return (failed or todo)["stage"], "blocked", failed
        if any(not c["ok"] for c in json.loads(checks)):
            return "designed" if news else "checks", "blocked", None
        if news:
            return (mine[-1]["stage"] if mine else "found"), "blocked", None
        return (after if _approved(d, "script") else "yes_script" if any(v["kind"] == "script" for v in d["versions"]) else ids[1]), "blocked", None
    # rejected or expired
    no = next((a for a in reversed(d["approvals"]) if a["film_id"] == f["id"]), None)
    if no and no["decision"] == "reject":
        return ("ready" if no["kind"] == "final" else "written") if news else "yes_" + no["kind"], "ended", None
    if any(a["film_id"] == f["id"] and a["kind"] == "final" and a["decision"] == "approve" for a in d["approvals"]):
        return "ready", "ended", None
    return (mine[-1]["stage"] if mine else ids[0]), "ended", None


def _brand_waits(db: DB, f: dict) -> str:
    from luxe.wings import brand
    if not db.one("SELECT 1 FROM shows WHERE id=? AND format='brand'", f["show"]):
        return ""
    return brand.allowed(db, f["id"], "script" if f["status"] == "producing" else "final") or ""


def _sentence(db: DB, f: dict, state: str, step: dict | None, paused: bool) -> str:
    st, news = f["status"], f["kind"] in NEWS
    if state == "queued" and (t := trouble.of(db, f)) and not (paused and step and step["kind"] == "agent"):
        return f"Waiting. {t['reason']}"
    if step and state in ("now", "queued"):
        who, doing = step["agent"] or "The crew", STEPS.get(step["name"], ("", "", "working on: " + step["name"].replace("_", " ")))[2]
        if state == "now":
            return f"{who} is {doing}."
        return f"{'Waiting for the Claude limit' if paused and step['kind'] == 'agent' else 'In the queue'}. Next, {who}: {doing}."
    if state == "blocked":
        return f"Stopped. {f['blocked_why'] or 'No reason was saved.'}"
    if state == "ended":
        r = db.one("SELECT what FROM events WHERE film_id=? ORDER BY id DESC LIMIT 1", f["id"])
        why = r["what"].partition(": ")[2] if r else ""
        return ("Ended. " + why) if why else "Expired. It will not be posted." if st == "expired" else "You rejected it."
    if st == "idea_wait":
        return "Waiting for you: choose the idea."
    if st in ("producing", "in_reserve", "approved") and not news and (why := _brand_waits(db, f)):
        return why
    if st in ("script_wait", "final_wait"):
        return ("Waiting for you: it did not pass the news checks by itself." if news else
                "Waiting for you: read the script." if st == "script_wait" else "Waiting for you: watch the film.")
    return {"planned": "Planned. Work has not started.", "writing": "Work starts soon.", "producing": "Approved. Waiting for the picture engine.",
            "released": "Posted.", "approved": "Approved.", "in_reserve": "Checked automatically. Ready to post by hand." if news else "Ready. Post it by hand."}.get(st, "")


def needs(f: dict) -> str:
    """What the owner has to do now, or ""."""
    news = f["kind"] in NEWS
    return {"idea_wait": "Choose the idea.", "script_wait": "Read the script and answer.", "final_wait": "Watch it and answer.", "in_reserve": "Post it by hand, then press Posted.",
            "blocked": "Look at why it stopped."}.get(f["status"], "") if not (news and f["status"] == "in_reserve") else "Post it by hand, or pull it back."


def then(f: dict) -> str:
    """What happens after this, and when."""
    due = f" It is planned for {f['due']}." if f["due"] else ""
    if f["kind"] == "bulletin" and f["status"] == "final_wait":
        return f"If you do not answer, it goes on at its time, {f['due']}, but only with the anchor and copyright checks passed."
    if f["kind"] in NEWS:
        return {"in_reserve": "It is out only after you post it.", "released": "Nothing more. News is never released again."}.get(f["status"], "")
    return {"planned": "The crew starts with the research a few days before the date." + due, "writing": "The script comes to you." + due, "script_wait": "After your yes the film is made." + due,
            "producing": "The film comes to you." + due, "final_wait": "After your yes it goes to the release folder with its post pack." + due, "approved": "Its post pack is made." + due,
            "in_reserve": "After you post it, it comes back in 10 days with a new hook." + due, "released": "It goes out again every 10 days. The dates are in the release calendar."}.get(f["status"], "")


def _states(f: dict, d: dict, table: list) -> tuple[str, str, dict | None, dict[str, str]]:
    ids = [x[0] for x in table]
    here, state, step = _here(f, d, ids)
    h, out = ids.index(here), {}
    off = state in ("ended",) or here == "posted"
    for i, sid in enumerate(ids):
        own = [s for s in d["steps"] if s["stage"] == sid]
        now = [s for s in own if s["film_id"] == f["id"] and s["round"] == f["round"]]
        if i == h:
            out[sid] = state
        elif i < h:
            if sid in YES:
                out[sid] = "done" if _approved(d, YES[sid]) else "skipped"
            elif any(s["status"] != "done" for s in now):     # the voices are made before the pictures, so an earlier stage can still be ahead
                out[sid] = "skipped" if off else "later"
            else:
                out[sid] = "done" if own or sid in ("idea", "found", "ready") else "skipped"
        elif now and all(s["status"] == "done" for s in now):
            out[sid] = "done"                                 # some later work can be finished first, such as the voices
        elif any(s["status"] == "running" for s in now):
            out[sid] = "now"
        else:
            out[sid] = "skipped" if off else "later"
    if state != "next" and not off and state != "blocked":
        n = next((sid for sid in ids if out[sid] == "later"), None)
        if n:
            out[n] = "next"
    return here, state, step, out


def short(db: DB, f: dict, paused: bool = False) -> dict:
    """One line for the lists: the stages with their state, and one plain sentence."""
    table = NEWS_STAGES if f["kind"] in NEWS else FILM
    d = _load(db, f)
    here, state, step, out = _states(f, d, table)
    return {"here": here, "sentence": _sentence(db, f, state, step, paused), "needs": needs(f), "then": then(f), "stages": [{"id": i, "name": n, "state": out[i]} for i, n, _, _ in table]}


# -- what a stage made --------------------------------------------------------------------------------------
def _files(x, key: str = "") -> list[dict]:
    """Every picture, film or sound named in a step's result that is really on the disk, with the words saved next to it."""
    if isinstance(x, list):
        return [r for y in x for r in _files(y, key)]
    if not isinstance(x, dict):
        kind = MEDIA.get("." + x.rsplit(".", 1)[-1].lower()) if isinstance(x, str) and len(x) < 400 and "\n" not in x else None
        if not kind:
            return []
        if x.startswith("/") or ".." in x.split("/") or not (DATA / x).is_file():
            return []
        return [{"path": x, "kind": kind, "label": "" if key in ("file", "path") else key.replace("_", " ")}]
    out = []
    for k, v in x.items():
        for r in _files(v, k):
            for a, b in (("shot", "shot"), ("line", "line"), ("t0", "t0"), ("t1", "t1"), ("seconds", "seconds"), ("name", "name"), ("title", "name"), ("note", "note")):
                if isinstance(x.get(a), (str, int, float)) and b not in r and not isinstance(v, (dict, list)):
                    r[b] = x[a]
            out.append(r)
    return out


def _made(db: DB, f: dict, d: dict, sid: str, steps: list[dict]) -> dict:
    """Facts for one stage. Only keys that have something are sent."""
    out: dict = {}
    done = {}
    for s in steps:                                           # the newest finished result of each step
        if s["status"] == "done" and s["output"]:
            done[s["name"]] = json.loads(s["output"])
    if sid == "idea":
        row = db.one("SELECT r.*, w.name show_name FROM calendar_rows r LEFT JOIN shows w ON w.id=r.show WHERE r.id=?", f["row_id"]) if f["row_id"] else None
        if row:
            out["plan"] = {"date": row["date"], "show": row["show_name"] or row["show"], "topic": row["topic"], "languages": row["languages"], "platforms": row["platforms"], "notes": row["notes"]}
    if sid == "found":
        out["reports"] = _reports(db, f)
    if d["news"] and sid == "checked":
        out["claims"] = _claims(db, f)
    elif isinstance(done.get("research"), dict):
        r = done["research"]
        out["facts"] = [{"number": i, "claim": x.get("claim", ""), "title": x.get("title", ""), "link": x.get("link", ""), "confidence": x.get("confidence", "")} for i, x in enumerate(r.get("facts") or [], 1)]
        out["careful"] = r.get("careful") or ""
    if isinstance(done.get("ideas"), dict):
        i = done["ideas"]
        out["ideas"] = [{**{k: o.get(k, "") for k in ("hook", "story", "why_it_holds", "risk")}, "picked": n == i.get("pick")} for n, o in enumerate(i.get("options") or [], 1)]
        out["why"] = i.get("why", "")
    if isinstance(done.get("check"), dict):
        out["changed"] = done["check"].get("changed") or []
    w = done.get("write")
    if isinstance(w, dict) and "headline" in w:
        out["words"] = {"headline": w["headline"], "headline_en": w.get("headline_en", ""), "facts": [x.get("te", "") for x in w.get("facts") or []], "caption": w.get("caption", "")}
    for s in reversed(steps):                                 # someone inside the crew sent it back
        r = json.loads(s["output"]) if s["name"] == "standards" and s["status"] == "done" and s["output"] else {}
        if r.get("ok") is False:
            out.setdefault("sent_back", []).insert(0, {"by": s["agent"], "at": s["ended"], "problems": [p.get("what", "") for p in r.get("problems") or []]})
    if sid in ("script", "written"):
        out["versions"] = [{"id": v["id"], "number": v["number"], "made_at": v["made_at"], "change_plan": v["change_plan"]} for v in d["versions"] if v["kind"] == "script"]
    if sid in ("checks", "designed", "ready"):
        v = next((v for v in reversed(d["versions"]) if v["kind"] == "final" and v["film_id"] == f["id"]), None)
        got = json.loads(v["checks"]) if v else []
        if "checks" in done and (not v or sid == "checks"):   # a newer round may be further than the last finished version
            got = done["checks"].get("checks", got)
        if sid != "ready" or d["news"]:
            out["checks"] = got
        if isinstance(done.get("score"), dict):
            out["score"] = done["score"]
    out["files"] = _files([o for name, o in done.items() if name in STEPS])
    lines = {}
    if sid == "sound" and any("line" in x for x in out["files"]):
        lines = _script_lines(d)
        for x in out["files"]:
            if x.get("line") in lines:
                x["text"] = lines[x["line"]]
    other = [{"name": n, "files": _files(o), "text": [f"{k.replace('_', ' ')}: {v}" for k, v in o.items() if isinstance(v, (str, int, float)) and not _files(v, k)][:8] if isinstance(o, dict) else []}
             for n, o in done.items() if n not in STEPS]
    out["other"] = other
    return {k: v for k, v in out.items() if v}


def _script_lines(d: dict) -> dict:
    v = next((v for v in reversed(d["versions"]) if v["kind"] == "script"), None)
    if not v:
        return {}
    p = DATA / "films" / str(v["film_id"]) / f"script_v{v['number']}.json"
    return {x["id"]: {"te": x["te"], "te_script": x.get("te_script", ""), "en": x["en"], "speaker": x.get("speaker", "")} for x in json.loads(p.read_text())["lines"]} if p.exists() else {}


def _outlets() -> dict:
    try:
        from news.db import feeds
        return {x["id"]: x for x in feeds()}
    except ImportError:
        return {}


def _reports(db: DB, f: dict) -> list[dict]:
    try:
        rows = db.all("SELECT i.*, s.title story FROM news_items i JOIN news_stories s ON s.id=i.story_id WHERE s.film_id=? OR s.id IN(SELECT story_id FROM news_lineups WHERE film_id=?) "
                      "ORDER BY s.id, i.at", f["id"], f["id"])
    except sqlite3.OperationalError:                          # the News Desk has never run
        return []
    by = _outlets()
    return [{"outlet": by.get(r["feed"], {}).get("outlet", r["feed"]), "official": bool(by.get(r["feed"], {}).get("official")), "title": r["title"], "link": r["link"], "at": r["at"], "story": r["story"]} for r in rows]


def _claims(db: DB, f: dict) -> list[dict]:
    try:
        rows = db.all("SELECT c.number,c.claim,c.link,i.feed FROM news_claims c JOIN news_items i ON i.id=c.item_id WHERE c.film_id=? AND c.round=(SELECT MAX(round) FROM news_claims WHERE film_id=?) ORDER BY c.number,c.id", f["id"], f["id"])
    except sqlite3.OperationalError:
        return []
    by, out = _outlets(), {}
    for r in rows:
        out.setdefault(r["number"], {"number": r["number"], "claim": r["claim"], "links": []})["links"].append({"outlet": by.get(r["feed"], {}).get("outlet", r["feed"]), "link": r["link"]})
    return list(out.values())


def _loops(db: DB, f: dict, d: dict) -> list[dict]:
    """Each time he sent it back: from which stage, to which stage, and his comments."""
    own, out = [s for s in d["steps"] if s["film_id"] == f["id"]], []
    for a in d["approvals"]:
        if a["decision"] != "rework" or a["film_id"] != f["id"]:
            continue
        nxt = next((s for s in own if s["started"] and s["started"] > a["at"]), None) or next((s for s in own if s["round"] == f["round"] and not s["started"]), None)
        num = next((v["number"] for v in d["versions"] if v["id"] == a["version_id"]), None)
        out.append({"from": {"script": "written", "final": "ready"}[a["kind"]] if d["news"] else "yes_" + a["kind"], "to": nxt["stage"] if nxt else None, "at": a["at"], "version": num, "words": a["words"],
                    "comments": db.all("SELECT t,text,status,change_made FROM comments WHERE version_id=? ORDER BY id", a["version_id"])})
    return out


def journey(db: DB, f: dict, paused: bool = False) -> dict:
    table = NEWS_STAGES if f["kind"] in NEWS else FILM
    d = _load(db, f)
    here, state, step, states = _states(f, d, table)
    loops, stages = _loops(db, f, d), []
    for sid, name, who, what in table:
        own = [s for s in d["steps"] if s["stage"] == sid]
        last = [s for s in own if s["round"] == max(x["round"] for x in own)] if own else []
        kind = {"script": "written", "final": "ready"} if d["news"] else {"script": "yes_script", "final": "yes_final"}
        said = [{"decision": a["decision"], "at": a["at"], "words": a["words"], "by": a.get("decided_by") or "owner",       # owner, checks (news) or time rule (a bulletin)
                 
                 "version": next((v["number"] for v in d["versions"] if v["id"] == a["version_id"]), None)} for a in d["approvals"] if kind.get(a["kind"]) == sid]
        stages.append({"id": sid, "name": name, "state": states[sid], "who": list(dict.fromkeys(s["agent"] for s in own if s["agent"])) or [who], "what": what,
                       "started": min((s["started"] for s in last if s["started"]), default=None),
                       "ended": max(s["ended"] or 0 for s in last) if last and all(s["status"] == "done" for s in last) else None,
                       "steps": [{k: s[k] for k in ("name", "agent", "status", "round", "error", "started", "ended", "known")} for s in own],
                       "from_other": bool(own) and own[0]["film_id"] != f["id"], "made": _made(db, f, d, sid, own), "decisions": said, "back": [x for x in loops if x["to"] == sid]})
    r = {"kind": f["kind"], "here": here, "sentence": _sentence(db, f, state, step, paused), "needs": needs(f), "then": then(f), "stages": stages, "loops": loops}
    posted = db.one("SELECT at FROM events WHERE film_id=? AND what='released' ORDER BY id DESC LIMIT 1", f["id"])
    if posted:
        r["posted_at"] = posted["at"]
    return r
