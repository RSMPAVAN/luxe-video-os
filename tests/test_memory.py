"""No story twice, no type, lead or area two days in a row, and the same rules inside the database."""
import sqlite3

import pytest

from luxe import core
from luxe.wings import memory, requests


@pytest.fixture
def mem(studio):
    db = studio.db
    with db.tx() as c:
        c.executemany("INSERT OR IGNORE INTO shows(id,name,format) VALUES(?,?,?)", [("animals", "Animal Stories", "animals"), ("potta_man", "POTTA MAN", "potta_man"), ("explainers", "Explainers", "explainers")])
        memory.fill(c)

    def film(show, due, save=None, title="T"):
        with db.tx() as c:
            i = core.new_film(c, kind="film", show=show, title=title, due=due)
            if save:
                memory.save(c, i, show, save)
        return i
    return db, film


SLIPPER = {"type": "Daily chaos", "lead": "Cow", "problem": "The slipper of the house owner is missing", "twist": "The buffalo was sleeping on it", "ending": "He yawns"}
CASE = {"area": "Education", "problem": "An uncle asks a boy for his marks", "punchline": "He asks the uncle for his own mark sheet", "ending": "The boy smiles"}


def test_the_owners_first_episodes_are_in_the_memory(mem):
    db, _ = mem
    assert [x["title"] for x in reversed(memory.used(db, "animals"))] == ["The dung incident", "Night security", "Who drank the milk?", "The mud pond", "Power cut"]
    assert [x["title"] for x in reversed(memory.used(db, "potta_man"))][0] == "When will your potta reduce?" and len(memory.used(db, "explainers")) == 8
    with db.tx() as c:
        memory.fill(c)
    assert len(memory.used(db, "animals")) == 5
    assert "already used" in memory.problem(db, "animals", {"problem": "The cat fell in the mud pond of the buffalo"}, "2027-02-01")


def test_a_repeated_problem_or_twist_is_refused_in_other_words_too(mem):
    db, film = mem
    film("animals", "2027-02-01", SLIPPER)
    for k, v in (("problem", "The house owner's slippers are missing!"), ("twist", "It was the buffalo, sleeping on it")):
        assert "already used in episode 6" in memory.problem(db, "animals", {k: v}, "2027-02-10")
    assert memory.problem(db, "animals", {"problem": "A kite is stuck on the horns", "twist": "The wind takes all of them"}, "2027-02-10") == ""
    assert memory.problem(db, "animals", {"problem": "The dog cannot find the milk"}, "2027-02-10") == ""


def test_potta_man_never_repeats_situation_punchline_or_ending(mem):
    db, film = mem
    film("potta_man", "2027-02-01", CASE)
    for k, v in (("problem", "Uncle asks the boy about marks"), ("punchline", "He asks uncle for his own mark sheet"), ("ending", "The boy smiles")):
        assert "already used" in memory.problem(db, "potta_man", {"area": "Education", k: v}, "2027-02-10"), k
    assert memory.problem(db, "potta_man", {**CASE, "problem": "Someone jumps the queue at the bank", "punchline": "He sells him a ticket to his own hurry", "ending": "Everyone moves one step"}, "2027-02-10") == ""


@pytest.mark.parametrize("show,first,again", [
    ("animals", SLIPPER, {"type": "Daily chaos", "lead": "Dog"}), ("animals", SLIPPER, {"type": "Babies", "lead": "Cow"}), ("potta_man", CASE, {"area": "Education"})])
def test_not_two_days_in_a_row(mem, show, first, again):
    db, film = mem
    i = film(show, "2027-02-01", first)
    for day in ("2027-01-31", "2027-02-02"):
        assert "two days in a row" in memory.problem(db, show, again, day)
    assert memory.problem(db, show, again, "2027-02-03") == ""
    with db.tx() as c:
        core.set_status(c, i, "rejected")
    assert memory.problem(db, show, again, "2027-02-02") == "", "a rejected film leaves its day free"


def test_the_database_itself_refuses(mem):
    db, film = mem
    film("animals", "2027-02-01", SLIPPER)
    for x, says in (({"date": "2027-02-02", "type": "Daily chaos"}, "two days in a row"), ({"date": "2027-02-20", "problem_key": memory.key(SLIPPER["problem"])}, "already used")):
        with pytest.raises(sqlite3.IntegrityError, match=says), db.tx() as c:
            memory.add(c, "animals", **x)
    with pytest.raises(sqlite3.IntegrityError, match="only after episode 10"), db.tx() as c:
        memory.add(c, "potta_man", area="Serious topics")
    with db.tx() as c:
        memory.add(c, "explainers", date="2027-02-01", area="Food")
    with pytest.raises(sqlite3.IntegrityError, match="is the test"), db.tx() as c:
        memory.add(c, "explainers", date="2027-02-05", area="Social")


def test_a_repeat_is_not_saved_and_a_new_version_of_the_same_film_is(mem):
    db, film = mem
    i = film("animals", "2027-02-01", SLIPPER)
    with pytest.raises(core.Refused, match="already used"):
        film("animals", "2027-02-10", {**SLIPPER, "type": "Babies"})
    with db.tx() as c:
        memory.save(c, i, "animals", {**SLIPPER, "ending": "He burps"})
    mine = [x for x in memory.used(db, "animals") if x["film_id"] == i]
    assert len(mine) == 1 and mine[0]["ending"] == "He burps" and mine[0]["episode"] == 6


def test_unknown_types_and_early_serious_topics_are_refused(mem):
    db, _ = mem
    assert "not one of the types" in memory.problem(db, "animals", {"type": "Space travel"}, "2027-02-01")
    assert "only after episode 10" in memory.problem(db, "potta_man", {"area": "Serious topics"}, "2027-02-01")


def test_dung_jokes_stay_rare(mem):
    db, _ = mem
    assert "about 1 in 10" in memory.problem(db, "animals", {"problem": "A dung cake dries on the wall of the neighbour"}, "2027-02-01")
    with db.tx() as c:
        for n in range(6, 11):
            memory.add(c, "animals", episode=n)
    assert memory.problem(db, "animals", {"problem": "A dung cake dries on the wall of the neighbour"}, "2027-02-01") == ""


def test_the_writer_gets_the_used_list_and_other_shows_have_no_such_rules(mem):
    db, film = mem
    film("animals", "2027-02-01", SLIPPER)
    i = film("animals", "2027-02-10")
    text = memory.brief(db, db.one("SELECT * FROM films WHERE id=?", i))
    assert "The slipper of the house owner is missing" in text and "Night security" in text and "Choose the type from" in text
    assert memory.problem(db, "grey", SLIPPER, "2027-02-01") == "" and memory.used(db, "grey") == []


def _explainers(db, *formats):
    with db.tx() as c:
        for n, k in enumerate(formats, 25):
            memory.add(c, "explainers", episode=n, format=k)


def test_one_of_the_last_five_formats_is_refused(mem):
    db, _ = mem
    _explainers(db, "ranking", "pov", "case_study", "question", "experiment", "wrong_right")
    say = lambda k: memory.problem(db, "explainers", {"format": k}, "2027-03-01")
    assert all("last 5 explainers" in say(k) for k in ("pov", "case_study", "question", "experiment", "wrong_right"))
    assert say("ranking") == "" and "not one of the formats" in say("hot_take") and "needs a real comment" in say("comment_reply")


def test_the_owner_chooses_the_format_and_a_comment_reply_needs_a_comment(mem):
    db, film = mem
    i = film("explainers", None)
    q = lambda s, a: db.all(s, *a)
    with db.tx() as c:
        requests.put(c, i, {"format": "comment_reply"})
    assert "needs a real comment" in memory.format_of(q, i)[1]
    with db.tx() as c:
        requests.put(c, i, {"format": "comment_reply", "comment": "Why is it one rupee?"})
    assert memory.format_of(q, i) == ("comment_reply", "")
    assert "Why is it one rupee?" in memory.brief(db, db.one("SELECT * FROM films WHERE id=?", i))
    assert "not pov" in memory.problem(db, "explainers", {"format": "pov"}, "", i)
    with db.tx() as c:
        memory.save(c, i, "explainers", {"title": "A reply", "format": "comment_reply"})
    mine = db.all("SELECT part,format FROM stories WHERE title='A reply' ORDER BY part")
    assert mine == [{"part": n, "format": "comment_reply"} for n in (1, 2, 3)], "his own topic gets three episodes too"
