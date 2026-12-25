"""Permission of a living guest: what blocks an episode, the uploaded reply, and stopping and continuing the film. The program never sends an email
and never says yes for anybody: Approved is set only by approve(), which only the owner's button calls."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import time
from datetime import date
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
from pathlib import Path

from luxe import core
from luxe.db import DB, event, js
from luxe.wings import encounter_rules as rules
from luxe.wings.encounter_db import MAY_CHANGE, MAY_CHANGE_GUEST

MAX_FILE = 15_000_000
ENGINE_READY = False                                              # the part that makes two people talk on the screen
NO_ENGINE = ("Your script is approved. The part that makes Nithya and the guest talk on the screen is not built yet, so the film stops here instead of "
             "making something poor. Nothing was made and nothing was spent.")
ITEMS = {"face": "face", "voice": "voice", "script": "script"}
EMAIL = re.compile(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+")


def one(c: sqlite3.Connection, sql: str, *a) -> dict | None:
    r = c.execute(sql, a).fetchone()
    return dict(r) if r else None


def guest(c, guest_id: int) -> dict:
    g = one(c, "SELECT * FROM encounter_guests WHERE id=?", guest_id)
    if not g:
        raise core.Refused("There is no such guest.")
    return g


def permission(c, guest_id: int) -> dict:
    c.execute("INSERT OR IGNORE INTO encounter_permissions(guest_id) VALUES(?)", (guest_id,))
    return one(c, "SELECT * FROM encounter_permissions WHERE guest_id=?", guest_id)


def script(c, version_id: int) -> dict:
    p = c.execute("SELECT path FROM versions WHERE id=?", (version_id,)).fetchone()
    return json.loads((core.DATA / p["path"]).read_text())


# -- what blocks an episode ----------------------------------------------------------------------------------
def missing(c, g: dict, use: str = "film") -> str:
    """Why this guest's face and voice may not be used, or "". use: film, or rerelease."""
    if not g["living"]:
        return ""
    n, p = g["name"], one(c, "SELECT * FROM encounter_permissions WHERE guest_id=?", g["id"])
    if not p or p["status"] == "not_asked":
        return f"{n} is living and has not been asked for permission" + (" for the present script." if p and p["new_yes_after"] else ".")
    if p["status"] == "waiting":
        return f"{n} has not said yes yet. Upload the reply and mark it as approved."
    if p["status"] == "rejected":
        return f"{n} said no or took the permission back. Everything about this episode has stopped."
    e = one(c, "SELECT * FROM encounter_evidence WHERE id=? AND guest_id=?", p["evidence_id"], g["id"])
    f = core.DATA / e["path"] if e else None
    if not f or not f.is_file() or core.sha(f) != e["sha256"]:
        return f"The uploaded reply of {n} is missing or was changed. Upload it again."
    if not p["email"] or e["sender"].lower() != p["email"].lower():
        return f"The reply did not come from the official address of {n}."
    if e["at"] <= p["new_yes_after"]:
        return f"The reply of {n} is older than the last change. A new yes is needed."
    if lacks := [name for k, name in ITEMS.items() if not p[k]] + ([] if json.loads(p["platforms"]) else ["platforms"]):
        return f"{n} has not agreed to: {', '.join(lacks)}."
    today = date.today().isoformat()
    due = one(c, "SELECT due FROM films WHERE id=?", g["film_id"]) if g["film_id"] else None
    last = max(today, ((due or {}).get("due") or today)[:10])
    if p["valid_until"] != "none" and p["valid_until"] < last:
        return f"The permission of {n} " + ("has no end date yet." if not p["valid_until"] else f"ends on {p['valid_until']}, before this episode goes out." if p["valid_until"] >= today
                                               else f"ended on {p['valid_until']}.")
    if use == "rerelease" and not p["rereleases"]:
        return f"{n} has not agreed to re-releases."
    # the database has the last word: it also compares the script with the one the guest saw
    if not one(c, "SELECT 1 x FROM encounter_free WHERE guest_id=?", g["id"]):
        return f"The script changed a lot after {n} said yes. A new yes is needed."
    return ""


def allowed(db: DB, film_id: int, use: str = "") -> str:
    """Why face, voice or release of this guest is blocked, or "". For a film that is already out, the question is its re-release."""
    c = db.connect()
    try:
        f = one(c, "SELECT f.*, s.format FROM films f LEFT JOIN shows s ON s.id=f.show WHERE f.id=?", film_id)
        if not f or f["format"] != "podcasts":
            return ""
        g = one(c, "SELECT * FROM encounter_guests WHERE film_id=?", f["parent_id"] or film_id)
        if not g:
            return "No guest is on record for this episode, so nothing may be made."
        return missing(c, g, use or ("rerelease" if f["status"] == "released" else "film"))
    finally:
        c.close()


def platforms(db: DB, film_id: int) -> list[str] | None:
    """The platforms a living guest agreed to. None: no limit."""
    g = db.one("SELECT * FROM encounter_guests WHERE film_id=(SELECT COALESCE(parent_id,id) FROM films WHERE id=?)", film_id)
    if not g or not g["living"]:
        return None
    p = db.one("SELECT platforms FROM encounter_permissions WHERE guest_id=? AND status='approved'", g["id"])
    return json.loads(p["platforms"]) if p else []


def reason(c, g: dict, status: str) -> str:
    """Why this episode must stand still in this status, or ""."""
    if g["living"]:
        p = one(c, "SELECT status FROM encounter_permissions WHERE guest_id=?", g["id"])
        if p and p["status"] == "rejected":
            return missing(c, g)
    if status not in ("in_reserve",) and not one(c, "SELECT 1 x FROM encounter_weeks WHERE guest_id=?", g["id"]):
        return "Put aside: this week uses another guest. The script is kept and can be used in a later week."
    if status in ("producing", "final_wait", "approved", "in_reserve"):
        if why := missing(c, g):
            return why
    if status == "producing":
        look = one(c, "SELECT status FROM encounter_looks WHERE guest_id=? ORDER BY id DESC LIMIT 1", g["id"])
        if not look or look["status"] != "approved":
            return "Face, outfit and voice are not approved yet. Nothing is made before that."
        if not ENGINE_READY:
            return NO_ENGINE
    return ""


def sync(c, guest_id: int) -> str:
    """Stops or continues the episode of this guest, so that it always fits the permission. Returns the reason if it stands still.
    A stopped film keeps its place; a step that was running is not counted and its result is thrown away."""
    g = guest(c, guest_id)
    f = one(c, "SELECT * FROM films WHERE id=?", g["film_id"]) if g["film_id"] else None
    if not f or f["status"] in ("released", "rejected", "expired") or (f["status"] == "blocked" and not g["paused_from"]):
        return ""                                                  # blocked without paused_from: a step failed, that is another matter
    status = g["paused_from"] or f["status"]
    why = reason(c, g, status)
    if why and f["status"] != "blocked":
        c.execute("UPDATE encounter_guests SET paused_from=? WHERE id=?", (f["status"], guest_id))
        c.execute("UPDATE steps SET status='queued', tries=MAX(tries-1,0) WHERE film_id=? AND status='running'", (f["id"],))
        core.set_status(c, f["id"], "blocked", why)
    elif why and why != f["blocked_why"]:
        core.set_status(c, f["id"], "blocked", why)
    elif not why and f["status"] == "blocked":
        core.set_status(c, f["id"], status)
        c.execute("UPDATE encounter_guests SET paused_from='' WHERE id=?", (guest_id,))
    return why


# -- the script and the yes --------------------------------------------------------------------------------------
def compare(c, guest_id: int) -> None:
    """After every new script: is it still the one the guest agreed to? If it changed a lot, the permission goes back to Not asked."""
    g = guest(c, guest_id)
    p = one(c, "SELECT * FROM encounter_permissions WHERE guest_id=?", guest_id)
    if not g["living"] or not p or not p["script_version_id"] or not g["film_id"]:
        return
    v = core.latest(c, g["film_id"], "script")
    if not v or v["id"] == p["script_version_id"]:
        return
    m = one(c, "SELECT * FROM encounter_compared WHERE version_id=? AND yes_version_id=?", v["id"], p["script_version_id"])
    if not m:
        every, own = rules.change(script(c, p["script_version_id"]), script(c, v["id"]))
        m = {"changed": every, "changed_guest": own}
        c.execute("INSERT INTO encounter_compared VALUES(?,?,?,?)", (v["id"], p["script_version_id"], every, own))
    if (m["changed"] > MAY_CHANGE or m["changed_guest"] > MAY_CHANGE_GUEST) and p["status"] in ("waiting", "approved"):
        c.execute("UPDATE encounter_permissions SET status='not_asked', script_version_id=NULL, new_yes_after=?, changed_by='system', what=? WHERE guest_id=?",
                  (time.time(), f"the script changed a lot after it was sent ({m['changed']:.0%} of all words, {m['changed_guest']:.0%} of the guest's words): a new yes is needed", guest_id))


# -- the owner's buttons ---------------------------------------------------------------------------------------------
def _living(c, guest_id: int) -> tuple[dict, dict]:
    g = guest(c, guest_id)
    if not g["living"]:
        raise core.Refused(f"{g['name']} is a person of history. No permission page is needed.")
    return g, permission(c, guest_id)


def _tidy(b: dict) -> dict:
    out = {}
    if "contact" in b:
        out["contact"] = str(b["contact"] or "").strip()[:300]
    if "email" in b:
        out["email"] = str(b["email"] or "").strip().lower()
        if out["email"] and not EMAIL.fullmatch(out["email"]):
            raise core.Refused("Write one full email address, like office@example.com.")
    if "agreed" in b:
        a = b["agreed"] or {}
        for k in ("face", "voice", "script", "rereleases"):
            if k in a:
                out[k] = int(a[k] is True)
        if "platforms" in a:
            from luxe.calendar import PLATFORMS
            ps = sorted({str(x).strip().lower() for x in a["platforms"] or []})
            if set(ps) - set(PLATFORMS):
                raise core.Refused("Platforms can be Instagram, YouTube, WhatsApp, Facebook, X or LinkedIn.")
            out["platforms"] = js(ps)
    if "valid_until" in b:
        v = str(b["valid_until"] or "").strip()
        try:
            if v not in ("", "none") and date.fromisoformat(v).isoformat() != v:
                raise ValueError
        except ValueError as e:
            raise core.Refused("Write the date like 2027-01-15, or choose no end date.") from e
        out["valid_until"] = v
    return out


def _write(c, guest_id: int, what: str, **new) -> None:
    new.update(what=what, changed_by="owner")
    try:
        c.execute(f"UPDATE encounter_permissions SET {','.join(k + '=?' for k in new)} WHERE guest_id=?", (*new.values(), guest_id))
    except sqlite3.IntegrityError as e:
        raise core.Refused(str(e).capitalize() + ".") from e


def save(db: DB, guest_id: int, b: dict) -> None:
    with db.tx() as c:
        _, p = _living(c, guest_id)
        new = {k: v for k, v in _tidy(b).items() if v != p[k]}
        if not new:
            return
        if p["status"] == "approved" and set(new) - {"contact"}:     # what was approved is no longer what is written here
            new["status"] = "waiting"
            _write(c, guest_id, "details changed, so it must be approved again", **new)
        else:
            _write(c, guest_id, "details changed", **new)
        sync(c, guest_id)


def asked(db: DB, guest_id: int) -> None:
    """The owner says that he sent the email himself. The yes will belong to the script that was in it."""
    with db.tx() as c:
        g, p = _living(c, guest_id)
        v = _sendable(c, g)
        if not p["email"]:
            raise core.Refused("Fill in the guest's official email address first.")
        if p["status"] == "approved":
            raise core.Refused("This permission is already approved.")
        # after a no, only a reply that comes from now on counts
        again = {"new_yes_after": time.time()} if p["status"] == "rejected" else {}
        _write(c, guest_id, f"you sent the permission email with script version {v['number']}", status="waiting", script_version_id=v["id"], evidence_id=None, **again)
        sync(c, guest_id)


def _sendable(c, g: dict) -> dict:
    v = core.latest(c, g["film_id"], "script") if g["film_id"] else None
    if not v or not one(c, "SELECT 1 x FROM approvals WHERE version_id=? AND kind='script' AND decision='approve'", v["id"]):
        raise core.Refused("Approve the script first. The email goes to the guest with the script you approved.")
    return v


def upload(db: DB, guest_id: int, name: str, data: bytes, sender: str = "") -> int:
    """Keeps the guest's reply as proof. The file is only stored and read as data, never opened or run."""
    if len(data) > MAX_FILE:
        raise core.Refused("This file is larger than 15 MB. Upload the email itself or a smaller picture.")
    ext = Path(name or "").suffix.lower().lstrip(".").replace("jpeg", "jpg")
    good = {"pdf": data.startswith(b"%PDF-"), "png": data.startswith(b"\x89PNG\r\n\x1a\n"), "jpg": data.startswith(b"\xff\xd8\xff"), "eml": ext == "eml" and _is_mail(data)}
    if ext not in good:
        raise core.Refused("Upload the email as eml, or a pdf, png or jpg of it.")
    if not good[ext]:
        raise core.Refused(f"This file is not a real {ext} file.")
    if ext == "eml":                                                # the address is read from the email, not from what was typed
        sender = mail_sender(data)
    sender = sender.strip().lower()
    if not EMAIL.fullmatch(sender):
        raise core.Refused("Write the address the reply came from, as you see it in the email.")
    digest = hashlib.sha256(data).hexdigest()
    with db.tx() as c:
        _, p = _living(c, guest_id)
        if c.execute("SELECT 1 FROM encounter_evidence WHERE guest_id=? AND sha256=? AND at<=?", (guest_id, digest, p["new_yes_after"])).fetchone():
            raise core.Refused("This is the old reply, from before the last change. A new yes is needed.")
        d = core.DATA / "permissions" / str(guest_id)
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{digest}.{ext}"
        if not f.exists():
            t = f.with_suffix(".part")
            t.write_bytes(data)
            t.chmod(0o600)
            t.replace(f)
        shown = re.sub(r"[^\w .()\-]", "_", Path(name).name)[-120:]
        return c.execute("INSERT INTO encounter_evidence(guest_id,name,type,path,sha256,size,sender,at) VALUES(?,?,?,?,?,?,?,?)",
                         (guest_id, shown, ext, str(f.relative_to(core.DATA)), digest, len(data), sender, time.time())).lastrowid


def _is_mail(data: bytes) -> bool:
    m = BytesParser(policy=policy.default).parsebytes(data, headersonly=True)
    return bool(m.get("From") and m.get("Date"))


def mail_sender(data: bytes) -> str:
    m = BytesParser(policy=policy.default).parsebytes(data, headersonly=True)
    found = getaddresses([str(x) for x in m.get_all("From", [])])
    if len(found) != 1 or not EMAIL.fullmatch(found[0][1]):
        raise core.Refused("This email does not show one clear sender.")
    return found[0][1].lower()


def mail_text(data: bytes) -> dict:
    """An uploaded email as plain text, so the owner can read it in the page without opening the file."""
    m = BytesParser(policy=policy.default).parsebytes(data)
    body = m.get_body(preferencelist=("plain", "html"))
    try:
        text = body.get_content() if body else ""
    except (LookupError, ValueError):
        text = ""
    if body and body.get_content_type() == "text/html":
        text = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", text))
    return {"from": str(m.get("From", "")), "subject": str(m.get("Subject", "")), "date": str(m.get("Date", "")), "text": text[:20000]}


def approve(db: DB, guest_id: int, b: dict) -> None:
    """The owner's click, after he read the uploaded reply."""
    if b.get("clear_yes") is not True:
        raise core.Refused("Confirm that the reply is a clear yes. “Sounds interesting” does not count.")
    with db.tx() as c:
        g, p = _living(c, guest_id)
        if p["status"] != "waiting":
            raise core.Refused("This permission is already approved." if p["status"] == "approved" else "First send the email with the script and press “I sent it”.")
        new = {**p, **_tidy(b)}
        e = one(c, "SELECT * FROM encounter_evidence WHERE id=? AND guest_id=?", b.get("evidence_id"), guest_id)
        if not e:
            raise core.Refused("Upload the guest's reply first.")
        if e["sender"].lower() != new["email"].lower():
            raise core.Refused(f"The reply came from {e['sender']}, but the official address is {new['email'] or 'not filled in'}. It does not count.")
        if not new["valid_until"]:
            raise core.Refused("Choose until when the permission is valid, or no end date.")
        if new["valid_until"] != "none" and new["valid_until"] < date.today().isoformat():
            raise core.Refused("This permission has already ended.")
        f = core.DATA / e["path"]
        if not f.is_file() or core.sha(f) != e["sha256"]:
            raise core.Refused("The uploaded file is missing or was changed. Upload it again.")
        _write(c, guest_id, "you marked the permission as approved", status="approved", evidence_id=e["id"],
               **{k: new[k] for k in ("contact", "email", "face", "voice", "script", "platforms", "rereleases", "valid_until")})
        event(c, g["film_id"], f"permission of {g['name']} approved by you")
        compare(c, guest_id)
        sync(c, guest_id)


def stop(db: DB, guest_id: int, words: str = "", took_back: bool = False) -> None:
    """The guest said no, or changed their mind. Everything stops in this moment; the files are kept but leave the release folder."""
    with db.tx() as c:
        g, p = _living(c, guest_id)
        if p["status"] == "rejected":
            raise core.Refused("This is already stopped.")
        what = ("the guest took the permission back" if took_back else "the guest said no") + (f": {words.strip()[:500]}" if words.strip() else "")
        _write(c, guest_id, what, status="rejected", new_yes_after=time.time())
        event(c, g["film_id"], f"{g['name']}: {what}")
        sync(c, guest_id)
        ids = [r["id"] for r in c.execute("SELECT id FROM films WHERE id=? OR parent_id=?", (g["film_id"], g["film_id"]))]
        for i in ids:
            for d in (core.DATA / "release").glob(f"*_{i}_*"):
                if re.search(rf"_{i}_[a-z]+$", d.name):
                    to = core.DATA / "withdrawn" / f"{d.name}_{int(time.time())}"
                    to.parent.mkdir(exist_ok=True)
                    shutil.move(d, to)


def last_look(db: DB, guest_id: int, b: dict) -> None:
    """The guest saw the finished film. Yes: it may be released. Changes: the film waits for the owner again."""
    answer, said = b.get("answer"), str(b.get("words") or "").strip()
    if answer not in ("yes", "changes") or not said:
        raise core.Refused("Write what the guest answered, and choose yes or changes.")
    with db.tx() as c:
        g, _ = _living(c, guest_id)
        f = core.film(c, g["film_id"]) if g["film_id"] else None
        v = core.latest(c, f["id"], "final") if f else None
        if not v or f["status"] != "approved":
            raise core.Refused("First you approve the finished film. After that the guest has a last look.")
        if v["id"] != b.get("version_id"):
            raise core.Refused("There is a newer version. The guest must see that one.")
        c.execute("INSERT INTO encounter_last_looks(guest_id,version_id,answer,words,at) VALUES(?,?,?,?,?)", (guest_id, v["id"], answer, said[:2000], time.time()))
        event(c, f["id"], f"last look of {g['name']}: {answer}")
        try:
            if answer == "yes":
                core.release(c, f["id"])
            else:
                core.set_status(c, f["id"], "final_wait")
        except sqlite3.IntegrityError as e:
            raise core.Refused(str(e).capitalize() + ".") from e


def hold(c, film_id: int) -> str:
    """For core.decide: why an approved film must not go to the release folder yet, or ""."""
    g = one(c, "SELECT * FROM encounter_guests WHERE film_id=(SELECT COALESCE(parent_id,id) FROM films WHERE id=?)", film_id)
    v = core.latest(c, film_id, "final")
    if not g or not g["living"] or not v:
        return ""
    a = one(c, "SELECT answer FROM encounter_last_looks WHERE version_id=? ORDER BY id DESC LIMIT 1", v["id"])
    return "" if a and a["answer"] == "yes" else f"{g['name']} must have a last look before the film is released."


def email(db: DB, guest_id: int) -> dict:
    """A text to copy. The owner reads it and sends it himself."""
    with db.tx() as c:
        g, p = _living(c, guest_id)
        v = _sendable(c, g)
        s = script(c, v["id"])
        due = core.film(c, g["film_id"])["due"]
        last_yes = one(c, "SELECT 1 x FROM encounter_permission_history WHERE guest_id=? AND what LIKE 'you marked%'", guest_id)
    ps = [{"youtube": "YouTube", "whatsapp": "WhatsApp", "linkedin": "LinkedIn", "x": "X"}.get(x, x.capitalize()) for x in json.loads(p["platforms"])] or ["YouTube", "Instagram"]
    until = "with no end date" if p["valid_until"] == "none" else f"until {p['valid_until']}" if p["valid_until"] else "until the date you choose: __________"
    body = [f"Dear {g['name']}," if not p["contact"] else f"Dear {p['contact']},", "",
            "LUXE STUDIOS in Hyderabad makes The Encounter, a weekly interview show in Telugu. We would like to make an episode with "
            f"{g['name']}, planned for {due}.",
            *(["", "The script changed after your last answer, so we ask you again."] if last_yes else []), "",
            "Please note how it is made: the face and voice in the video would be created with AI. Nothing is made before you agree. The video carries a clear “AI recreation” label, "
            "and the last answer is shown as imagined.", "",
            "We ask for your permission for:", "1. using the face", "2. using the voice", "3. the script below", f"4. publishing on {', '.join(ps)}",
            "5. releasing the video again every 10 days with a new opening line (you can say no to this point only)", f"6. all of this {until}", "",
            "If you agree, please answer from your official address with a clear sentence, for example:",
            f"“Yes, I agree to points 1 to 6 for The Encounter episode with {g['name']}.”", "If you do not agree to a point, please name it.", "",
            "You will see the finished video before it is released. You can change your mind at any time, and then everything stops.", "", "Thank you,", "LUXE STUDIOS", "",
            f"SCRIPT, version {v['number']}: {s['title']}", ""]
    for x in s["lines"]:
        who = "Nithya" if x["speaker"] == "Nithya" else g["name"]
        body += [f"{who}: {x['te_script']}", f"   ({x['en']})" + ("  [imagined answer]" if x.get("imagined") else "")] if x["te_script"].strip() else [f"[{x['action']}]"]
    return {"to": p["email"], "subject": f"Permission for The Encounter with {g['name']}", "body": "\n".join(body), "script_version": v["number"],
            "note": "The program does not send this. Read it, copy it, send it from your own email, then press “I sent it”."}
