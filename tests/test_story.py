"""The writing room: research to an approvable script, comments, and an edited fact without a source."""
import json

import pytest

from luxe import claude, core, story

LINE = {"speaker": "Narrator", "te": "oka maata", "te_script": "ఒక మాట", "en": "one word", "factual": False, "sources": [], "picture": "a yard", "feeling": "calm"}
FACT = {"claim": "x", "title": "Page", "link": "https://example.org/a", "confidence": "certain"}


@pytest.fixture
def room(studio, monkeypatch):
    seen, answer = [], {"supported": True}

    def run(prompt, *, schema=None, tools="", **k):
        seen.append((schema, prompt, tools))
        lines = [dict(LINE, te=f"maata {i}") for i in range(8)]
        lines[1].update(factual=True, sources=[1])
        d = {id(story.FACTS): {"facts": [FACT] * 4, "careful": ""}, id(story.IDEAS): {"options": [{}] * 3, "pick": 2, "why": "w"},
             id(story.SCRIPT): {"title": "T", "lines": lines}, id(story.CHECKED): {"title": "T", "lines": lines, "changed": [], "careful": "look at line 2"},
             id(story.RECHECKED): {"lines": [{"id": 2, "factual": True, "sources": [5] if answer["supported"] else [], "note": "Nothing says this.", **answer}],
                                   "new_facts": [FACT] if answer["supported"] else []}}[id(schema)]
        return claude.Reply(ok=True, data=json.loads(json.dumps(d)))
    monkeypatch.setattr(claude, "run", run)
    with studio.db.tx() as c:
        c.execute("INSERT OR IGNORE INTO shows(id,name,format) VALUES('farm','Farm','animals')")
        f = core.new_film(c, kind="film", show="farm", title="Hello")
        core.start_round(c, f, "writing", story.WRITING, new_round=False)
    r = studio.runner()

    def go():
        while r.tick("agent"):
            pass
        return studio.db.one("SELECT * FROM films WHERE id=?", f), studio.db.one("SELECT * FROM versions WHERE film_id=? AND kind='script' ORDER BY number DESC", f)
    return studio.db, f, go, seen, answer


def test_script_reaches_the_owner_and_only_research_uses_the_web(room):
    db, f, go, seen, _ = room
    film, v = go()
    assert film["status"] == "script_wait" and film["careful"] == "look at line 2" and v["number"] == 1
    assert [bool(t) for _, _, t in seen] == [True, False, False, False]
    assert "old Telugu house" in seen[0][1]


def test_comments_change_the_script_without_new_research(room):
    db, f, go, seen, _ = room
    _, v = go()
    core.decide(db, f, v["id"], "rework", [{"t": None, "text": "make the cat colder"}])
    n = len(seen)
    film, v2 = go()
    assert film["status"] == "script_wait" and v2["number"] == 2 and len(seen) == n + 2 and "make the cat colder" in seen[n][1]


@pytest.mark.parametrize("ok", [True, False])
def test_an_edited_fact_needs_a_source(room, ok):
    db, f, go, _, answer = room
    _, v = go()
    answer["supported"] = ok
    core.edit_lines(db, f, v["id"], [{"id": 2, "te": "kotta maata"}])
    film, v2 = go()
    line = json.loads((core.DATA / v2["path"]).read_text())["lines"][1]
    assert film["status"] == "script_wait" and v2["number"] == 2
    assert (line["te"], line["sources"]) == (("kotta maata", [5]) if ok else ("maata 1", [1]))
    assert ("put back" in v2["change_plan"]) != ok


def test_an_approved_script_waits_for_the_picture_engine(room):
    db, f, go, *_ = room
    _, v = go()
    assert core.decide(db, f, v["id"], "approve")["status"] == "producing"


def test_a_series_knows_its_plan_and_the_episode_before(room):
    db, _, go, seen, _ = room
    with db.tx() as c:
        c.execute("INSERT INTO shows(id,name,format) VALUES('kohinoor','Kohinoor','explainers')")
        for d, n in (("2026-12-25", "One"), ("2026-12-26", "Two")):
            i = core.new_film(c, kind="film", show="kohinoor", title=n, due=d)
            core.start_round(c, i, "writing", story.WRITING, new_round=False)
    go()
    one, two = ([p for _, p, _ in seen if f"Today's film: {n}\n" in p] for n in ("One", "Two"))
    assert len(one) == len(two) == 4 and all("The turban" in p for p in one + two)
    assert not any("The episode before" in p for p in one) and all("The episode before" in p for p in two)
