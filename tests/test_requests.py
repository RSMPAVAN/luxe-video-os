"""Details can change at any time, and only what they touch is made again."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import small
from luxe import core, server
from luxe.wings import requests

DAY = (date.today() + timedelta(days=40)).isoformat()


def steps(s, i):
    return [x["name"] for x in s.db.all("SELECT name FROM steps WHERE film_id=? AND round=? ORDER BY id", i, s.film(i)["round"])]


def look(s, i, **d):
    with s.db.tx() as c:
        p = requests.plan(c, core.film(c, i), d)
    return p


def test_a_date_only_moves_the_calendar(studio):
    with studio.db.tx() as c:
        row = c.execute("INSERT INTO calendar_rows(date,show,languages,platforms) VALUES('2027-01-15','grey','Telugu','YouTube')").lastrowid
    i = small.written(studio, row=row)
    p = requests.change(studio.db, i, {"date": DAY})
    assert p["restarts_from"] == "none" and not p["again"] and studio.status(i) == "script_wait"
    assert studio.film(i)["due"] == DAY and studio.db.one("SELECT date FROM calendar_rows")["date"] == DAY


@pytest.mark.parametrize("change,start,status,first", [({"picture_notes": "more light"}, "pictures", "producing", "voice"), ({"mood": "calm"}, "script", "writing", "script"),
                                                       ({"topic": "Elephants"}, "research", "writing", "research"), ({"mood": "calm", "topic": "Rain", "date": DAY}, "research", "writing", "research")])
def test_a_finished_film_restarts_from_the_first_step_it_touches(studio, change, start, status, first):
    i = small.ready(studio)
    n = len(studio.db.all("SELECT * FROM versions"))
    p = look(studio, i, **change)
    assert p["restarts_from"] == start and p["again"] and p["needs_script_approval"] == (status == "writing")
    with pytest.raises(core.Refused, match="Confirm"):
        requests.change(studio.db, i, change)
    assert studio.status(i) == "in_reserve"
    requests.change(studio.db, i, change, confirm=start)
    assert studio.status(i) == status and steps(studio, i)[0] == first and len(studio.db.all("SELECT * FROM versions")) == n
    assert bool(studio.db.one("SELECT 1 FROM comments WHERE status='open'")) == (start != "research")


def test_new_words_need_a_new_script_yes(studio):
    i = small.ready(studio)
    requests.change(studio.db, i, {"never_say": "kukka"}, confirm="script")
    with studio.db.tx() as c:
        core.script_ready(c, i, small.script())
    assert studio.status(i) == "script_wait"
    with pytest.raises(Exception, match="not approved"), studio.db.tx() as c:
        c.execute("UPDATE films SET status='producing' WHERE id=?", (i,))


def test_work_that_has_not_started_simply_uses_the_new_details(studio):
    i = studio.begin()
    p = requests.change(studio.db, i, {"notes": "short", "must_say": ["rain"]})
    assert p["restarts_from"] == "none" and studio.film(i)["round"] == 1 and "rain" in requests.brief(studio.db, i)
    j = small.written(studio)
    assert look(studio, j, picture_notes="dark")["restarts_from"] == "none"


def test_an_old_step_never_runs_after_a_restart(studio):
    i = studio.begin()
    r = studio.runner()
    assert r.tick("agent") and r.tick("agent") and studio.status(i) == "script_wait"
    studio.yes(i, "script")
    requests.change(studio.db, i, {"topic": "Rain"}, confirm="research")
    assert {x["status"] for x in studio.db.all("SELECT status FROM steps WHERE film_id=? AND round=2", i)} == {"failed"}
    studio.drain(r)
    assert studio.status(i) == "script_wait" and studio.ver(i, "script")["number"] == 2


def test_what_he_saw_must_still_be_true(studio):
    i = small.written(studio)
    with pytest.raises(core.Refused, match="moved on"):
        requests.change(studio.db, i, {"mood": "calm"}, confirm="pictures")


@pytest.mark.parametrize("bad", [{"colour": "x"}, {"date": "2020-01-01"}, {"date": "soon"}, {"language": "en"}, {"length": "long"}, {"show": "nothing"}, {"title": ""}, {"mood": ""}])
def test_bad_details_are_refused(studio, bad):
    i = small.written(studio)
    with pytest.raises(core.Refused):
        requests.change(studio.db, i, bad)


def test_posted_films_and_news_do_not_change(studio):
    i = small.ready(studio)
    core.mark_released(studio.db, i)
    with pytest.raises(core.Refused, match="posted"):
        requests.change(studio.db, i, {"title": "Other"})
    with studio.db.tx() as c:
        n = core.new_film(c, kind="bulletin", show="grey", title="N")
    with pytest.raises(core.Refused, match="News"):
        requests.change(studio.db, n, {"title": "Other"})


def test_the_page_and_the_history(studio):
    i, w = small.written(studio), TestClient(server.create(studio.db, background=False))
    assert requests.details(studio.db, i) == {}
    assert w.post(f"/api/request/{i}/check", json={"details": {"mood": "funny"}}).json()["restarts_from"] == "script"
    assert w.post(f"/api/request/{i}", json={"details": {"title": "New name"}}).status_code == 200
    d = w.get(f"/api/request/{i}").json()
    assert d["can_change"] and d["film"]["title"] == "New name" and d["history"][0]["changed"] == ["title"] and {x["id"] for x in d["fields"]} == set(requests.RULES)
    with pytest.raises(Exception, match="cannot be changed"), studio.db.tx() as c:
        c.execute("DELETE FROM request_changes")


def test_whole_words():
    assert requests.says("a part of it", "part") and not requests.says("a part of it", "art") and requests.says("తంజావూరులో", "తంజావూరు") and not requests.says("వానపాము", "పాము")


def test_linked_parts_keep_their_topic_and_order(studio):
    with studio.db.tx() as c:
        c.execute("INSERT OR IGNORE INTO shows(id,name,format) VALUES('explainers','Explainers','greybox')")
    i = small.written(studio, show="explainers")
    c = studio.db.connect()
    for t in [r["name"] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='stories'")]:
        c.execute(f"DROP TRIGGER {t}")                        # the rules of the memory are tested in its own file
    c.execute("INSERT INTO stories(show,episode,date,topic,part,film_id,at) VALUES('explainers',1,'2027-01-15','Sachet',1,?,0)", (i,))
    c.execute("INSERT INTO stories(show,episode,date,topic,part,at) VALUES('explainers',2,'2027-01-17','Sachet',2,0)")
    c.close()
    with pytest.raises(core.Refused, match="linked"):
        requests.change(studio.db, i, {"topic": "Rain"}, confirm="research")
    with pytest.raises(core.Refused, match="order"):
        requests.change(studio.db, i, {"date": "2027-01-18"})
    assert requests.change(studio.db, i, {"date": "2027-01-16"})["restarts_from"] == "none"
