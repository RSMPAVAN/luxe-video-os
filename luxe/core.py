"""The life of a film, a news post or a bulletin. Only decide() can move an item out of a waiting status."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from luxe import trouble
from luxe.config import DATA, load
from luxe.db import DB, event, js


class Refused(Exception):
    """A rule said no. The text is shown to the owner."""


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def folder(film_id: int) -> Path:
    p = DATA / "films" / str(film_id)
    p.mkdir(parents=True, exist_ok=True)
    return p


def film(c: sqlite3.Connection, film_id: int) -> dict:
    r = c.execute("SELECT f.*, s.format FROM films f LEFT JOIN shows s ON s.id=f.show WHERE f.id=?", (film_id,)).fetchone()
    if not r:
        raise Refused("There is no such item.")
    return dict(r)


def latest(c: sqlite3.Connection, film_id: int, kind: str) -> dict | None:
    r = c.execute("SELECT * FROM versions WHERE film_id=? AND kind=? ORDER BY number DESC LIMIT 1", (film_id, kind)).fetchone()
    return dict(r) if r else None


def set_status(c: sqlite3.Connection, film_id: int, status: str, why: str = "", trouble: dict | None = None) -> None:
    """trouble: why it stopped, as data, see luxe/trouble.py. Without it a blocked film cannot be tried again by a click."""
    c.execute("UPDATE films SET status=?, since=?, blocked_why=?, trouble=? WHERE id=?",
              (status, time.time(), why if status == "blocked" else "", js(trouble) if trouble and status == "blocked" else "", film_id))
    event(c, film_id, f"{status.replace('_', ' ')}{': ' + why if why else ''}")


def new_film(c: sqlite3.Connection, *, kind: str, show: str, title: str, language: str = "te", due: str | None = None, row_id: int | None = None,
             parent_id: int | None = None, sample: bool = False, careful: str = "") -> int:
    i = c.execute("INSERT INTO films(kind,show,title,language,due,row_id,parent_id,status,since,sample,careful) VALUES(?,?,?,?,?,?,?,'planned',?,?,?)",
                  (kind, show, title, language, due, row_id, parent_id, time.time(), int(sample), careful)).lastrowid
    event(c, i, "planned")
    return i


def start_round(c: sqlite3.Connection, film_id: int, status: str, plan: list[list[str]], *, new_round: bool = True) -> None:
    """plan: [[step name, "agent" or "work", agent name]]. Steps are saved now, so a stop at any moment loses nothing."""
    if new_round:
        c.execute("UPDATE films SET round=round+1 WHERE id=?", (film_id,))
    c.execute("UPDATE films SET plan=? WHERE id=?", (js(plan), film_id))
    set_status(c, film_id, status)
    r = film(c, film_id)["round"]
    for name, kind, agent in plan:
        c.execute("INSERT INTO steps(film_id,round,name,kind,agent) VALUES(?,?,?,?,?)", (film_id, r, name, kind, agent))


def add_version(c: sqlite3.Connection, film_id: int, kind: str, path: Path, *, checks: list[dict] | None = None, change_plan: str = "", meta: dict | None = None) -> int:
    n = c.execute("SELECT COALESCE(MAX(number),0)+1 FROM versions WHERE film_id=? AND kind=?", (film_id, kind)).fetchone()[0]
    ok = bool(checks) and all(x["ok"] for x in checks)
    return c.execute("INSERT INTO versions(film_id,kind,number,path,sha256,change_plan,checks,checks_ok,meta,made_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                     (film_id, kind, n, str(Path(path).relative_to(DATA)), sha(path), change_plan, js(checks or []), int(ok), js(meta or {}), time.time())).lastrowid


def try_again(db: DB, film_id: int) -> None:
    """A stopped film goes on from the step that failed. What is done stays done, no approval is skipped, and no try repeats an old one:
    the count of used tries stays, so the next pictures are new. Money and Colab units are counted for the whole film, not for a try."""
    with db.tx() as c:
        f = film(c, film_id)
        t = trouble.read(f["trouble"])
        if f["status"] != "blocked" or not t.get("can_try_again"):
            raise Refused("This film cannot be tried again like this. " + (t.get("question") or f["blocked_why"]) if f["status"] == "blocked" else "This film has not stopped.")
        rows = [dict(r) for r in c.execute("SELECT * FROM steps WHERE film_id=? AND round=? ORDER BY id", (film_id, f["round"]))]
        start = next((s["id"] for s in rows if s["name"] == t.get("redo")), None)
        todo = [s for s in rows if s["status"] == "failed" or (s["status"] == "queued" and s["wait_until"]) or (start and s["id"] >= start)]
        if not todo:
            raise Refused("No step of this film has failed, so there is nothing to try again.")
        for s in todo:
            old = trouble.read(s["trouble"])
            used = max(old.get("used", 0), s["tries"] if s["status"] == "failed" else 0) + (s["id"] == start)
            c.execute("UPDATE steps SET status='queued', tries=0, wait_until=0, trouble=? WHERE id=?", (js({"used": used, **({"hint": old["hint"]} if old.get("hint") else {})}) if used else "", s["id"]))
        script = latest(c, f["parent_id"] or film_id, "script")
        yes = script and c.execute("SELECT 1 FROM approvals WHERE version_id=? AND kind='script' AND decision='approve'", (script["id"],)).fetchone()
        event(c, film_id, "tried again")
        set_status(c, film_id, "producing" if yes else "writing")


def stop_steps(c: sqlite3.Connection, film_id: int, why: str) -> None:
    """The unfinished steps of a round that is replaced. Without this an old step would still be picked up later."""
    c.execute("UPDATE steps SET status='failed', error=? WHERE film_id=? AND status IN('queued','running')", (why, film_id))


def blocked_by(db: DB, f: dict, what: str) -> str:
    """Why a guest's or a brand's own rules forbid this step, or "". what: script, final or rerelease.
    A rule that cannot be asked counts as a no: a real person's face or a brand's film must not go on by accident."""
    fmt = f.get("format")
    if fmt not in ("podcasts", "brand") or (fmt == "podcasts" and what == "script"):
        return ""                                             # a guest is asked with the approved script; triggers stop face, voice and film before the yes
    from luxe.wings import brand, encounter
    m, args = (encounter, ()) if fmt == "podcasts" else (brand, (what,))
    if not hasattr(m, "allowed"):
        return "The permission check for this show is not ready yet, so this film cannot go on."
    return m.allowed(db, f["id"], *args) or ""


def script_problems(script: dict) -> list[str]:
    """A factual line without a source number that exists cannot pass."""
    known = {s["number"] for s in script.get("sources", [])}
    return [f"Line {x['id']} states a fact without a source." for x in script["lines"]
            if x.get("factual") and (not x.get("sources") or not set(x["sources"]) <= known)]


def script_ready(c: sqlite3.Connection, film_id: int, script: dict, change_plan: str = "") -> int:
    if bad := script_problems(script):
        raise Refused(" ".join(bad))
    n = c.execute("SELECT COUNT(*) FROM versions WHERE film_id=? AND kind='script'", (film_id,)).fetchone()[0] + 1
    p = folder(film_id) / f"script_v{n}.json"
    p.write_text(json.dumps(script, ensure_ascii=False, indent=1))
    c.execute("DELETE FROM sources WHERE film_id=?", (film_id,))
    for s in script.get("sources", []):
        c.execute("INSERT INTO sources VALUES(?,?,?,?,?,?)", (film_id, s["number"], s.get("title"), s.get("link"), s.get("claim"), s.get("confidence")))
    v = add_version(c, film_id, "script", p, change_plan=change_plan)
    set_status(c, film_id, "script_wait")
    _news_goes_on(c, film_id, v, "script", script.get("checks", []))
    return v


def final_ready(c: sqlite3.Connection, film_id: int, path: Path, checks: list[dict], meta: dict, change_plan: str = "") -> int:
    if meta.get("editions"):                                  # both shapes are fixed now, so the file he approves is the file that goes out
        meta = {**meta, "editions_sha": {k: sha(DATA / p) for k, p in meta["editions"].items() if p and (DATA / p).is_file()}}
    v = add_version(c, film_id, "final", path, checks=checks, change_plan=change_plan, meta=meta)
    f = film(c, film_id)
    if not all(x["ok"] for x in checks):
        t = trouble.checks([x["check"] for x in checks if not x["ok"]])
        set_status(c, film_id, "blocked", t["reason"], t)
        return v
    set_status(c, film_id, "final_wait")
    if f["kind"] == "bulletin":                              # news gets old: the newer bulletin replaces older ones never approved
        for o in c.execute("SELECT id FROM films WHERE kind='bulletin' AND due<? AND status IN('planned','writing','script_wait','producing','final_wait','blocked')",
                           (f["due"],)).fetchall():
            set_status(c, o["id"], "expired", "A newer bulletin is ready")
            c.execute("UPDATE steps SET status='failed', error='expired' WHERE film_id=? AND status IN('queued','running')", (o["id"],))
    _news_goes_on(c, film_id, v, "final", checks)
    return v


NEWS_CHECKS = {"Safe subject", "Second reader"}


def _news_goes_on(c: sqlite3.Connection, film_id: int, version_id: int, kind: str, checks: list[dict]) -> None:
    """The owner's rule for news: no approval from him. Both news checks must be there and passed. Without them the item waits for him, and a careful subject is dropped."""
    f = film(c, film_id)
    if f["kind"] not in ("post", "bulletin") or not NEWS_CHECKS <= {x["check"] for x in checks if x["ok"]}:
        return
    if f["careful"]:
        return set_status(c, film_id, "rejected", f"Left out, not a safe subject: {f['careful']}")
    c.execute("INSERT INTO approvals(film_id,kind,version_id,decision,words,at,decided_by) VALUES(?,?,?,'approve','',?,'checks')", (film_id, kind, version_id, time.time()))
    event(c, film_id, f"{kind} passed the checks, no approval needed for news")
    if kind == "script":
        from luxe import packs
        start_round(c, film_id, "producing", packs.production(f))
    else:
        set_status(c, film_id, "approved")
        release(c, film_id)


# what a bulletin must have passed before it may go out at its time without a reply: any check whose name starts with these words
TIME_CHECKS = ("anchor", "copyright")


def by_time(db: DB, film_id: int, now: datetime | None = None) -> dict:
    """The owner's one exception for films with a voice: a bulletin goes out at its time if he did not answer.
    Only a bulletin, only at or after its time, only with every check passed and the anchor and copyright checks among them.
    It is written down as 'time rule', never as his yes."""
    now = now or datetime.now()
    try:
        with db.tx() as c:
            f, v = film(c, film_id), latest(c, film_id, "final")
            if f["kind"] != "bulletin":
                raise Refused("Only a news bulletin may go out without your answer.")
            if f["status"] != "final_wait" or not v:
                raise Refused("This bulletin is not waiting for an answer.")
            if not f["due"] or now.strftime("%Y-%m-%d %H:%M") < f["due"]:
                raise Refused("It is not time for this bulletin yet.")
            if f["careful"]:
                raise Refused(f"This bulletin needs your answer: {f['careful']}")
            checks = json.loads(v["checks"])
            for need in TIME_CHECKS:
                if not any(x["ok"] and x["check"].lower().startswith(need) for x in checks):
                    raise Refused(f"The {need} check did not pass, so this bulletin waits for you.")
            if not v["checks_ok"]:
                raise Refused("A check did not pass, so this bulletin waits for you.")
            c.execute("INSERT INTO approvals(film_id,kind,version_id,decision,words,at,decided_by) VALUES(?,'final',?,'approve','',?,'time rule')", (film_id, v["id"], time.time()))
            event(c, film_id, "no answer until its time, sent on by the time rule")
            set_status(c, film_id, "approved")
            release(c, film_id)
            return film(c, film_id)
    except sqlite3.IntegrityError as e:
        raise Refused(str(e).capitalize() + ".") from e


def decide(db: DB, film_id: int, version_id: int, decision: str, comments: list[dict] | None = None, words: str = "") -> dict:
    """The owner's click. comments: [{"t": seconds or None, "text": str, "changes_words": bool}]"""
    from luxe import packs
    comments = [x for x in comments or [] if x.get("text", "").strip()]
    if decision == "approve":                                 # asked before the approval is saved, so a no changes nothing
        with db.tx() as c:
            f = film(c, film_id)
        if why := blocked_by(db, f, f["status"].removesuffix("_wait")):
            raise Refused(why)
    try:
        with db.tx() as c:
            f = film(c, film_id)
            if f["status"] not in ("script_wait", "final_wait"):
                raise Refused("This item is not waiting for you any more.")
            kind = f["status"].removesuffix("_wait")
            v = latest(c, film_id, kind)
            if not v or v["id"] != version_id:
                raise Refused("There is a newer version. Look at that one first.")
            if sha(DATA / v["path"]) != v["sha256"]:
                raise Refused("The file changed after it was made. It must be made again.")
            if decision == "rework" and not comments:
                raise Refused("Write at least one comment, so the crew knows what to change.")
            c.execute("INSERT INTO approvals(film_id,kind,version_id,decision,words,at) VALUES(?,?,?,?,?,?)",
                      (film_id, kind, version_id, decision, words, time.time()))
            for x in comments:
                c.execute("INSERT INTO comments(version_id,t,text,changes_words,at) VALUES(?,?,?,?,?)",
                          (version_id, x.get("t"), x["text"].strip(), int(bool(x.get("changes_words"))), time.time()))
            if decision == "reject":
                set_status(c, film_id, "rejected")
            elif decision == "approve" and kind == "script":
                start_round(c, film_id, "producing", packs.production(f))
            elif decision == "approve":
                set_status(c, film_id, "approved")
                from luxe.wings import encounter
                if not encounter.hold(c, film_id):            # a living guest looks at the finished film before it is released
                    release(c, film_id)
                _english(c, f)
            elif decision == "rework":
                if kind == "script" or any(x.get("changes_words") for x in comments):
                    start_round(c, film_id, "writing", packs.rewriting(f))
                else:
                    start_round(c, film_id, "producing", packs.production(f, rework=True))
            else:
                raise Refused("Unknown decision.")
            return film(c, film_id)
    except sqlite3.IntegrityError as e:
        raise Refused(str(e).capitalize() + ".") from e


WORDS, SHOWN = ("te", "te_script", "en"), ("speaker", "picture", "feeling", "action", "sound", "camera", "scene")


def edit_lines(db: DB, film_id: int, version_id: int, edits: list[dict]) -> int:
    """The owner changed the script by hand. It becomes a new script version, which still needs his approval.
    A finished film can be edited too: its words change, so its script needs a new yes."""
    with db.tx() as c:
        f, v = film(c, film_id), latest(c, film_id, "script")
        if f["status"] not in ("script_wait", "final_wait") or not v or v["id"] != version_id:
            raise Refused("This script is not waiting for you any more, or there is a newer version.")
        script, by_id, changed, spoken = json.loads((DATA / v["path"]).read_text()), {e.get("id"): e for e in edits}, [], []
        for x in script["lines"]:
            e = by_id.get(x["id"]) or {}
            new = {k: str(e[k]).strip() for k in (*WORDS, *SHOWN) if str(e.get(k) or "").strip() and str(e[k]).strip() != x.get(k)}
            if new:
                x.update(new, edited=True)
                changed.append(x["id"])
                if set(new) & {*WORDS, "speaker"}:          # another speaker makes it another person's words
                    spoken.append(x["id"])
        if not changed:
            raise Refused("Nothing was changed.")
        script.pop("shorter", None)
        from luxe import packs
        was = packs.too_long(f, json.loads((DATA / v["path"]).read_text()))
        if (why := packs.too_long(f, script)) and not was:
            raise Refused(why)
        # an edited factual line must be compared with its source again: the pack does that when it has a fact check
        plan = packs.fact_check(f) if spoken else []          # a new camera or action states no fact
        note = f"You changed line {', '.join(map(str, changed))}."
        if not plan:
            return script_ready(c, film_id, script, note)
        p = folder(film_id) / "edited.json"
        p.write_text(json.dumps({"script": script, "changed": spoken, "note": note}, ensure_ascii=False))
        start_round(c, film_id, "writing", plan)
        return 0


def _english(c: sqlite3.Connection, f: dict) -> None:
    """Telugu is approved: its English version starts, from the same approved script."""
    row = c.execute("SELECT languages FROM calendar_rows WHERE id=?", (f["row_id"],)).fetchone() if f["row_id"] else None
    if f["kind"] != "film" or f["language"] != "te" or not row or "English" not in row["languages"]:
        return
    if c.execute("SELECT 1 FROM films WHERE parent_id=?", (f["id"],)).fetchone():
        return
    from luxe import packs
    kid = new_film(c, kind="film", show=f["show"], title=f["title"], language="en", due=f["due"], row_id=f["row_id"], parent_id=f["id"], sample=bool(f["sample"]))
    start_round(c, kid, "producing", packs.production({**f, "id": kid, "language": "en"}), new_round=False)


def release_folder(f: dict) -> Path:
    """One folder for each item. After a date change the old folder is still the one, so nothing is ever in two places."""
    base, tail = DATA / "release", f"_{f['id']}_{f['language']}"
    old = next((p for p in sorted(base.glob(f"*{tail}")) if p.is_dir()), None)
    return old or base / f"{f['due'] or 'undated'}{tail}".replace(":", "-").replace(" ", "_")


def release(c: sqlite3.Connection, film_id: int) -> Path:
    """Copies an approved item to its release folder. Refused without final approval, outro and studio mark."""
    f, v = film(c, film_id), latest(c, film_id, "final")
    if not v or f["status"] not in ("approved", "in_reserve"):
        raise Refused("Only an approved item can be released.")
    ok = {x["check"]: x["ok"] for x in json.loads(v["checks"])}
    for need in ("outro", "studio mark"):
        if not ok.get(need) and f["kind"] != "post":
            raise Refused(f"Release refused: the {need} is missing.")
    src = DATA / v["path"]
    if sha(src) != v["sha256"]:
        raise Refused("The file changed after approval.")
    dst = release_folder(f)
    dst.mkdir(parents=True, exist_ok=True)
    meta = json.loads(v["meta"])
    files = {src.name: src}
    for shape, p in (meta.get("editions") or {}).items():
        one = DATA / p
        if one.is_file() and one != src:
            if sha(one) != (meta.get("editions_sha") or {}).get(shape):
                raise Refused(f"The {shape} file changed after approval.")
            files[one.name] = one
    for old in dst.glob("*.mp4"):                             # an earlier version is kept, but can not be posted by mistake
        if old.name not in files:
            (dst / "older versions").mkdir(exist_ok=True)
            old.replace(dst / "older versions" / old.name)
    for name, one in files.items():
        shutil.copy2(one, dst / name)
    if meta.get("texts"):                                     # a news post: one folder for each language with both pictures and the text to paste
        (dst / src.name).unlink()
        for x in meta["files"]:
            one = DATA / x["file"]
            if sha(one) != x["sha256"]:
                raise Refused("A picture changed after approval.")
            (dst / one.parent.name).mkdir(exist_ok=True)
            shutil.copy2(one, dst / one.parent.name / one.name)
            (dst / one.parent.name / "text to paste.txt").write_text(meta["texts"][x["lang"]])
        (dst / "where it comes from.txt").write_text("\n".join(meta["links"] + ([f"Photo: {meta['photo']['page']}"] if meta.get("photo") else [])) + "\n")
        set_status(c, film_id, "in_reserve")
        return dst
    (dst / "post.txt").write_text(f"{meta.get('caption') or f['title']}\n\n---\nPosting is not set up yet. Post this file by hand.\n"
                                  "Switch on the platform's AI-content label if the film shows realistic people or places.\n")
    set_status(c, film_id, "in_reserve")
    return dst


def mark_released(db: DB, film_id: int) -> None:
    """His click after he posted it by hand. Permission is asked again: it may have ended since he approved the film."""
    from luxe.wings import rerelease
    with db.tx() as c:
        f = film(c, film_id)
    if f["status"] == "in_reserve" and (why := blocked_by(db, f, "final")):
        raise Refused(why)
    try:
        with db.tx() as c:
            if film(c, film_id)["status"] != "in_reserve":
                raise Refused("Only an item in the release folder can be marked as posted.")
            set_status(c, film_id, "released")
            rerelease.released(c, film_id, time.time())
    except sqlite3.IntegrityError as e:
        raise Refused(str(e)) from e


def spend(db: DB, film_id: int, agent: str, service: str, units: float, prices: dict | None = None) -> float:
    """Call this BEFORE a paid call. The amount is booked first; no booking, no call."""
    price = (prices if prices is not None else load("prices")["services"] or {}).get(service)
    if not isinstance(price, (int, float)) or isinstance(price, bool) or price <= 0 or units <= 0:
        raise Refused(f"The price of {service} is unknown, so the call is refused.")
    usd = price * units
    try:
        with db.tx() as c:
            c.execute("INSERT INTO ledger(film_id,agent,service,units,usd,at) VALUES(?,?,?,?,?,?)", (film_id, agent, service, units, usd, time.time()))
    except sqlite3.IntegrityError as e:
        raise Refused(f"Refused: {service} would cost ${usd:.2f}. {e}.") from e
    return usd


def waiting(db: DB) -> list[dict]:
    """The approval list: news first, then oldest first."""
    return db.all("SELECT * FROM films WHERE status IN('idea_wait','script_wait','final_wait') "
                  "ORDER BY kind='film', since, id")
