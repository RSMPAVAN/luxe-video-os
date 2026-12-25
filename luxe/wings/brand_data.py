"""What a brand asks for: its request, its files, its answers, and how far it is. The rules that must never break are triggers here."""
from __future__ import annotations

import json
import re
import sqlite3
import time
import zipfile
from datetime import date
from io import BytesIO

from luxe import core
from luxe.db import DB, event, js
from luxe.wings import characters

# the newest script of a film, and whether the brand said yes to exactly that one
_SCRIPT = "(SELECT id FROM versions WHERE film_id=COALESCE((SELECT parent_id FROM films WHERE id={f}),{f}) AND kind='script' ORDER BY number DESC LIMIT 1)"
_FINAL = "(SELECT id FROM versions WHERE film_id={f} AND kind='final' ORDER BY number DESC LIMIT 1)"
_YES = "EXISTS(SELECT 1 FROM brand_answers y WHERE y.what='{w}' AND y.answer='yes' AND y.version_id={v})"
_IS = "(EXISTS(SELECT 1 FROM films x JOIN shows s ON s.id=x.show WHERE x.id={f} AND s.format='brand') OR EXISTS(SELECT 1 FROM brand_films b WHERE b.film_id={f}))"
_WRITES = "('research','ideas','script','check','recheck')"

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS brands(id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS brand_requests(id INTEGER PRIMARY KEY, brand_id INT NOT NULL REFERENCES brands(id),
  state TEXT NOT NULL DEFAULT 'draft' CHECK(state IN('draft','submitted','declined','accepted','delivered','posted')), form TEXT NOT NULL DEFAULT '{{}}',
  rerelease INT NOT NULL DEFAULT 0, posted_by TEXT NOT NULL DEFAULT 'luxe' CHECK(posted_by IN('luxe','brand')),
  made_at REAL NOT NULL, changed_at REAL NOT NULL, submitted_at REAL, accepted_at REAL, closed_at REAL, why TEXT NOT NULL DEFAULT '',
  ideas_state TEXT NOT NULL DEFAULT 'none' CHECK(ideas_state IN('none','queued','working','ready','failed')), ideas TEXT NOT NULL DEFAULT '[]',
  ideas_note TEXT NOT NULL DEFAULT '', ideas_error TEXT NOT NULL DEFAULT '', pick INT, film_id INT REFERENCES films(id));
CREATE TABLE IF NOT EXISTS brand_files(id INTEGER PRIMARY KEY, brand_id INT NOT NULL REFERENCES brands(id), request_id INT NOT NULL REFERENCES brand_requests(id),
  kind TEXT NOT NULL CHECK(kind IN('photo','logo','frame','brochure','document','email')), name TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL,
  size INT NOT NULL, text TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', removed INT NOT NULL DEFAULT 0, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS brand_cast(request_id INT NOT NULL REFERENCES brand_requests(id), character_id TEXT NOT NULL, PRIMARY KEY(request_id,character_id));
CREATE TABLE IF NOT EXISTS brand_films(film_id INTEGER PRIMARY KEY REFERENCES films(id), request_id INT NOT NULL REFERENCES brand_requests(id), snapshot TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS brand_answers(id INTEGER PRIMARY KEY, request_id INT NOT NULL REFERENCES brand_requests(id), what TEXT NOT NULL CHECK(what IN('script','final','rerelease')),
  answer TEXT NOT NULL CHECK(answer IN('yes','changes','no')), version_id INT REFERENCES versions(id), file_id INT REFERENCES brand_files(id),
  who TEXT NOT NULL DEFAULT '', words TEXT NOT NULL DEFAULT '', at REAL NOT NULL);

CREATE TRIGGER IF NOT EXISTS brand_request_steps BEFORE UPDATE ON brand_requests WHEN NEW.brand_id<>OLD.brand_id
  OR (NEW.state<>OLD.state AND NOT ((OLD.state='draft' AND NEW.state='submitted') OR (OLD.state='submitted' AND NEW.state IN('draft','accepted','declined'))
      OR (OLD.state='declined' AND NEW.state='draft') OR (OLD.state='accepted' AND NEW.state IN('declined','delivered','posted'))))
  OR (NEW.film_id IS NOT NULL AND NEW.film_id IS NOT OLD.film_id AND NEW.state<>'accepted')
 BEGIN SELECT RAISE(ABORT,'no step of a brand request can be jumped'); END;
CREATE TRIGGER IF NOT EXISTS brand_request_starts BEFORE INSERT ON brand_requests WHEN NEW.state<>'draft' OR NEW.film_id IS NOT NULL
 BEGIN SELECT RAISE(ABORT,'a brand request starts as a draft'); END;
CREATE TRIGGER IF NOT EXISTS brand_request_done BEFORE UPDATE ON brand_requests WHEN NEW.state IN('delivered','posted') AND OLD.state='accepted'
  AND NOT (NEW.film_id IS NOT NULL AND EXISTS(SELECT 1 FROM films WHERE id=NEW.film_id AND status IN('in_reserve','released')) AND {_YES.format(w='final', v=_FINAL.format(f='NEW.film_id'))})
 BEGIN SELECT RAISE(ABORT,'the brand has not given its final yes to this film'); END;
CREATE TRIGGER IF NOT EXISTS brand_rerelease_yes BEFORE UPDATE ON brand_requests WHEN NEW.rerelease=1 AND OLD.rerelease=0 AND OLD.state NOT IN('draft','submitted')
  AND COALESCE((SELECT answer FROM brand_answers WHERE request_id=NEW.id AND what='rerelease' ORDER BY id DESC LIMIT 1),'')<>'yes'
 BEGIN SELECT RAISE(ABORT,'the brand has not agreed to releases every 10 days'); END;

CREATE TRIGGER IF NOT EXISTS brand_file_home BEFORE INSERT ON brand_files WHEN NEW.brand_id<>(SELECT brand_id FROM brand_requests WHERE id=NEW.request_id)
 BEGIN SELECT RAISE(ABORT,'the files of one brand are never used for another'); END;
CREATE TRIGGER IF NOT EXISTS brand_file_fixed BEFORE UPDATE ON brand_files WHEN NEW.brand_id<>OLD.brand_id OR NEW.request_id<>OLD.request_id OR NEW.path<>OLD.path
  OR NEW.sha256<>OLD.sha256 OR NEW.kind<>OLD.kind OR NEW.text<>OLD.text
 BEGIN SELECT RAISE(ABORT,'an uploaded file is kept exactly as it came'); END;
CREATE TRIGGER IF NOT EXISTS brand_file_kept BEFORE DELETE ON brand_files BEGIN SELECT RAISE(ABORT,'brand files are never deleted'); END;

CREATE TRIGGER IF NOT EXISTS brand_cast_own BEFORE INSERT ON brand_cast WHEN NOT EXISTS(SELECT 1 FROM characters WHERE id=NEW.character_id)
  OR EXISTS(SELECT 1 FROM characters x WHERE x.id=NEW.character_id AND x.brand_id IS NOT NULL AND x.brand_id<>(SELECT brand_id FROM brand_requests WHERE id=NEW.request_id))
 BEGIN SELECT RAISE(ABORT,'a character made for one brand is never used for another'); END;
CREATE TRIGGER IF NOT EXISTS brand_cast_fixed BEFORE UPDATE ON brand_cast BEGIN SELECT RAISE(ABORT,'choose the characters again'); END;

CREATE TRIGGER IF NOT EXISTS brand_film_start BEFORE INSERT ON brand_films WHEN NOT EXISTS(SELECT 1 FROM brand_requests r JOIN films f ON f.id=NEW.film_id
   WHERE r.id=NEW.request_id AND r.state='accepted' AND f.show='brand_'||r.brand_id)
 BEGIN SELECT RAISE(ABORT,'this request is not accepted, or the film belongs to another brand'); END;
CREATE TRIGGER IF NOT EXISTS brand_film_cast BEFORE INSERT ON brand_films WHEN EXISTS(SELECT 1 FROM brand_cast k WHERE k.request_id=NEW.request_id
   AND NOT EXISTS(SELECT 1 FROM character_sheets s WHERE s.character_id=k.character_id AND s.state='approved'))
 BEGIN SELECT RAISE(ABORT,'a character of this request has no approved sheet'); END;
CREATE TRIGGER IF NOT EXISTS brand_film_fixed BEFORE UPDATE ON brand_films BEGIN SELECT RAISE(ABORT,'this cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS brand_film_kept BEFORE DELETE ON brand_films BEGIN SELECT RAISE(ABORT,'this cannot be deleted'); END;

CREATE TRIGGER IF NOT EXISTS brand_answer_real BEFORE INSERT ON brand_answers WHEN NEW.answer='yes' AND NOT EXISTS(SELECT 1 FROM brand_files e
   WHERE e.id=NEW.file_id AND e.kind='email' AND e.removed=0 AND e.request_id=NEW.request_id AND e.at>=COALESCE((SELECT made_at FROM versions WHERE id=NEW.version_id),0))
 BEGIN SELECT RAISE(ABORT,'a yes needs the email of the brand, uploaded after this version was made'); END;
CREATE TRIGGER IF NOT EXISTS brand_answer_turn BEFORE INSERT ON brand_answers WHEN NEW.what IN('script','final') AND NOT EXISTS(
   SELECT 1 FROM brand_requests r JOIN films f ON f.id=r.film_id JOIN approvals a ON a.version_id=NEW.version_id AND a.kind=NEW.what AND a.decision='approve' AND a.decided_by='owner'
    WHERE r.id=NEW.request_id AND ((NEW.what='script' AND f.status='producing' AND NEW.version_id={_SCRIPT.format(f='f.id')})
     OR (NEW.what='final' AND f.status='in_reserve' AND NEW.version_id={_FINAL.format(f='f.id')} AND {_YES.format(w='script', v=_SCRIPT.format(f='f.id'))})))
 BEGIN SELECT RAISE(ABORT,'it is not the brand''s turn: you approve first, then the brand'); END;
CREATE TRIGGER IF NOT EXISTS brand_answer_fixed BEFORE UPDATE ON brand_answers BEGIN SELECT RAISE(ABORT,'an answer of the brand cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS brand_answer_kept BEFORE DELETE ON brand_answers BEGIN SELECT RAISE(ABORT,'an answer of the brand cannot be deleted'); END;

CREATE TRIGGER IF NOT EXISTS brand_makes_nothing_early BEFORE INSERT ON steps WHEN NEW.name NOT IN {_WRITES} AND {_IS.format(f='NEW.film_id')}
  AND NOT {_YES.format(w='script', v=_SCRIPT.format(f='NEW.film_id'))}
 BEGIN SELECT RAISE(ABORT,'the brand has not approved this script'); END;
CREATE TRIGGER IF NOT EXISTS brand_runs_nothing_early BEFORE UPDATE ON steps WHEN NEW.status IN('running','done') AND NEW.name NOT IN {_WRITES} AND {_IS.format(f='NEW.film_id')}
  AND NOT {_YES.format(w='script', v=_SCRIPT.format(f='NEW.film_id'))}
 BEGIN SELECT RAISE(ABORT,'the brand has not approved this script'); END;
CREATE TRIGGER IF NOT EXISTS brand_releases_nothing_early BEFORE UPDATE ON films WHEN NEW.status='released' AND {_IS.format(f='NEW.id')}
  AND NOT {_YES.format(w='final', v=_FINAL.format(f='NEW.id'))}
 BEGIN SELECT RAISE(ABORT,'the brand has not given its final yes to this film'); END;
"""

# on a table of the re-release wing, which is made after this one: brand.router() lays it on when the app starts
RERELEASE_RULE = f"""CREATE TRIGGER IF NOT EXISTS brand_agrees_again BEFORE UPDATE ON rereleases WHEN NEW.state IN('ready','posted') AND NEW.state<>OLD.state AND {_IS.format(f='NEW.film_id')}
  AND NOT EXISTS(SELECT 1 FROM brand_films b JOIN brand_requests r ON r.id=b.request_id WHERE b.film_id=COALESCE((SELECT parent_id FROM films WHERE id=NEW.film_id),NEW.film_id) AND r.rerelease=1)
 BEGIN SELECT RAISE(ABORT,'the brand has not agreed to releases every 10 days'); END;"""

BUSINESS = ["Food", "Clothing", "Hospital", "School", "Real estate", "App", "Local shop", "Other"]
STYLES = [
    {"id": "podcast", "name": "Podcast with Nithya", "example": "Nithya talks with a Sprite bottle, a Nokia mobile or an iPhone", "cast": ["nithya"]},
    {"id": "animals", "name": "Animal characters", "example": "The dog and cat fight over a pet food packet", "cast": []},
    {"id": "potta_man", "name": "Potta Man", "example": "Satire that brings in a food or clothing brand", "cast": ["potta_man"]},
    {"id": "explainer", "name": "Explainer", "example": "The story of how the product is made", "cast": []},
    {"id": "new", "name": "New character", "example": "A mascot or person made only for that brand", "cast": []},
    {"id": "mix", "name": "Mix", "example": "Characters from different shows in one story", "cast": []},
]
MOODS = ["Funny", "Emotional", "Informative", "Premium"]
LENGTHS = [30, 45, 60]
STORY = [{"id": "theirs", "name": "The brand's own story"}, {"id": "ours", "name": "Our story", "note": "You get 3 ideas to choose from."},
         {"id": "both", "name": "Both combined", "note": "3 ideas that build on the brand's story."}]
ROUNDS = "Not decided yet: how many free rounds of changes a brand gets. The rounds are counted, nothing is blocked."
ONLY_HERE = "This app answers only on your Mac, so a brand cannot open this form. Fill it in for them, or send them the blank form and copy their answers here."
NO_TALKING = "Films with {who} cannot be made yet: the engine for real-looking talking people is not built. The story and script can be prepared, then the film stops."

TEXT = {"contact": 120, "email": 200, "product": 300, "main_points": 6000, "context": 4000, "audience": 600, "story_text": 6000, "place": 600, "props": 600, "music": 300, "elements": 1000}
LISTS = {"must_say": 12, "never_say": 40}
CHOICES = {"business_type": BUSINESS, "style": [s["id"] for s in STYLES], "story_mode": [s["id"] for s in STORY], "language": ["te"], "length": LENGTHS, "posted_by": ["luxe", "brand"]}
NAMES = {"business_type": "the business type", "contact": "the contact person", "email": "the contact's email", "product": "the product", "main_points": "the product's main points",
         "context": "what the video should say", "audience": "who it is for", "style": "the style", "moods": "the mood", "length": "the length", "deadline": "the deadline",
         "story_mode": "who writes the story", "story_text": "the brand's story", "characters": "the characters"}
EMPTY = {**dict.fromkeys(TEXT, ""), **{k: [] for k in LISTS}, "moods": [], "business_type": "", "style": "", "story_mode": "ours", "language": "te", "length": 60, "deadline": ""}
SMALL = {"contact", "email", "deadline", "rerelease", "posted_by"}       # changing these does not touch the story
KINDS = {"photo": "Product photo", "logo": "Logo", "frame": "Exact frame", "brochure": "Brochure", "document": "Brand document", "email": "Email with their yes"}
DOC_MOST, FILES_MOST, TEXT_MOST = 20_000_000, 60, 15_000


# -- the form -------------------------------------------------------------------------------------------------
def clean(b: dict) -> dict:
    """Only known fields, in the right shape. A half-filled form is fine: it is a draft."""
    out = {}
    for k, v in b.items():
        if k in TEXT:
            out[k] = str(v or "").replace("\x00", "").strip()
            if len(out[k]) > TEXT[k]:
                raise core.Refused(f"This text is too long for {NAMES.get(k, k)}. Use at most {TEXT[k]} characters.")
        elif k in LISTS:
            v = v.split("\n") if isinstance(v, str) else v or []
            if not isinstance(v, list):
                raise core.Refused("Write one point on each line.")
            out[k] = list(dict.fromkeys(" ".join(str(x).split()) for x in v if str(x).strip()))
            if len(out[k]) > LISTS[k] or any(len(x) > 200 for x in out[k]):
                raise core.Refused(f"Use at most {LISTS[k]} points of 200 characters each.")
            if any(not words(x) for x in out[k]):
                raise core.Refused("A point needs at least one word.")
        elif k == "moods":
            out[k] = [m for m in MOODS if m in (v or [])]
        elif k in CHOICES:
            if v not in ("", None) and v not in CHOICES[k]:
                raise core.Refused("Films are only made in Telugu for now. English starts later." if k == "language" else "Choose one of the answers in the list.")
            out[k] = v or EMPTY.get(k) or ("luxe" if k == "posted_by" else "")
        elif k == "deadline":
            try:
                out[k] = str(date.fromisoformat(str(v))) if v else ""
            except ValueError as e:
                raise core.Refused("Write the deadline like 2027-01-15.") from e
        elif k == "rerelease":
            out[k] = bool(v)
    return out


def words(t: str) -> str:
    """For comparing: small letters, no punctuation, one space. Telugu vowel signs stay."""
    return " ".join(re.sub(r"[^\w\u0C00-\u0C7F%₹]+", " ", str(t).lower()).split())


def get(db: DB, i: int) -> dict:
    r = db.one("SELECT r.*, b.name brand FROM brand_requests r JOIN brands b ON b.id=r.brand_id WHERE r.id=?", i)
    if not r:
        raise core.Refused("There is no such request.")
    r["form"] = {**EMPTY, **json.loads(r["form"])}
    r["ideas"] = json.loads(r["ideas"])
    return r


def cast(db: DB, i: int) -> list[str]:
    return [x["character_id"] for x in db.all("SELECT character_id FROM brand_cast WHERE request_id=? ORDER BY rowid", i)]


def files(db: DB, i: int) -> list[dict]:
    return db.all("SELECT * FROM brand_files WHERE request_id=? AND removed=0 ORDER BY id", i)


def new(db: DB, name: str, brand_id: int | None = None) -> int:
    name = " ".join(str(name or "").split())
    with db.tx() as c:
        if brand_id is None:
            if not 1 <= len(name) <= 80:
                raise core.Refused("Write the name of the brand first.")
            c.execute("INSERT OR IGNORE INTO brands(name,at) VALUES(?,?)", (name, time.time()))
            brand_id = c.execute("SELECT id FROM brands WHERE name=?", (name,)).fetchone()[0]
        elif not c.execute("SELECT 1 FROM brands WHERE id=?", (brand_id,)).fetchone():
            raise core.Refused("There is no such brand.")
        i = c.execute("INSERT INTO brand_requests(brand_id,form,made_at,changed_at) VALUES(?,?,?,?)", (brand_id, js(EMPTY), time.time(), time.time())).lastrowid
        event(c, None, f"new brand request {i}")
    return i


def save(c: sqlite3.Connection, r: dict, b: dict) -> set[str]:
    """Saves the fields that are given and says which ones really changed."""
    x = clean(b)
    small = {k: x.pop(k) for k in ("rerelease", "posted_by") if k in x}
    changed = {k for k, v in x.items() if r["form"].get(k) != v} | {k for k, v in small.items() if r[k] != v}
    if x:
        c.execute("UPDATE brand_requests SET form=? WHERE id=?", (js({**r["form"], **x}), r["id"]))
    for k, v in small.items():
        if r[k] != v:
            c.execute(f"UPDATE brand_requests SET {k}=? WHERE id=?", (v, r["id"]))
    if "brand" in b and (n := " ".join(str(b["brand"]).split())) != r["brand"]:
        if not 1 <= len(n) <= 80:
            raise core.Refused("Write the name of the brand.")
        try:
            c.execute("UPDATE brands SET name=? WHERE id=?", (n, r["brand_id"]))
        except sqlite3.IntegrityError as e:
            raise core.Refused(f"{n} is already in the list. Start a new request for that brand, so files of two brands are never mixed.") from e
        c.execute("UPDATE shows SET name=? WHERE id=?", (f"Brand: {n}", f"brand_{r['brand_id']}"))
        changed.add("brand")
    if "characters" in b:
        want = list(dict.fromkeys(str(x) for x in b["characters"] or []))
        have = [y[0] for y in c.execute("SELECT character_id FROM brand_cast WHERE request_id=?", (r["id"],))]
        if set(want) != set(have):
            characters.seed(c)
            c.execute("DELETE FROM brand_cast WHERE request_id=?", (r["id"],))
            try:
                c.executemany("INSERT INTO brand_cast VALUES(?,?)", [(r["id"], w) for w in want])
            except sqlite3.IntegrityError as e:
                raise core.Refused(f"{str(e).capitalize()}.") from e
            changed.add("characters")
    if changed:
        c.execute("UPDATE brand_requests SET changed_at=? WHERE id=?", (time.time(), r["id"]))
    return changed


def missing(db: DB, r: dict) -> list[dict]:
    """What the form still needs before it can be submitted."""
    f, who = r["form"], cast(db, r["id"])
    out = [{"field": k, "text": f"Please add {NAMES[k]}."} for k in ("business_type", "contact", "email", "product", "main_points", "context", "audience", "style", "moods", "deadline") if not f[k]]
    say = lambda k, t: out.append({"field": k, "text": t})
    if f["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", f["email"]):
        say("email", "This email address does not look right.")
    if f["deadline"] and f["deadline"] < str(date.today()):
        say("deadline", "The deadline is in the past.")
    if f["story_mode"] in ("theirs", "both") and not f["story_text"]:
        say("story_text", "Please add the brand's story.")
    s = next((s for s in STYLES if s["id"] == f["style"]), None)
    own = {x["id"] for x in db.all("SELECT id FROM characters WHERE brand_id=?", r["brand_id"])}
    need = {"podcast": ("nithya" in who, "This style needs Nithya."), "potta_man": ("potta_man" in who, "This style needs Potta Man."),
            "animals": (bool({"dog", "cat", "cow", "buffalo"} & set(who)), "Choose at least one of the four animals."),
            "new": (bool(own & set(who)), "Add the brand's new character."), "mix": (len(who) > 1, "A mix needs at least two characters.")}
    if s and s["id"] in need and not need[s["id"]][0]:
        say("characters", need[s["id"]][1])
    never = [words(n) for n in f["never_say"]]
    if both := [m for m in f["must_say"] if any(f" {n}" in f" {words(m)}" for n in never)]:
        say("must_say", f"\"{both[0]}\" is in the must-say list but holds something from the never-say list.")
    return out


def advice(db: DB, r: dict) -> list[str]:
    out, kinds, who = [], {f["kind"] for f in files(db, r["id"])}, cast(db, r["id"])
    if not kinds & {"photo", "logo", "frame"}:
        out.append("No photo or logo is uploaded. The film will not show the product, because the crew never draws it.")
    out += [t for i in who if (t := characters.problem(db, i, r["brand_id"]))]
    if real := [characters.get(db, i)["name"] for i in who if i in ("nithya", "news_anchor")]:
        out.append(NO_TALKING.format(who=" and ".join(real)))
    out += [f"The text of {f['name']} could not be read. If it holds claims about the product, copy them into the main points." for f in files(db, r["id"])
            if f["kind"] in ("brochure", "document") and not f["text"]]
    return out


# -- files ----------------------------------------------------------------------------------------------------
def _document(name: str, data: bytes, kind: str) -> tuple[str, str]:
    """(ending, text). A document is only read as information. It is never opened by another program and nothing in it is run."""
    end = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if len(data) > DOC_MOST:
        raise core.Refused("This file is larger than 20 MB.")
    if end == "pdf" and data[:1024].lstrip().startswith(b"%PDF-"):
        return ".pdf", ""
    if end in ("txt", "eml"):
        if b"\x00" in data:
            raise core.Refused("This file is not plain text.")
        return f".{end}", data.decode("utf-8", "replace")[:TEXT_MOST] if end == "txt" else ""
    if end == "docx" and kind != "email":
        try:
            with zipfile.ZipFile(BytesIO(data)) as z, z.open("word/document.xml") as d:
                x = d.read(5_000_001)
            if len(x) > 5_000_000:
                raise ValueError("too large")
            from html import unescape
            t = re.sub(r"<w:t(?: [^>]*)?>|</w:t>", "", re.sub(r"</w:p>", "\n", x.decode("utf-8", "replace")))
            return ".docx", unescape(re.sub(r"<[^>]+>", "", t)).strip()[:TEXT_MOST]
        except (zipfile.BadZipFile, KeyError, ValueError, RuntimeError, NotImplementedError, OSError) as e:
            raise core.Refused("This Word file could not be read.") from e
    raise core.Refused("Use an email file, PDF, PNG, JPG or text file." if kind == "email" else "Use a PDF, Word (docx), text, PNG or JPG file.")


def add_file(db: DB, i: int, kind: str, name: str, data: bytes, note: str = "") -> int:
    r = get(db, i)
    if kind not in KINDS:
        raise core.Refused("Say what this file is: photo, logo, exact frame, brochure, document or email.")
    if r["state"] in ("declined", "delivered", "posted") and not (kind == "email" and r["state"] != "declined"):
        raise core.Refused("This request is closed.")
    if not data:
        raise core.Refused("This file is empty.")
    if len(files(db, i)) >= FILES_MOST:
        raise core.Refused(f"A request can have at most {FILES_MOST} files.")
    name = re.sub(r"[\x00-\x1f/\\]+", " ", str(name or "file")).strip()[-120:] or "file"
    if kind in ("photo", "logo", "frame") or name.lower().endswith((".png", ".jpg", ".jpeg")):
        end, text = characters.picture(data), ""
    else:
        end, text = _document(name, data, kind)
    path, h = characters.store(core.DATA / "brands" / str(r["brand_id"]) / str(i), data, end)
    with db.tx() as c:
        if kind != "email" and c.execute("SELECT 1 FROM brand_files WHERE request_id=? AND sha256=? AND kind=? AND removed=0", (i, h, kind)).fetchone():
            raise core.Refused("This file is already here.")
        n = c.execute("INSERT INTO brand_files(brand_id,request_id,kind,name,path,sha256,size,text,note,at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (r["brand_id"], i, kind, name, path, h, len(data), text, str(note or "").strip()[:300], time.time())).lastrowid
        c.execute("UPDATE brand_requests SET changed_at=? WHERE id=?", (time.time(), i))
    return n


def take_out(db: DB, i: int, file_id: int) -> None:
    """Off the list. The file itself is kept."""
    with db.tx() as c:
        if c.execute("SELECT 1 FROM brand_answers WHERE file_id=?", (file_id,)).fetchone():
            raise core.Refused("This email is the proof of the brand's yes. It stays.")
        if not c.execute("UPDATE brand_files SET removed=1 WHERE id=? AND request_id=? AND removed=0", (file_id, i)).rowcount:
            raise core.Refused("There is no such file in this request.")


def snapshot(db: DB, r: dict) -> dict:
    """The request as the film was started with. Later changes start a new script, so film and request never drift apart."""
    keep = ("id", "kind", "name", "path", "sha256", "note", "text")
    return {"request": r["id"], "brand_id": r["brand_id"], "brand": r["brand"], **r["form"], "posted_by": r["posted_by"], "characters": cast(db, r["id"]),
            "files": [{k: f[k] for k in keep} for f in files(db, r["id"]) if f["kind"] != "email"], "idea": r["ideas"][r["pick"] - 1] if r["pick"] else None}


def of_film(db: DB, f: dict) -> dict | None:
    """The saved request behind a film, also for its English version."""
    b = db.one("SELECT * FROM brand_films WHERE film_id=?", f.get("parent_id") or f["id"])
    return json.loads(b["snapshot"]) if b else None


# -- where it stands ------------------------------------------------------------------------------------------
STAGES = [
    ("form", "The request", "You", "The form is filled in for the brand."),
    ("accept", "Your yes to the request", "You", "You read the request and accept or decline it."),
    ("story", "Story", "Story Writer", "The story is chosen: the brand's own, one of 3 ideas, or both together."),
    ("script", "Script", "Dialogue Writer", "The script is written and checked against the brand's own words."),
    ("script_owner", "Your yes to the script", "You", "You read the script and approve it, or ask for changes."),
    ("script_brand", "The brand's yes to the script", "The brand", "You send them the script. Their email with the yes is uploaded here."),
    ("making", "The film is made", "The crew", "The crew makes the film from the approved script."),
    ("film_owner", "Your yes to the film", "You", "You watch the film and approve it, or ask for changes."),
    ("film_brand", "The brand's final yes", "The brand", "You send them the film. Their email with the final yes is uploaded here."),
    ("out", "Delivered or posted", "You", "You hand the film to the brand, or post it as a paid promotion."),
]
SAY = {
    "draft": ("form", "This request is a draft.", "Fill in the form and submit it.", "After you submit it, you accept or decline it."),
    "submitted": ("accept", "This request waits for your answer.", "Accept or decline it.", "After you accept, the story starts by itself."),
    "declined": ("accept", "You declined this request.", "", "Nothing happens any more, unless you open it again as a draft."),
    "story_wait": ("story", "The crew is thinking of 3 ideas.", "", "Then you choose one. It usually takes a few minutes."),
    "story_choose": ("story", "3 ideas are ready.", "Choose one idea.", "Then the script is written by itself."),
    "story_failed": ("story", "The ideas could not be made.", "Press Try again.", "Then you choose one idea."),
    "story_cast": ("story", "A character of this story has no approved sheet.", "Approve the character sheet.", "Then press Start the script."),
    "script": ("script", "The script is being written.", "", "Then you read it."),
    "script_owner": ("script_owner", "The script waits for you.", "Read the script and decide.", "After your yes it goes to the brand."),
    "script_brand": ("script_brand", "The brand has the next word on the script.", "Send them the script and upload their answer.", "After their yes the film is made."),
    "making": ("making", "The film is being made.", "", "Then you watch it."),
    "film_owner": ("film_owner", "The film waits for you.", "Watch the film and decide.", "After your yes it goes to the brand."),
    "film_brand": ("film_brand", "The brand has the next word on the film.", "Send them the film and upload their answer.", "After their final yes it can go out."),
    "ready_luxe": ("out", "Everyone said yes. The film is ready to post.", "Post it by hand as a paid promotion, then press Posted.", "Accounts are not connected yet, so nothing is posted by itself."),
    "ready_brand": ("out", "Everyone said yes. The film is ready for the brand.", "Send the film to the brand, then press Delivered.", "Then this request is finished."),
    "delivered": ("out", "The film was delivered to the brand.", "", "This request is finished."),
    "posted": ("out", "You marked this film as posted.", "", "This request is finished."),
    "blocked": ("making", "The work stopped.", "Read why it stopped.", "It goes on when this is solved."),
    "rejected": ("script", "You rejected this film.", "Change the request to start again, or leave it.", "Nothing happens until you decide."),
}


def said_yes(db: DB, film_id: int, what: str) -> bool:
    root = film_id
    if what == "script":
        root = (db.one("SELECT COALESCE(parent_id,id) i FROM films WHERE id=?", film_id) or {"i": film_id})["i"]
    v = db.one("SELECT id FROM versions WHERE film_id=? AND kind=? ORDER BY number DESC LIMIT 1", root, what)
    return bool(v and db.one("SELECT 1 FROM brand_answers WHERE what=? AND answer='yes' AND version_id=?", what, v["id"]))


def state(db: DB, r: dict) -> str:
    """Read from the film and the answers each time, so the list can never say something that is not so."""
    if r["state"] != "accepted":
        return r["state"]
    f = db.one("SELECT * FROM films WHERE id=?", r["film_id"]) if r["film_id"] else None
    if not f:
        if r["form"]["story_mode"] != "theirs" and not r["pick"]:
            return {"ready": "story_choose", "failed": "story_failed"}.get(r["ideas_state"], "story_wait")
        return "story_cast"
    s = f["status"]
    if s == "producing":
        return "making" if said_yes(db, f["id"], "script") else "script_brand"
    if s in ("approved", "in_reserve"):
        return f"ready_{r['posted_by']}" if said_yes(db, f["id"], "final") else "film_brand"
    return {"planned": "script", "writing": "script", "script_wait": "script_owner", "final_wait": "film_owner", "released": "posted", "blocked": "blocked"}.get(s, "rejected")


def where(db: DB, r: dict) -> dict:
    s = state(db, r)
    at, text, need, then = SAY[s]
    f = db.one("SELECT * FROM films WHERE id=?", r["film_id"]) if r["film_id"] else None
    if s == "story_failed" and r["ideas_error"]:
        text = f"{text} {r['ideas_error']}"
    if s == "blocked":
        text, at = f"{text} {f['blocked_why']}".strip(), "making" if said_yes(db, f["id"], "script") else "script"
    if s == "story_cast" and not any(characters.problem(db, i, r["brand_id"]) for i in cast(db, r["id"])):
        text, need, then = "Everything is ready for the script.", "Press Start the script.", "Then the script is written."
    n = [x[0] for x in STAGES].index(at)
    done = s in ("delivered", "posted")
    steps = [{"id": i, "label": a, "who": w, "what": t, "state": "done" if done or k < n else "now" if k == n else "next"} for k, (i, a, w, t) in enumerate(STAGES)]
    return {"state": s, "text": text, "need": need, "next": then, "steps": steps, "since": f["since"] if f and r["state"] == "accepted" else r["changed_at"]}


def rounds(db: DB, i: int) -> dict:
    return {"used": db.one("SELECT COUNT(*) n FROM brand_answers WHERE request_id=? AND answer='changes'", i)["n"], "free": None, "decided": False, "text": ROUNDS}


def detail(db: DB, i: int) -> dict:
    r = get(db, i)
    f = db.one("SELECT id,title,status,due FROM films WHERE id=?", r["film_id"]) if r["film_id"] else None
    fs = [{**{k: x[k] for k in ("id", "kind", "name", "size", "note", "at")}, "kind_text": KINDS[x["kind"]], "path": x["path"] if x["path"].endswith((".png", ".jpg")) else None,
           "download": f"/api/brand/files/{x['id']}", "text_read": bool(x["text"])} for x in files(db, i)]
    v = {k: db.one("SELECT id,number,path,made_at FROM versions WHERE film_id=? AND kind=? ORDER BY number DESC LIMIT 1", f["id"], k) if f else None for k in ("script", "final")}
    return {"id": i, "brand_id": r["brand_id"], "brand": r["brand"], "form": {**r["form"], "rerelease": bool(r["rerelease"]), "posted_by": r["posted_by"]},
            "characters": [characters.get(db, x) for x in cast(db, i)], "files": fs, "missing": missing(db, r), "advice": advice(db, r), **where(db, r),
            "ideas": {"state": r["ideas_state"], "options": r["ideas"], "pick": r["pick"], "note": r["ideas_note"], "error": r["ideas_error"]},
            "film": {**f, "link": f"#/film/{f['id']}"} if f else None, "script": v["script"], "final": v["final"], "rounds": rounds(db, i),
            "answers": db.all("SELECT id,what,answer,version_id,file_id,who,words,at FROM brand_answers WHERE request_id=? ORDER BY id DESC", i),
            "paid_promotion": r["posted_by"] == "luxe", "changed_at": r["changed_at"], "made_at": r["made_at"], "why": r["why"], "only_here": ONLY_HERE}


def listing(db: DB) -> dict:
    out = []
    for x in db.all("SELECT id FROM brand_requests ORDER BY changed_at DESC"):
        r = get(db, x["id"])
        w = where(db, r)
        pic = next((f["path"] for k in ("logo", "photo", "frame") for f in files(db, r["id"]) if f["kind"] == k), None)
        out.append({"id": r["id"], "brand_id": r["brand_id"], "brand": r["brand"], "product": r["form"]["product"], "style": r["form"]["style"], "deadline": r["form"]["deadline"],
                    "picture": pic, "film_id": r["film_id"], "changed_at": r["changed_at"], **{k: w[k] for k in ("state", "text", "need", "next", "steps", "since")}})
    return {"requests": out, "brands": db.all("SELECT id,name FROM brands ORDER BY name"), "only_here": ONLY_HERE, "rounds": ROUNDS}


def options() -> dict:
    return {"business_types": BUSINESS, "styles": STYLES, "moods": MOODS, "lengths": LENGTHS, "languages": [{"id": "te", "name": "Telugu"}], "language_note": "Telugu only for now. English starts once Telugu works well.",
            "story_modes": STORY, "file_kinds": [{"id": k, "name": v} for k, v in KINDS.items()], "only_here": ONLY_HERE, "rounds": ROUNDS}


def blank_form() -> str:
    a = ["LUXE STUDIOS: request for a brand video", "Write your answers under each question and send this back by email with your files.", "",
         "1. Name of the brand:", f"2. Business type ({', '.join(BUSINESS)}):", "3. Contact person and email:", "4. The product, and its main points. We only say about it what you write here:",
         "5. What should the video say, and who is it for?", "6. Style: " + "; ".join(f"{s['name']} ({s['example']})" for s in STYLES),
         "7. Characters: ours, your own (send a picture), or a new one (describe it):", "8. Product, place, props, music mood, and any picture that must be shown exactly as it is:",
         "9. The story: your own, ours (we send 3 ideas), or both together:", f"10. Mood: {', '.join(MOODS)}:", "11. Points we must say, word for word:", "12. Words or points we must never say:",
         f"13. Length: {', '.join(map(str, LENGTHS))} seconds. Language: Telugu.", "14. Deadline:", "15. Who posts the film: LUXE STUDIOS (marked as a paid promotion) or you?",
         "16. May LUXE STUDIOS release it again every 10 days? Yes or no:", "", "Please attach: product photos and logo as PNG or JPG, brochures and documents as PDF, Word or text.",
         "Your pictures, logo and product are shown exactly as you send them.", "You approve the script before the film is made, and the film before it goes out."]
    return "\n\n".join(a) + "\n"
