"""Every film again after 10 days, without end, except news. Nothing is posted without his click."""
import sqlite3
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import small
from luxe import config, core, ff, server
from luxe.wings import brand, encounter, movies, postpack, rerelease

day = lambda n, at=None: ((at or date.today()) + timedelta(days=n)).isoformat()
row = lambda s: s.db.one("SELECT * FROM rereleases ORDER BY number DESC LIMIT 1")


@pytest.fixture
def out(studio, monkeypatch):
    """A film he posted today."""
    seen = small.answers(monkeypatch)
    i = small.ready(studio)
    core.mark_released(studio.db, i)
    return studio, i, seen


def go(s, days=10):
    assert rerelease.one(s.db, date.today() + timedelta(days=days))
    return row(s)


def test_the_next_date_is_ten_days_after_posting(out):
    s, i, _ = out
    x = row(s)
    assert (x["film_id"], x["number"], x["day"], x["state"]) == (i, 1, day(10), "planned") and not rerelease.one(s.db)


def test_it_goes_on_without_end_with_a_new_hook_each_time(out):
    s, i, seen = out
    hooks = []
    for n in range(1, 6):
        x = go(s, 10 * n)
        assert x["state"] == "ready" and x["number"] == n, x["why"]
        hooks.append(x["hook"])
        at = datetime.now() + timedelta(days=10 * n)
        rerelease.posted(s.db, x["id"], at.timestamp())
        assert row(s)["day"] == day(10, at.date())
    assert hooks == [1, 2, 3, 4, 5] and sum("Openings already used" in p for p in seen) == 3
    assert s.db.one("SELECT COUNT(*) n FROM versions WHERE film_id=?", i)["n"] == 2 and s.status(i) == "released"


def test_only_the_opening_and_the_post_change(out):
    s, i, _ = out
    x = go(s)
    a, b = ff.info(config.DATA / s.ver(i, "final")["path"]), ff.info(config.DATA / x["file"])
    assert 1.5 < b["seconds"] - a["seconds"] < 4.2 and b["sound"] and (a["w"], a["h"]) == (b["w"], b["h"])
    assert postpack.view(s.db, i, 1)["state"] == "ready"


def test_ready_is_not_posted(out):
    s, _, _ = out
    x = go(s)
    assert rerelease.waiting(s.db)[0]["what"].startswith("Ready") and x["posted_at"] is None
    with pytest.raises(sqlite3.IntegrityError), s.db.tx() as c:
        c.execute("UPDATE rereleases SET state='planned', file=NULL")
        c.execute("UPDATE rereleases SET state='posted'")


@pytest.mark.parametrize("kind,fmt", [("post", "news"), ("bulletin", "news"), ("film", "news"), ("film", "news_bulletin")])
def test_news_is_never_released_again(studio, kind, fmt):
    with studio.db.tx() as c:
        c.execute("INSERT INTO shows(id,name,format) VALUES('desk','Desk',?)", (fmt,))
        i = core.new_film(c, kind=kind, show="desk", title="Rain")
        rerelease.released(c, i, 0)
    assert not studio.db.all("SELECT * FROM rereleases")
    with pytest.raises(sqlite3.IntegrityError, match="news"), studio.db.tx() as c:
        c.execute("INSERT INTO rereleases(film_id,number,day,at) VALUES(?,1,'2027-01-01',0)", (i,))


def test_a_film_that_is_not_out_has_no_rerelease(studio):
    i = small.written(studio)
    with pytest.raises(sqlite3.IntegrityError, match="posted film"), studio.db.tx() as c:
        c.execute("INSERT INTO rereleases(film_id,number,day,at) VALUES(?,1,'2027-01-01',0)", (i,))


@pytest.mark.parametrize("fmt,wing", [("podcasts", encounter), ("brand", brand)])
def test_guest_permission_and_brand_consent(studio, monkeypatch, fmt, wing):
    """The wings' own database rules are tested in their files. Here: their no always stops the re-release, before and after it was made."""
    small.answers(monkeypatch)
    i, say = small.ready(studio), [""]
    monkeypatch.setattr(core, "blocked_by", lambda db, f, what: say[0] if what == "rerelease" else "")
    core.mark_released(studio.db, i)
    say[0] = "The brand has not agreed."
    x = go(studio)
    assert x["state"] == "stopped" and x["why"] == say[0] and not x["file"]
    say[0] = ""
    rerelease.again(studio.db, x["id"])
    x = go(studio)
    assert x["state"] == "ready"
    say[0] = "The permission ended."
    with pytest.raises(core.Refused, match="ended"):
        rerelease.posted(studio.db, x["id"])
    assert row(studio)["state"] == "stopped" and row(studio)["number"] == 1


def test_a_stale_movie_line_is_taken_out(studio, monkeypatch):
    small.answers(monkeypatch)
    lines = [*small.LINES[:2], "The film is releasing this Friday", *small.LINES[2:]]
    i = small.ready(studio, show="reviews", fmt="movie_reviews", lines=lines, seconds=12)
    core.mark_released(studio.db, i)
    x = go(studio)
    assert x["state"] == "ready" and "this Friday" in x["taken_out"]
    assert ff.info(config.DATA / x["file"])["seconds"] < 12 - 2 + 4.1


@pytest.mark.parametrize("lines", [["Releasing this Friday", *small.LINES], [*small.LINES, "Releasing this Friday"], [small.LINES[0], "Coming soon", "Releasing this Friday", *small.LINES[1:]]])
def test_stale_lines_that_cannot_be_cut_stop_it(studio, monkeypatch, lines):
    small.answers(monkeypatch)
    i = small.ready(studio, show="reviews", fmt="movie_reviews", lines=lines)
    core.mark_released(studio.db, i)
    x = go(studio)
    assert x["state"] == "stopped" and "no longer true" in x["why"]


def test_stale_words_in_the_new_post_stop_it(studio, monkeypatch):
    small.answers(monkeypatch, texts={**small.TEXTS, "facebook": "Releasing this Friday"})
    i = small.ready(studio, show="reviews", fmt="movie_reviews")
    core.mark_released(studio.db, i)
    assert go(studio)["state"] == "stopped" and movies.stale("releasing this Friday")


def test_no_daily_limit(studio, monkeypatch):
    small.answers(monkeypatch)
    for n in range(4):
        core.mark_released(studio.db, small.ready(studio, title=f"Film {n}"))
    while rerelease.one(studio.db, date.today() + timedelta(days=10)):
        pass
    assert studio.db.one("SELECT COUNT(*) n FROM rereleases WHERE state='ready' AND day=?", day(10))["n"] == 4


def test_the_calendar_shows_first_and_later_dates_honestly(out):
    s, i, _ = out
    w = TestClient(server.create(s.db, background=False))
    r = w.get("/api/releases", params={"start": day(0), "end": day(35)}).json()
    assert [(d["date"], d["items"][0]["type"], d["items"][0]["state"]) for d in r["days"]] == [(day(0), "first", "posted"), (day(10), "again", "planned"), (day(20), "again", "later"), (day(30), "again", "later")]
    assert w.get("/api/releases", params={"start": "x", "end": "y"}).status_code == 400
    x = go(s)
    d = w.post(f"/api/releases/{x['id']}", json={"action": "posted"}).json()
    assert d["state"] == "posted" and row(s)["number"] == 2
    assert w.post(f"/api/releases/{x['id']}", json={"action": "posted"}).status_code == 400


def test_he_can_stop_one(out):
    s, _, _ = out
    rerelease.stop(s.db, row(s)["id"])
    assert row(s)["state"] == "stopped" and not rerelease.waiting(s.db)


def test_films_posted_earlier_join_the_calendar_once(studio, monkeypatch):
    small.answers(monkeypatch)
    i = small.ready(studio)
    with studio.db.tx() as c:
        core.set_status(c, i, "released")
    rerelease.tick(studio.db)
    rerelease.tick(studio.db)
    assert studio.db.one("SELECT COUNT(*) n, MIN(day) d FROM rereleases") == {"n": 1, "d": day(10)}
