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
        # about 50 seconds, in the five parts of the show, and clear without sound
        lines = [dict(LINE, te=f"maata {i}", action="the cat looks up", scene=min(i + 1, 5)) for i in range(8)] + [dict(LINE, te="", te_script="", en="", seconds=7, action="they stare", scene=5)] * 6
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
    assert "village storyteller" in seen[1][1] and "Screenplay writer" in seen[2][1] and "Quality checker" in seen[3][1], "the owner's personas work in their steps"
    assert "old Telugu house" in seen[0][1]


def test_comments_change_the_script_without_new_research(room):
    db, f, go, seen, _ = room
    _, v = go()
    core.decide(db, f, v["id"], "rework", [{"t": None, "text": "make the cat colder"}])
    n = len(seen)
    film, v2 = go()
    assert film["status"] == "script_wait" and v2["number"] == 2 and len(seen) == n + 2 and "make the cat colder" in seen[n][1]


def _script(n=10, **k):
    """A script that passes every rule of the animal show."""
    lines = [dict(LINE, te="maata okati", action="the dog runs", scene=1 + i * 5 // n, seconds=0) for i in range(n)] + [dict(LINE, te="", te_script="", en="", seconds=6, action="they stare", scene=5)] * 6
    hooks = [{"te": t, "te_script": t, "en": "x", "why": "y"} for t in ("Maata, okati!", "b", "c")]
    return {"title": "T", "hooks": hooks, "best_hook": 0, "story": {}, "lines": json.loads(json.dumps(lines)), **k}


def test_a_good_animal_script_has_no_faults():
    assert story.script_faults({"format": "animals"}, _script()) == []


@pytest.mark.parametrize("change,says", [
    (lambda s: s["lines"][0].update(te="veredi"), "open with the best hook"),
    (lambda s: s["hooks"].pop(), "three hooks"),
    (lambda s: s["lines"][3].update(action=""), "clear without sound"),
    (lambda s: s["lines"][2].update(te=""), "both te and te_script"),
    (lambda s: s["lines"][-1].update(seconds=0), "length in seconds"),
    (lambda s: [x.update(scene=1) for x in s["lines"]], "scene must go from 1 to 5"),
    (lambda s: [x.update(seconds=30) for x in s["lines"][-6:]], "This show takes 45 to 60"),
    (lambda s: [x.update(te="maata okati " * 6) for x in s["lines"][:10]], "Telugu words. This show has 0 to 75")])
def test_the_show_rules_are_read_by_code(change, says):
    s = _script()
    change(s)
    assert any(says in x for x in story.script_faults({"format": "animals"}, s))


def test_potta_man_never_speaks_of_caste_religion_quota_or_parties():
    s = _script()
    assert not any("Remove" in x for x in story.script_faults({"format": "potta_man"}, s))
    s["lines"][4]["en"] = "Which caste are you?"
    s["lines"][5]["te_script"] = "కోటా ఉందా?"
    assert any("Remove: caste, కోటా" in x for x in story.script_faults({"format": "potta_man"}, s))


def test_an_explainer_opens_and_closes_on_its_object():
    s = _script(story={"lead": "₹1 sachet"})
    assert any("opens and closes" in x for x in story.script_faults({"format": "explainers"}, s))
    for i in (0, -1):
        s["lines"][i] = dict(s["lines"][i], picture="Sachets hang in a small shop")
    assert not any("opens and closes" in x for x in story.script_faults({"format": "explainers"}, s))


def test_an_experiment_says_that_it_is_a_simulation():
    s = _script(story={"lead": "sachet", "format": "experiment"})
    assert any("simulation" in x for x in story.script_faults({"format": "explainers"}, s))
    s["lines"][2].update(te="Idi oka simulation", en="This is a simulation")
    assert not any("simulation" in x for x in story.script_faults({"format": "explainers"}, s))


def test_explainer_episodes_are_joined_by_hooks():
    s = _script()
    s["lines"][9].update(te="Kani vaadu evaru?")
    assert story.part_faults({**s, "next_hook": "Kani vaadu evaru"}, 1, 3) == []
    assert "hook for episode 3" in story.part_faults({**s, "next_hook": ""}, 2, 3)[0]
    assert "hook for episode 2" in story.part_faults({**s, "next_hook": "maata okati"}, 1, 3)[0]
    assert story.part_faults({**s, "next_hook": ""}, 3, 3) == [] and "must be empty" in story.part_faults({**s, "next_hook": "Kani"}, 3, 3)[0]
    s["hooks"][0]["te"] = ""
    assert "start with a spoken hook" in story.part_faults({**s, "next_hook": ""}, 3, 3)[0]


def test_shows_without_settings_are_left_alone():
    s = _script()
    s["lines"] = [dict(LINE)]
    del s["hooks"]
    assert story.script_faults({"format": "greybox"}, s) == []


def test_a_faulty_script_is_repaired_once_and_then_refused(studio, monkeypatch):
    bad, asked, answers = _script(), [], []
    bad["lines"][3]["action"] = ""
    monkeypatch.setattr(claude, "run", lambda p, **k: (asked.append(p), claude.Reply(ok=True, data=json.loads(json.dumps(answers.pop(0))), tokens=5))[1])
    f = {"id": 1, "format": "animals", "show": "farm", "due": None}
    answers[:] = [bad, _script()]
    r = story._written(studio.db, f, "write", story.SCRIPT)
    assert r.ok and r.tokens == 10 and "Line 4 needs its action" in asked[1]
    answers[:] = [bad, bad]
    r = story._written(studio.db, f, "write", story.SCRIPT)
    assert not r.ok and r.data is None and "Line 4 needs its action" in r.error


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


def test_a_series_knows_its_plan_and_the_episode_before(room, monkeypatch):
    monkeypatch.setattr(story, "script_faults", lambda f, s: [])     # the pretended script is an animal one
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


def test_a_wing_adds_its_own_words_to_the_brief(room, monkeypatch):
    db, f, go, seen, _ = room
    monkeypatch.setattr(story, "brief", lambda db, f: "THE WING SAYS THIS", raising=False)
    go()
    assert all("THE WING SAYS THIS" in p for _, p, _ in seen)


def test_the_owners_comments_reach_the_writer_of_the_next_film(room):
    db, f, go, seen, _ = room
    _, v = go()
    core.decide(db, f, v["id"], "reject", [{"t": None, "text": "The dog talks too much"}], "Too loud")
    with db.tx() as c:
        i = core.new_film(c, kind="film", show="farm", title="Next one")
        core.start_round(c, i, "writing", story.WRITING, new_round=False)
    n = len(seen)
    go()
    assert len(seen) == n + 4 and all("The dog talks too much" in p and "Too loud" in p for _, p, _ in seen[n:])


def test_only_the_sunday_special_may_be_longer():
    s = {"lines": [{"te": "oka " * 14, "te_script": "ఒక " * 14, "en": "x", "picture": "x", "action": "x", "seconds": 0} for _ in range(18)]}
    assert "60 to 180 seconds" in story.length({"format": "movie_reviews", "mode": "sunday"}) and "30 to 60 seconds" in story.length({"format": "movie_reviews", "mode": "public"})
    long = lambda mode: [x for x in story.script_faults({"format": "movie_reviews", "mode": mode}, s) if "This show" in x]
    assert long("mine") and not long("sunday")
