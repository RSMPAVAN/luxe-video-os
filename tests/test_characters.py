"""The character library: every sheet waits for the owner, and a brand's character stays with that brand."""
import io
import sqlite3
import sys

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from luxe import core, server
from luxe.config import ROOT
from luxe.wings import brand_data, characters


def png(colour=(200, 90, 20), size=(200, 120), kind="PNG") -> bytes:
    b = io.BytesIO()
    Image.new("RGB", size, colour).save(b, kind)
    return b.getvalue()


@pytest.fixture
def web(studio, monkeypatch):
    monkeypatch.setattr(server, "DATA", core.DATA)
    return studio, TestClient(server.create(studio.db, background=False))


def test_our_eight_characters_with_their_nature_and_no_invented_yes(web):
    _, w = web
    x = w.get("/api/characters").json()
    assert [c["id"] for c in x["ours"]] == ["dog", "cat", "cow", "buffalo", "potta_man", "reviewer", "news_anchor", "nithya"]
    assert all(c["state"] == "no_sheet" and not c["usable"] and [s["state"] for s in c["steps"]] == ["now", "next", "next"] for c in x["ours"])
    assert x["ours"][0]["wants"] == "Praise" and x["brands"] == []


def test_a_sheet_counts_only_after_the_owners_yes(web):
    s, w = web
    c = w.post("/api/characters/dog/sheet", files={"file": ("dog.png", png())}).json()
    assert c["state"] == "waiting" and not c["usable"] and (core.DATA / c["picture"]).read_bytes() == png()
    assert w.get(f"/files/{c['picture']}").status_code == 200
    assert [x["title"] for x in characters.waiting(s.db)] == ["Character sheet: Dog"]
    c = w.post("/api/characters/dog/decision", json={"sheet_id": c["sheets"][0]["id"], "decision": "approve"}).json()
    assert c["usable"] and c["state"] == "approved" and characters.waiting(s.db) == [] and characters.problem(s.db, "dog") == ""
    # a newer sheet waits, the approved one stays in use
    c = w.post("/api/characters/dog/sheet", files={"file": ("dog2.png", png((1, 2, 3)))}).json()
    assert c["state"] == "waiting" and c["usable"] and c["picture"] == c["sheets"][1]["path"]


def test_potta_man_needs_the_new_hoodie(web):
    s, w = web
    c = w.post("/api/characters/potta_man/sheet", files={"file": ("p.png", png())}).json()
    assert c["state"] == "open_point" and "COMING SOON BY RTC BUS" in c["open_point"]
    r = w.post("/api/characters/potta_man/decision", json={"sheet_id": c["sheets"][0]["id"], "decision": "approve"})
    assert r.status_code == 400 and "RTC BUS" in r.json()["detail"]
    with pytest.raises(sqlite3.IntegrityError), s.db.tx() as t:
        t.execute("UPDATE character_sheets SET state='approved'")
    c = w.post("/api/characters/potta_man/sheet", files={"file": ("p2.png", png((9, 9, 9)))}, data={"hoodie_changed": "true"}).json()
    assert w.post("/api/characters/potta_man/decision", json={"sheet_id": c["sheets"][0]["id"], "decision": "approve"}).json()["usable"]


@pytest.mark.parametrize("data", [b"", b"not a picture", b"<svg xmlns='http://www.w3.org/2000/svg'><script>1</script></svg>", png(size=(20, 20)), png(kind="GIF")])
def test_only_real_pictures(web, data):
    r = web[1].post("/api/characters/cat/sheet", files={"file": ("cat.png", data)})
    assert r.status_code == 400 and len(r.json()["detail"]) < 100


def test_the_database_holds_the_rules(studio):
    characters._seeded(studio.db)
    i = characters.add_sheet(studio.db, "dog", png())
    for sql in ("INSERT INTO character_sheets(character_id,path,sha256,state,at) VALUES('dog','x','y','approved',1)", "DELETE FROM character_sheets",
                "UPDATE character_sheets SET path='other'", "DELETE FROM characters", "UPDATE characters SET brand_id=3"):
        with pytest.raises(sqlite3.IntegrityError), studio.db.tx() as c:
            c.execute(sql)
    (core.DATA / studio.db.one("SELECT path FROM character_sheets")["path"]).write_bytes(b"changed")
    with pytest.raises(core.Refused, match="changed"):
        characters.decide(studio.db, "dog", i, "approve")


def test_a_brands_character_is_new_and_stays_there(web):
    s, w = web
    a, b = brand_data.new(s.db, "Sprite"), brand_data.new(s.db, "Nokia")
    ra, rb = brand_data.get(s.db, a), brand_data.get(s.db, b)
    c = w.post("/api/characters", json={"brand_id": ra["brand_id"], "name": "Fizz", "nature": "cheeky", "look": "a small green drop with sunglasses", "voice": "gem_young_man"}).json()
    assert c["state"] == "no_sheet" and not c["ours"] and "green drop" in w.get(f"/api/characters/{c['id']}").json()["sheet_order"]
    assert "belongs to another brand" in characters.problem(s.db, c["id"], rb["brand_id"]) and "needs a character sheet" in characters.problem(s.db, c["id"], ra["brand_id"])
    assert w.get("/api/characters").json()["brands"][0]["brand"] == "Sprite"
    assert w.post(f"/api/characters/{c['id']}", json={"voice": "a real person"}).status_code == 400
    assert w.post("/api/characters/dog", json={"nature": "mean"}).status_code == 400
    assert w.post("/api/characters", json={"brand_id": 99, "name": "x", "nature": "y", "look": "z"}).status_code == 400


def test_import_copies_and_approves_nothing(studio, tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import import_characters as imp
    base = tmp_path / "owner"
    for n, p in enumerate(dict.fromkeys(imp.SHEETS.values())):
        (base / p).parent.mkdir(parents=True, exist_ok=True)
        (base / p).write_bytes(png((n, 0, 0)))
    assert all("would copy" in t for _, t in imp.run(studio.db, base, False)) and not (core.DATA / "characters_library").exists()
    assert all("copied" in t for _, t in imp.run(studio.db, base, True))
    assert all("already" in t for _, t in imp.run(studio.db, base, True))
    ours = {c["id"]: c for c in characters.library(studio.db)["ours"]}
    assert not any(c["usable"] for c in ours.values()) and ours["potta_man"]["state"] == "open_point" and ours["cow"]["state"] == "waiting"
