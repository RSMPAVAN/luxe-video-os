"""Character library: ours and the brands'. A sheet counts only after the owner's click, and a brand's character stays with that brand."""
from __future__ import annotations

import io
import re
import sqlite3
import time
import warnings
from hashlib import sha256
from pathlib import Path

from fastapi import APIRouter, Body, Form, UploadFile

from luxe import core
from luxe.config import DATA
from luxe.db import DB, event

SCHEMA = """
CREATE TABLE IF NOT EXISTS characters(id TEXT PRIMARY KEY, name TEXT NOT NULL, brand_id INT, kind TEXT NOT NULL DEFAULT '', nature TEXT NOT NULL DEFAULT '',
  wants TEXT NOT NULL DEFAULT '', look TEXT NOT NULL DEFAULT '', voice TEXT NOT NULL DEFAULT '', shows TEXT NOT NULL DEFAULT '', at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS character_sheets(id INTEGER PRIMARY KEY, character_id TEXT NOT NULL REFERENCES characters(id), path TEXT NOT NULL, sha256 TEXT NOT NULL,
  problem TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT 'waiting' CHECK(state IN('waiting','approved','rejected')), words TEXT NOT NULL DEFAULT '',
  at REAL NOT NULL, decided_at REAL);
CREATE TRIGGER IF NOT EXISTS character_owner_fixed BEFORE UPDATE ON characters WHEN NEW.brand_id IS NOT OLD.brand_id OR NEW.id<>OLD.id
 BEGIN SELECT RAISE(ABORT,'a character always stays with the one it was made for'); END;
CREATE TRIGGER IF NOT EXISTS character_kept BEFORE DELETE ON characters BEGIN SELECT RAISE(ABORT,'characters are never deleted'); END;
CREATE TRIGGER IF NOT EXISTS sheet_starts_waiting BEFORE INSERT ON character_sheets WHEN NEW.state<>'waiting'
 BEGIN SELECT RAISE(ABORT,'a new sheet waits for the owner'); END;
CREATE TRIGGER IF NOT EXISTS sheet_fixed BEFORE UPDATE ON character_sheets WHEN NEW.path<>OLD.path OR NEW.sha256<>OLD.sha256 OR NEW.character_id<>OLD.character_id
  OR NEW.problem<>OLD.problem OR OLD.state<>'waiting'
 BEGIN SELECT RAISE(ABORT,'a decided sheet cannot be changed, add a new one'); END;
CREATE TRIGGER IF NOT EXISTS sheet_with_problem BEFORE UPDATE ON character_sheets WHEN NEW.state='approved' AND NEW.problem<>''
 BEGIN SELECT RAISE(ABORT,'this sheet still has an open point'); END;
CREATE TRIGGER IF NOT EXISTS sheet_kept BEFORE DELETE ON character_sheets BEGIN SELECT RAISE(ABORT,'sheets are never deleted'); END;
"""
HOODIE = "COMING SOON BY RTC BUS"
OLD_HOODIE = f'The back of his hoodie still says "DIET STARTS TOMORROW". It must say "{HOODIE}" before episode 1.'
SAME_FACE = "The news anchor and Nithya are the same woman in your pictures."

# natures and wants are the owner's own words, bible sections 4 to 7. Voices are the entries in engines/voice/voices.yaml
OURS = [
    dict(id="dog", name="Dog", kind="animal", nature="Overexcited, thinks he is the security head", wants="Praise", voice="gem_dog", shows="Animal stories",
         look="Orange-brown and cream street dog. One ear stands up with a small notch, the other is folded. Curled tail."),
    dict(id="cat", name="Cat", kind="animal", nature="Proud, thinks she owns the house", wants="Respect and milk", voice="gem_cat", shows="Animal stories",
         look="White, grey and orange calico cat with green, half-closed eyes and a dark grey tail."),
    dict(id="cow", name="Cow", kind="animal", nature="Calm, always wins", wants="Peace", voice="gem_cow", shows="Animal stories",
         look="Cream cow with short horns, pink ears and a brass bell on a cord."),
    dict(id="buffalo", name="Buffalo", kind="animal", nature="Lazy, slow, funniest reactions", wants="Food and his mud pond", voice="gem_buffalo", shows="Animal stories",
         look="Big dark grey buffalo with wide curled horns, often with grass in his mouth."),
    dict(id="potta_man", name="Potta Man", kind="person", nature="Was hurt by how society treated him, and now answers it with calm satire. Straight face, a short pause, then the line. He never shouts",
         wants="To stand with the hurt person", voice="gem_potta", shows="Potta Man",
         look=f'Chill Bro: gold shades, full beard, yellow hoodie with "POTTA TIFFIN CLUB" in front and "{HOODIE}" on the back, headphones, checked blue lungi, red sneakers.'),
    dict(id="reviewer", name="Movie reviewer", kind="person", nature="A big excited film fan, funny, never unkind", wants="To tell you if the film is worth your evening", voice="gem_movie", shows="Movie reviews",
         look="Curly black hair and full beard, black glasses, open dark red checked shirt over a black t-shirt, olive trousers, white sneakers."),
    dict(id="news_anchor", name="News anchor", kind="person", nature="Calm, clear and friendly. Never takes a side", wants="That you understand the news", voice="gem_news", shows="News Desk",
         look="Realistic woman with long dark hair, teal silk saree with gold border, maroon blouse, gold earrings, at a news desk."),
    dict(id="nithya", name="Nithya", kind="person", nature="Curious, warm, listens and asks one more question", wants="The true story behind the famous name", voice="", shows="The Encounter",
         look="Realistic woman with long dark hair, teal silk saree with gold border, maroon blouse, gold earrings."),
]
FILMABLE = {"dog", "cat", "cow", "buffalo", "potta_man", "reviewer"}      # the film engine can show these; realistic people need the talking engine
MOST = 25_000_000
STATES = {"no_sheet": "There is no character sheet yet.", "waiting": "The sheet waits for your yes.", "open_point": "Something on the sheet must change first.",
          "approved": "Approved. This character can be used.", "rejected": "You rejected this sheet. A new one is needed."}


def picture(data: bytes) -> str:
    """The ending of an honest PNG or JPG. Everything else is refused; the bytes are never changed."""
    from PIL import Image
    if len(data) > MOST:
        raise core.Refused("This picture is larger than 25 MB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)      # a picture made to fill the memory
            with Image.open(io.BytesIO(data), formats=("PNG", "JPEG")) as i:
                kind, size = i.format, i.size
                i.load()
    except Exception as e:  # noqa: BLE001 - whatever is wrong with a stranger's file, the answer is the same
        raise core.Refused("This is not a picture the app can read. Save it as PNG or JPG and try again.") from e
    if min(size) < 64:
        raise core.Refused("This picture is too small to use.")
    return {"PNG": ".png", "JPEG": ".jpg"}[kind]


def store(folder: Path, data: bytes, ending: str) -> tuple[str, str]:
    """Named by its content, so the same file is never kept twice and never written over."""
    h = sha256(data).hexdigest()
    p = folder / f"{h[:24]}{ending}"
    folder.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        part = p.with_suffix(".part")
        part.write_bytes(data)
        part.replace(p)
    return str(p.relative_to(DATA)), h


def seed(c: sqlite3.Connection) -> None:
    for x in OURS:
        c.execute("INSERT OR IGNORE INTO characters(id,name,kind,nature,wants,look,voice,shows,at) VALUES(:id,:name,:kind,:nature,:wants,:look,:voice,:shows,:at)", {**x, "at": time.time()})


def _seeded(db: DB) -> None:
    if db.one("SELECT COUNT(*) n FROM characters WHERE brand_id IS NULL")["n"] < len(OURS):
        with db.tx() as c:
            seed(c)


def sheet(db: DB, character_id: str) -> dict | None:
    """The newest approved sheet: the one that films use."""
    return db.one("SELECT * FROM character_sheets WHERE character_id=? AND state='approved' ORDER BY id DESC LIMIT 1", character_id)


def problem(db: DB, character_id: str, brand_id: int | None = None) -> str:
    """Why this character may not be used now for this brand, or ""."""
    _seeded(db)
    x = db.one("SELECT * FROM characters WHERE id=?", character_id)
    if not x:
        return "There is no such character."
    if x["brand_id"] is not None and x["brand_id"] != brand_id:
        return f"{x['name']} belongs to another brand and can never be used here."
    return "" if sheet(db, character_id) else f"{x['name']} needs a character sheet with your yes first."


def card(db: DB, x: dict) -> dict:
    sheets = db.all("SELECT * FROM character_sheets WHERE character_id=? ORDER BY id DESC", x["id"])
    new, used = sheets[0] if sheets else None, next((s for s in sheets if s["state"] == "approved"), None)
    state = "no_sheet" if not new else "open_point" if new["state"] == "waiting" and new["problem"] else new["state"]
    notes = [SAME_FACE] if x["id"] in ("nithya", "news_anchor") else []
    if x["id"] == "potta_man" and not used:
        notes.append(OLD_HOODIE)
    if not x["voice"]:
        notes.append("No voice is chosen yet.")
    need = {"no_sheet": "Add the character sheet.", "waiting": "Look at the sheet and say yes or no.", "open_point": "Add a corrected sheet.", "rejected": "Add a new sheet."}.get(state, "")
    order = ["sheet", "yes", "ready"]
    now = {"no_sheet": 0, "open_point": 0, "rejected": 0, "waiting": 1, "approved": 3}[state]
    return {**{k: x[k] for k in ("id", "name", "brand_id", "kind", "nature", "wants", "look", "voice", "shows")}, "ours": x["brand_id"] is None,
            "state": state, "state_text": STATES[state], "usable": bool(used), "need": need, "notes": notes,
            "picture": (used or new or {}).get("path"), "open_point": new["problem"] if new else "",
            "steps": [{"id": i, "label": t, "who": w, "state": "done" if n < now else "now" if n == now else "next"}
                      for n, (i, t, w) in enumerate(zip(order, ("Character sheet", "Your yes", "Ready to use"), ("You", "You", "The crew")))],
            "next": "The crew can use this character in films." if used else "After your yes to the sheet, this character can be used.",
            "sheets": [{k: s[k] for k in ("id", "path", "state", "problem", "words", "at", "decided_at")} for s in sheets]}


def get(db: DB, character_id: str) -> dict:
    _seeded(db)
    x = db.one("SELECT * FROM characters WHERE id=?", character_id)
    if not x:
        raise core.Refused("There is no such character.")
    return card(db, x)


def library(db: DB) -> dict:
    _seeded(db)
    ours = {x["id"]: x for x in db.all("SELECT * FROM characters WHERE brand_id IS NULL")}
    groups = []
    for b in db.all("SELECT * FROM brands ORDER BY name"):
        rows = db.all("SELECT * FROM characters WHERE brand_id=? ORDER BY at", b["id"])
        if rows:
            groups.append({"brand_id": b["id"], "brand": b["name"], "characters": [card(db, x) for x in rows]})
    return {"ours": [card(db, ours[x["id"]]) for x in OURS], "brands": groups, "waiting": waiting(db),
            "rule": "A brand's characters are only ever used for that brand."}


FIELDS = {"name": 60, "kind": 40, "nature": 400, "wants": 200, "look": 1500, "voice": 40}


def _facts(b: dict) -> dict:
    out = {}
    for k, most in FIELDS.items():
        if k in b:
            v = str(b[k] or "").strip()
            if len(v) > most:
                raise core.Refused(f"The {k} is too long. Use at most {most} characters.")
            out[k] = v
    return out


def _voice_ok(v: str) -> None:
    if v:
        import yaml
        from luxe.config import ROOT
        look = yaml.safe_load((ROOT / "packs" / "brand" / "look.yaml").read_text())
        if v not in look["voices"]:
            raise core.Refused("Choose one of the voices in the list.")


def add(db: DB, brand_id: int, b: dict) -> str:
    x = {**dict.fromkeys(FIELDS, ""), **_facts(b)}
    if not x["name"] or not x["look"] or not x["nature"]:
        raise core.Refused("A new character needs a name, a nature and a description of how it looks.")
    _voice_ok(x["voice"])
    brand = db.one("SELECT * FROM brands WHERE id=?", brand_id)
    if not brand:
        raise core.Refused("There is no such brand.")
    slug = re.sub(r"[^a-z0-9]+", "_", x["name"].lower()).strip("_")[:30] or "character"
    with db.tx() as c:
        base = i = f"b{brand_id}_{slug}"
        n = 1
        while c.execute("SELECT 1 FROM characters WHERE id=?", (i,)).fetchone():
            n += 1
            i = f"{base}_{n}"
        c.execute("INSERT INTO characters(id,name,brand_id,kind,nature,wants,look,voice,shows,at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (i, x["name"], brand_id, x["kind"], x["nature"], x["wants"], x["look"], x["voice"], brand["name"], time.time()))
        event(c, None, f"new character {x['name']} for {brand['name']}")
    return i


def change(db: DB, character_id: str, b: dict) -> None:
    x, new = get(db, character_id), _facts(b)
    if x["ours"]:
        raise core.Refused("Our own characters keep their nature and look. Only their sheet can be renewed.")
    if any(k in new and not new[k] for k in ("name", "nature", "look")):
        raise core.Refused("A character needs a name, a nature and a description of how it looks.")
    _voice_ok(new.get("voice", ""))
    with db.tx() as c:
        for k, v in new.items():
            c.execute(f"UPDATE characters SET {k}=? WHERE id=?", (v, character_id))      # k comes from FIELDS, never from outside


def add_sheet(db: DB, character_id: str, data: bytes, hoodie_changed: bool = False) -> int:
    get(db, character_id)
    bad = OLD_HOODIE if character_id == "potta_man" and not hoodie_changed else ""
    path, h = store(DATA / "characters_library" / character_id, data, picture(data))
    with db.tx() as c:
        if c.execute("SELECT 1 FROM character_sheets WHERE character_id=? AND sha256=? AND problem=? AND state<>'rejected'", (character_id, h, bad)).fetchone():
            raise core.Refused("This sheet is already in the library.")
        i = c.execute("INSERT INTO character_sheets(character_id,path,sha256,problem,at) VALUES(?,?,?,?,?)", (character_id, path, h, bad, time.time())).lastrowid
        event(c, None, f"new sheet for {character_id}, it waits for the owner")
        return i


def decide(db: DB, character_id: str, sheet_id: int, decision: str, words: str = "") -> None:
    """The owner's click, the only way a sheet is approved."""
    if decision not in ("approve", "reject"):
        raise core.Refused("Choose yes or no for this sheet.")
    with db.tx() as c:
        s = c.execute("SELECT * FROM character_sheets WHERE character_id=? ORDER BY id DESC LIMIT 1", (character_id,)).fetchone()
        if not s or s["id"] != sheet_id:
            raise core.Refused("There is a newer sheet. Look at that one first.")
        if s["state"] != "waiting":
            raise core.Refused("You already decided on this sheet.")
        if decision == "approve" and s["problem"]:
            raise core.Refused(s["problem"])
        if core.sha(DATA / s["path"]) != s["sha256"]:
            raise core.Refused("The sheet's file changed after it was added. Add it again.")
        c.execute("UPDATE character_sheets SET state=?, words=?, decided_at=? WHERE id=?", ("approved" if decision == "approve" else "rejected", words.strip()[:1000], time.time(), sheet_id))
        event(c, None, f"the owner said {'yes' if decision == 'approve' else 'no'} to the sheet of {character_id}")


def sheet_order(db: DB, character_id: str) -> str:
    """The words to give a picture tool, so the owner or the brand can make the sheet."""
    x = get(db, character_id)
    return (f"Character sheet of one character, wide picture, plain light background, no text. {x['name']}: {x['look']} Nature: {x['nature']}. "
            "Top row: the whole body from the front, three-quarter, side and back. Middle row: six faces: calm, happy, surprised, angry, sad, laughing. "
            "Bottom row: three typical poses. Exactly the same face, body, clothes and colours everywhere. Polished 3D animated film look. Not a real person and not another company's character.")


def waiting(db: DB) -> list[dict]:
    _seeded(db)
    return [{"wing": "characters", "title": f"Character sheet: {r['name']}", "what": "Look at the sheet and say yes or no.", "link": "#/characters", "since": r["at"]}
            for r in db.all("SELECT s.*, x.name FROM character_sheets s JOIN characters x ON x.id=s.character_id WHERE s.state='waiting' AND s.problem='' "
                            "AND s.id=(SELECT MAX(id) FROM character_sheets WHERE character_id=x.id) ORDER BY s.at")]


def router(db: DB) -> APIRouter:
    r = APIRouter()

    @r.get("/characters")
    def all_():
        return library(db)

    @r.get("/characters/{i}")
    def one(i: str):
        return {**get(db, i), "sheet_order": sheet_order(db, i)}

    @r.post("/characters")
    def new(b: dict = Body()):
        if not isinstance(b.get("brand_id"), int):
            raise core.Refused("Choose the brand this character is made for.")
        return get(db, add(db, b["brand_id"], b))

    @r.post("/characters/{i}")
    def edit(i: str, b: dict = Body()):
        change(db, i, b)
        return get(db, i)

    @r.post("/characters/{i}/sheet")
    async def upload(i: str, file: UploadFile, hoodie_changed: bool = Form(False)):
        add_sheet(db, i, await file.read(MOST + 1), hoodie_changed)
        return get(db, i)

    @r.post("/characters/{i}/decision")
    def decision(i: str, b: dict = Body()):
        decide(db, i, b.get("sheet_id"), b.get("decision"), str(b.get("words") or ""))
        return get(db, i)
    return r


def tick(db) -> None:
    return None
