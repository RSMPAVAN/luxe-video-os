"""The three kinds of trouble: it waits, it changes something, or it asks. Never the same try twice."""
import errno
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from luxe import claude, core, packs, pace, server, story, trouble
from luxe.claude import run                                  # the real one: the fixture puts a fake in its place
from luxe.db import DB


@pytest.fixture
def made(studio, monkeypatch):
    """A film whose script is approved. `box["do"]` is what its first work step does."""
    s, box = studio, {"do": None, "seen": []}
    i, r = s.begin(), s.runner()
    s.drain(r)
    s.yes(i, "script")
    real = packs.work

    def work(db, f, x):
        box["seen"].append((x["name"], x["variant"]))
        if box["do"] and (e := box["do"](x)):
            raise e
        return real(db, f, x)
    monkeypatch.setattr(packs, "work", work)
    first = s.db.one("SELECT name FROM steps WHERE film_id=? AND kind='work' AND status='queued' ORDER BY id", i)["name"]
    return s, i, r, box, first


step = lambda s, i, n: s.db.one("SELECT * FROM steps WHERE film_id=? AND name=? ORDER BY round DESC", i, n)
of = lambda s, i: trouble.of(s.db, s.film(i))


def test_a_wait_costs_no_try_grows_and_is_told_after_twelve_hours(made):
    s, i, r, box, n = made
    box["do"] = lambda x: trouble.Later(900, "No card is free.", what="colab")
    pauses, start = [], s.t
    while s.t - start < 12 * 3600:
        assert r.tick("work")
        x = step(s, i, n)
        assert (x["status"], x["tries"]) == ("queued", 0) and not r.tick("work")
        t = of(s, i)
        assert (t["class"], t["stopped"], t["can_try_again"], t["reason"], t["next_try_at"], t["told"]) == ("wait", False, False, "No card is free.", x["wait_until"], False)
        pauses.append(x["wait_until"] - s.t)
        s.t = x["wait_until"]
    assert pauses[:4] == [900, 1800, 3600, 3600]
    r.tick("work")
    assert of(s, i)["told"] and s.status(i) == "producing" and of(s, i)["waiting_since"] == start
    s.t += 3600
    r.tick("work")
    assert len(s.db.all("SELECT 1 FROM events WHERE film_id=? AND what LIKE 'still waiting%'", i)) == 1, "he is told once"
    box["do"], s.t = None, s.t + 3600
    s.drain(r)
    assert s.status(i) == "final_wait" and of(s, i) is None


def test_a_planned_wait_does_not_grow():
    assert [trouble.pause(trouble.Later(1800, "x", grow=False), n) for n in (0, 5)] == [1800, 1800] and trouble.pause(trouble.Later(7200, "x"), 3) == 7200


def test_a_fault_that_can_be_mended_gets_three_different_tries_and_new_ones_after_try_again(made):
    s, i, r, box, n = made
    box["do"] = lambda x: trouble.Fixable("The plait is loose.")
    s.drain(r)
    t = of(s, i)
    assert box["seen"] == [(n, 0), (n, 1), (n, 2)] and s.status(i) == "blocked" and (t["class"], t["can_try_again"], t["step"]) == ("fix", True, n)
    assert "The plait is loose." in t["reason"] and "failed three times" not in t["reason"]
    core.try_again(s.db, i)
    assert s.status(i) == "producing" and of(s, i) is None
    box["do"] = lambda x: trouble.Fixable("Still loose.") if x["name"] == n and x["variant"] < 4 else None
    s.drain(r)
    assert [v for m, v in box["seen"] if m == n] == [0, 1, 2, 3, 4] and s.status(i) == "final_wait"


@pytest.mark.parametrize("fault,reason,question", [
    (trouble.Ask("The key is missing.", "Put it back."), "The key is missing.", "Put it back."), (core.Refused("Over the cost limit."), "Over the cost limit.", trouble.AGAIN),
    (RuntimeError("A file of the brand is not the one they sent"), "A file of the brand is not the one they sent", trouble.AGAIN),
    (KeyError("words"), "Something in the program does not work. The details are saved.", "This has to be repaired first. Then press Try again."),
    (OSError(errno.ENOSPC, "x"), "The disk of the Mac is full.", "Make some room on the disk, then press Try again.")])
def test_what_no_try_can_help_stops_at_once_with_one_question(made, fault, reason, question):
    s, i, r, box, n = made
    box["do"] = lambda x: fault
    s.drain(r)
    t = of(s, i)
    assert box["seen"] == [(n, 0)] and s.status(i) == "blocked" and (t["class"], t["reason"], t["question"], t["can_try_again"]) == ("owner", reason, question, True)
    assert step(s, i, n)["error"], "the real text is kept for the repair"


def killed(code):
    from luxe import ff
    return ff.Broken("ffmpeg: x", code)


@pytest.mark.parametrize("fault,kind", [(ConnectionResetError("x"), "wait"), (TimeoutError("x"), "wait"), (sqlite3.OperationalError("database is locked"), "wait"), (killed(137), "wait"), (killed(-9), "wait"),
                                        (killed(1), "owner"), (sqlite3.OperationalError("no such table"), "owner"), (claude.TooLong("x"), "owner")])
def test_unknown_faults_are_sorted(fault, kind):
    assert trouble.sort(fault).kind == kind


def test_an_agent_is_told_what_was_wrong(studio, monkeypatch):
    got = []
    monkeypatch.setattr(claude, "_run", lambda prompt, *a: got.append(prompt) or claude.Reply(error="Line 3 has no source"))
    monkeypatch.setattr(packs, "agent", lambda db, f, s: run("Write."))
    i = studio.begin()
    studio.drain(studio.runner())
    assert len(got) == 3 and "last try" not in got[0] and all("Line 3 has no source" in p for p in got[1:]) and studio.status(i) == "blocked"
    run("Other work.")
    assert "last try" not in got[-1]


def test_a_task_that_does_not_fit_is_not_asked_three_times(studio, monkeypatch):
    n = []
    monkeypatch.setattr(packs, "agent", lambda db, f, s: n.append(1) or claude.Reply(error="too long for Claude", owner=True))
    i = studio.begin()
    studio.drain(studio.runner())
    assert len(n) == 1 and of(studio, i)["class"] == "owner"


def test_a_stop_of_the_app_costs_no_try_but_not_for_ever(made):
    s, i, r, box, n = made
    for k in range(1, trouble.CUTS + 1):
        with s.db.tx() as c:
            c.execute("UPDATE steps SET status='running', tries=tries+1 WHERE film_id=? AND name=?", (i, n))
        r = s.runner()
        x = step(s, i, n)
        assert (x["status"], x["tries"]) == (("queued", 0) if k < trouble.CUTS else ("failed", 0))
    assert s.status(i) == "blocked" and "stopped 5 times" in of(s, i)["reason"]


def test_a_film_that_waits_for_a_paper_cannot_be_restarted(studio):
    i = studio.begin()
    with studio.db.tx() as c:
        core.set_status(c, i, "blocked", "The permission ended.")
    assert of(studio, i)["can_try_again"] is False
    with pytest.raises(core.Refused, match="permission ended"):
        core.try_again(studio.db, i)
    with studio.db.tx() as c:
        core.set_status(c, i, "writing")
    with pytest.raises(core.Refused, match="has not stopped"):
        core.try_again(studio.db, i)


def test_an_old_database_keeps_its_stopped_films(studio, tmp_path):
    i, j, k = studio.begin(), studio.begin(), studio.begin()
    with studio.db.tx() as c:
        for x, why in ((i, "looks failed three times. No good picture"), (j, "The permission ended."), (k, "Checks failed: length, properly animated")):
            c.execute("UPDATE films SET status='blocked', blocked_why=? WHERE id=?", (why, x))
        c.execute("UPDATE steps SET status='failed', tries=3 WHERE film_id=? AND name='research'", (i,))
        c.execute("ALTER TABLE films DROP COLUMN trouble")
        c.execute("ALTER TABLE steps DROP COLUMN trouble")
    studio.db = DB(studio.db.path)
    assert [of(studio, x)["can_try_again"] for x in (i, j, k)] == [True, False, False]
    core.try_again(studio.db, i)
    assert studio.status(i) == "writing" and json.loads(step(studio, i, "research")["trouble"])["used"] == 3
    DB(studio.db.path)                                        # opening it again changes nothing
    assert studio.status(i) == "writing"


def test_a_film_that_failed_a_check_is_made_again_from_the_right_step():
    a = trouble.checks(["properly animated", "wide film: every picture is wide"])
    assert (a["can_try_again"], a["redo"]) == (True, "pictures") and trouble.checks(["properly animated"])["redo"] == "motion"
    b = trouble.checks(["properly animated", "length"])
    assert not b["can_try_again"] and not b["redo"]


def test_the_screens_get_it(made):
    s, i, r, box, n = made
    box["do"] = lambda x: trouble.Fixable("The plait is loose.")
    s.drain(r)
    c = TestClient(server.create(s.db, background=False))
    t = c.get(f"/api/films/{i}").json()["item"]["trouble"]
    assert set(t) == {"class", "stopped", "reason", "question", "can_try_again", "next_try_at", "waiting_since", "told", "step"} and t["class"] == "fix"
    x = c.post(f"/api/films/{i}/try_again")
    assert x.status_code == 200 and x.json()["status"] == "producing" and x.json()["trouble"] is None
    assert c.post(f"/api/films/{i}/try_again").status_code == 400
    box["do"] = lambda x: trouble.Later(900, "No card is free.")
    r.tick("work")
    assert "No card is free" in c.get(f"/api/films/{i}/journey").json()["sentence"]


# ---------------------------------------------------------------------------------------------- how long a script takes
def said(n, te="ఆ రోజు మల్లి ఇంటికి వెళ్లింది", who="Narrator", seconds=0):
    return [{"speaker": who, "te": "aa roju malli intiki vellindi", "te_script": te, "seconds": seconds} for _ in range(n)]


def test_the_limit_follows_the_voice_of_the_show():
    ex, an = pace.look({"format": "explainers"}), pace.look({"format": "animals"})
    assert pace.speaking(said(1, who="Dog")[0], an) < pace.speaking(said(1, who="Buffalo")[0], an) < pace.speaking(said(1, who="Somebody new")[0], an) * 1.06
    assert not pace.too_long(said(12), ex)
    why = pace.too_long(said(40), ex)
    assert "Use at most" in why and int(why.split("at most ")[1].split()[0]) < 200


@pytest.mark.parametrize("name", ["explainers", "animals", "potta_man", "movie_reviews"])
def test_every_show_can_speak_as_many_words_as_its_writer_may_use(name):
    """The highest number of words, said by the show's own main voice, fits with five silent seconds."""
    k, p = pace.look({"format": name}), story.pack({"format": name})
    voice = next(iter(k["cast"].values()))
    per_word, n = 3.35, 14
    talk = p["words"][1] * per_word / pace.load("voice_pace")[voice]
    room = p["seconds"][1] - pace.LEAD - pace.TAIL - pace.ENDING - pace.GAP * n - 5
    assert talk <= room * k.get("fastest", pace.FASTEST), (talk / k.get("fastest", pace.FASTEST), room)


def test_the_english_version_only_asks_for_a_shorter_script(studio):
    """It has no script of its own, so none can be proposed for it."""
    i, r = studio.begin(), studio.runner()
    with studio.db.tx() as c:
        c.execute("INSERT INTO films(kind,show,title,language,due,status,since,parent_id) VALUES('film','grey','T en','en','2099-01-02','planned',0,?)", (i,))
        child = c.execute("SELECT MAX(id) FROM films").fetchone()[0]
        core.start_round(c, child, "writing", [["research", "agent", "Researcher"]], new_round=False)
        r._stop(c, dict(c.execute("SELECT * FROM steps WHERE film_id=? AND name='research'", (child,)).fetchone()), trouble.Ask("Too long.", "Make it shorter.", again=False, propose="shorter"))
    t = of(studio, child)
    assert (t["class"], t["question"], t["can_try_again"]) == ("owner", "Make it shorter.", False) and not studio.db.one("SELECT 1 x FROM steps WHERE name='shorten'")


def test_an_edit_that_no_voice_can_say_in_time_is_refused(studio, monkeypatch):
    monkeypatch.setattr(packs, "too_long", lambda f, script: "Use at most 80 Telugu words instead of 95." if any(len(x["te"].split()) > 20 for x in script["lines"]) else "")
    i = studio.begin()
    studio.drain(studio.runner())
    v = studio.ver(i, "script")
    with pytest.raises(core.Refused, match="at most 80"):
        core.edit_lines(studio.db, i, v["id"], [{"id": 1, "te": "maata " * 21}])
    assert studio.ver(i, "script")["id"] == v["id"]
    core.edit_lines(studio.db, i, v["id"], [{"id": 1, "te": "chinna maata"}])
    assert studio.ver(i, "script")["number"] == v["number"] + 1
