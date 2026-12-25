"""Everything that waits for the owner, in one list, with four clear answers: approve, reject with a comment, edit, stop for good."""
from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Body

from luxe import core, journey, wings
from luxe.config import DATA
from luxe.db import DB
from luxe.wings import requests

log = logging.getLogger("luxe")
SCHEMA = ""
ACTIONS = {"approve": "Approve", "reject": "Reject with a comment. Only that part is changed and sent back.", "edit": "Edit it yourself. Your version is used as it is.",
           "stop": "Stop this film for good. Nothing more is made. The files are kept."}


def _script(c, f: dict) -> tuple[dict | None, dict]:
    v = core.latest(c, f["parent_id"] or f["id"], "script")
    return v, json.loads((DATA / v["path"]).read_text()) if v and (DATA / v["path"]).is_file() else {"lines": []}


def entry(db: DB, f: dict) -> dict:
    """What it is, why it waits, what a yes starts, and when it is due."""
    with db.tx() as c:
        f = core.film(c, f["id"])
        kind = f["status"].removesuffix("_wait")
        v, (_, script) = core.latest(c, f["id"], kind), _script(c, f)
    news, script_ = f["kind"] in ("post", "bulletin"), kind == "script"
    try:
        why = core.blocked_by(db, f, kind)
    except Exception:  # noqa: BLE001 - one wing with a fault must not hide the whole list
        log.exception("permission check")
        why = "The permission check could not be done."
    notes = requests.problems(requests.details(db, f["id"]), script["lines"]) if script_ else []
    starts = "The film is made: voices, pictures, movement, edit. You see it again before it goes out." if script_ else "It goes to the release folder with its post pack. You post it by hand."
    reason = "It did not pass the news checks by itself, so it needs you." if news else "Nothing is filmed before you approve the script." if script_ else "Nothing goes out before you approve the film."
    more = {}
    if f["format"] == "movie_reviews":                        # the public talk may have changed since the script was written, and a review has an hour, not only a day
        from luxe.wings import movies
        more = {"second_look": movies.second_look(db, f["id"]), "release_at": movies.release_at(db, f["id"])}
        if more["second_look"] and not more["second_look"]["same"]:
            notes = [*notes, more["second_look"]["sentence"]]
    show = db.one("SELECT name FROM shows WHERE id=?", f["show"])
    final = json.loads(v["meta"]) if v and not script_ else {}
    return {"film_id": f["id"], "version_id": v["id"] if v else None, "version": v["number"] if v else 0, "kind": kind, "title": f["title"], "show": f["show"], "show_name": show["name"] if show else f["show"],
            "language": f["language"], "sample": bool(f["sample"]), "what": {"script": "Script", "final": "Finished film", "idea": "Idea"}[kind], "why_it_waits": reason, "yes_starts": starts,
            "due": f["due"], "since": f["since"], "changed": v["change_plan"] if v else "", "look_first": [x for x in [f["careful"], *notes] if x], "blocked_by": why,
            "can_edit": not f["parent_id"], "actions": [k for k in ACTIONS if not (k == "approve" and why) and not (k == "edit" and f["parent_id"])], "video": v["path"] if v and v["path"].endswith(".mp4") else None,
            "editions": final.get("editions") or ({"9:16": v["path"]} if v and not script_ else {}), "cover": final.get("cover"), "journey": journey.short(db, f), "link": f"#/film/{f['id']}", "second_look": None, "release_at": None, **more}


def other(db: DB) -> list[dict]:
    """Things that are not films. A wing that cannot answer is named, so nothing is missed in silence."""
    out = []
    for m in wings.modules():
        if not hasattr(m, "waiting"):
            continue
        name = m.__name__.rsplit(".", 1)[1]
        try:
            out += [{"wing": name, **x} for x in m.waiting(db)]
        except Exception:  # noqa: BLE001
            log.exception("waiting list of %s", name)
            out.append({"wing": name, "title": "A list could not be read", "what": f"What waits in {name} could not be read. Open that page to look.", "link": "", "since": None})
    return out


def decide(db: DB, film_id: int, b: dict) -> dict:
    action, vid = b.get("action"), b.get("version_id")
    if action not in ACTIONS:
        raise core.Refused("Choose approve, reject with a comment, edit, or stop for good.")
    if not isinstance(vid, int):
        raise core.Refused("Open the newest version first.")
    if action == "approve":
        core.decide(db, film_id, vid, "approve", words=str(b.get("words") or ""))
        said = "Approved. The work goes on."
    elif action == "reject":
        notes = [{"t": x.get("t"), "text": (f"Line {x['line']}: " if x.get("line") else "") + str(x.get("text") or ""), "changes_words": x.get("part") == "words"}
                 for x in b.get("comments") or [] if str(x.get("text") or "").strip()]
        if not notes:
            raise core.Refused("Write what should change. To end this film for good, use Stop.")
        core.decide(db, film_id, vid, "rework", notes, words=str(b.get("words") or ""))
        said = "Sent back. Only what you wrote about is changed, and it comes back to you."
    elif action == "edit":
        for x in b.get("lines") or []:
            if x.get("te") and not x.get("te_script"):
                raise core.Refused(f"Change the Telugu letters of line {x.get('id')} too. The voice reads them.")
        done = core.edit_lines(db, film_id, vid, b.get("lines") or [])
        said = "Your version is saved. Approve it when you are ready." if done else "Your version is saved. Your changed lines are compared with their sources, then it comes back for your yes."
    else:
        if b.get("confirm") is not True:
            raise core.Refused("This stops the film for good. Confirm it first.")
        core.decide(db, film_id, vid, "reject", words=str(b.get("words") or ""))
        said = "Stopped for good. Every version is kept."
    f = db.one("SELECT * FROM films WHERE id=?", film_id)
    return {"said": said, "status": f["status"], "journey": journey.short(db, f)}


def router(db) -> APIRouter:
    r = APIRouter()

    @r.get("/approvals")
    def all_():
        films, rest = [entry(db, f) for f in core.waiting(db)], other(db)
        return {"what": "Everything that waits for you.", "count": len(films) + len(rest), "sentence": "Nothing waits for you." if not films and not rest else f"{len(films)} to decide, {len(rest)} other things.",
                "actions": ACTIONS, "films": films, "other": rest}

    @r.get("/approvals/{film_id}")
    def one(film_id: int):
        with db.tx() as c:
            f = core.film(c, film_id)
            v, script = _script(c, f)
        if f["status"] not in ("idea_wait", "script_wait", "final_wait"):
            raise core.Refused("This item is not waiting for you any more.")
        final = db.one("SELECT * FROM versions WHERE film_id=? AND kind='final' ORDER BY number DESC LIMIT 1", film_id)
        return {**entry(db, f), "action_help": ACTIONS, "script": script, "script_version_id": v["id"] if v else None, "details": requests.details(db, film_id), "checks": json.loads(final["checks"]) if final and f["status"] == "final_wait" else [],
                "timeline": json.loads(final["meta"]).get("timeline", []) if final and f["status"] == "final_wait" else [],
                "versions": [{**{k: x[k] for k in ("id", "kind", "number", "path", "change_plan", "made_at")}, "decisions": db.all("SELECT decision,words,at,decided_by FROM approvals WHERE version_id=? ORDER BY id", x["id"]),
                              "comments": db.all("SELECT t,text,status FROM comments WHERE version_id=? ORDER BY id", x["id"])} for x in db.all("SELECT * FROM versions WHERE film_id=? ORDER BY id DESC", film_id)]}

    @r.post("/approvals/{film_id}")
    def answer(film_id: int, b: dict = Body()):
        return decide(db, film_id, b)

    return r


def tick(db) -> None:
    return None
