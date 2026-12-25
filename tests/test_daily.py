"""The weekly plan: enough stories, spread by the targets, never far ahead, and an old plan that can come back."""
import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from luxe import calendar, claude, core, server, story
from luxe.wings import daily, memory

D = lambda s: date.fromisoformat(s)
SHOWS = [("animals", "Animal Stories", "animals"), ("potta_man", "POTTA MAN", "potta_man"), ("explainers", "Explainers", "explainers"), ("kohinoor", "Kohinoor", "explainers"),
         ("movie_reviews", "Movie Reviews", "movie_reviews")]


@pytest.fixture
def plan(studio):
    db = studio.db
    with db.tx() as c:
        c.executemany("INSERT OR IGNORE INTO shows(id,name,format) VALUES(?,?,?)", SHOWS)
        memory.fill(c)
        c.execute("INSERT INTO daily_plan(id,first_day,started) VALUES(1,'2026-12-29',0)")

    def go(until, start="2026-12-29"):
        d = D(start)
        while d <= D(until):
            daily.plan_days(db, d)
            d += timedelta(1)
        return db.all("SELECT s.*, r.topic row_topic, r.notes FROM stories s JOIN calendar_rows r ON r.id=s.row_id ORDER BY s.date, s.show")
    return db, go


def _write(db, show, ep, status="script_wait", script=None):
    """Lets the film of an episode exist with a written script, and moves it on through the owner's own yes."""
    s = db.one("SELECT * FROM stories WHERE show=? AND episode=?", show, ep)
    with db.tx() as c:
        i = core.new_film(c, kind="film", show=show, title=s["title"] or "x", due=s["date"], row_id=s["row_id"])
        core.start_round(c, i, "writing", story.WRITING, new_round=False)
        memory.save(c, i, show, {"title": s["title"] or f"Story {ep}"})
        core.script_ready(c, i, script or {"title": s["title"], "lines": [], "sources": []})
    v = db.one("SELECT id FROM versions WHERE film_id=? ORDER BY id DESC", i)["id"]
    if status in ("producing", "in_reserve"):
        core.decide(db, i, v, "approve")
    if status == "in_reserve":
        p = core.folder(i) / "film.mp4"
        p.write_bytes(b"film")
        with db.tx() as c:
            v = core.final_ready(c, i, p, [{"check": k, "ok": True, "value": ""} for k in ("outro", "studio mark")], {})
        core.decide(db, i, v, "approve")
    if status == "rejected":
        core.decide(db, i, v, "reject")
    return i


def test_nothing_is_planned_before_the_plan_is_started(studio):
    assert daily.plan_days(studio.db) == 0 and studio.db.all("SELECT 1 FROM calendar_rows") == []


def test_every_day_gets_both_stories_and_never_far_ahead(plan):
    db, go = plan
    rows = go("2026-12-29")
    assert {r["date"] for r in rows} == {"2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01"}
    assert [r["title"] for r in rows if r["show"] == "animals"] == ["The dung incident", "Night security", "Who drank the milk?", "The mud pond"]
    assert [r["title"] for r in rows if r["show"] == "potta_man"][:3] == ["When will your potta reduce?", "When are you getting married?", "Only this much salary?"]
    assert [(r["date"], r["title"]) for r in rows if r["show"] == "explainers"] == [("2026-12-30", "How the ₹1 sachet changed what India buys")]
    assert daily.plan_days(db, D("2026-12-29")) == 0


def test_a_whole_year_keeps_the_targets_and_never_the_same_two_days_in_a_row(plan):
    db, go = plan
    rows = go("2027-11-20")
    for show, keys in memory.TURNS.items():
        mine = [r for r in rows if r["show"] == show]
        assert len(mine) == 300, "it stops at the target"
        for a, b in zip(mine, mine[1:]):
            assert all(a[k] != b[k] for k in keys), (a["date"], b["date"])
        got, want = memory.counts(lambda s, a=(): db.all(s, *a), show), memory.topics(show)["targets"]
        assert all(abs(got[k] - want[k]) <= 8 for k in want), got
    assert min(r["episode"] for r in rows if r["area"] == "Serious topics") > 10
    kanuma = next(r for r in rows if r["show"] == "animals" and r["date"] == "2027-01-16")
    assert kanuma["type"] == "Festivals" and kanuma["lead"] in ("Cow", "Buffalo") and "Kanuma" in kanuma["notes"]
    assert next(r for r in rows if r["show"] == "animals" and r["date"] == "2027-10-09")["festival"] == "Dasara"


TOPIC = "How the ₹1 sachet changed what India buys"


def _parts(db):
    return [(r["date"], r["title"], r["part"]) for r in db.all("SELECT * FROM stories WHERE show='explainers' AND date IS NOT NULL ORDER BY date")]


def test_the_first_topic_gets_its_three_episodes_and_the_others_wait_for_all_three_yeses(plan):
    db, go = plan
    go("2027-01-08")
    test = [("2026-12-30", TOPIC, 1), ("2027-01-02", TOPIC, 2), ("2027-01-04", TOPIC, 3)]
    assert _parts(db) == test and db.all("SELECT topic FROM calendar_rows WHERE show='explainers' ORDER BY date")[1]["topic"] == TOPIC + " (2 of 3)"
    _write(db, "explainers", 1, "in_reserve")
    _write(db, "explainers", 2, "in_reserve")
    go("2027-01-09", "2027-01-09")
    assert _parts(db) == test, "two of three are not enough"
    _write(db, "explainers", 3, "in_reserve")
    go("2027-01-13", "2027-01-09")
    assert _parts(db)[3:6] == [(d, "Chilli is not originally Indian", n) for n, d in enumerate(("2027-01-09", "2027-01-11", "2027-01-13"), 1)]


def test_a_rejected_first_episode_drops_the_topic_and_the_next_one_is_the_test(plan):
    db, go = plan
    go("2026-12-30")
    _write(db, "explainers", 1, "rejected")
    go("2027-01-08", "2026-12-31")
    assert [x[1:] for x in _parts(db)][1:] == [("Chilli is not originally Indian", n) for n in (1, 2, 3)]


def test_a_rejected_second_episode_is_planned_again_before_the_third(plan):
    db, go = plan
    go("2027-01-01")
    assert [x[2] for x in _parts(db)] == [1, 2, 3]
    _write(db, "explainers", 1, "producing")
    _write(db, "explainers", 2, "rejected")
    go("2027-01-08", "2027-01-03")
    assert [x[1:] for x in _parts(db)] == [(TOPIC, n) for n in (1, 2, 2, 3)]


def test_an_episode_is_not_written_before_the_one_it_continues(plan, monkeypatch):
    db, go = plan
    go("2027-01-01")
    monkeypatch.setitem(calendar.LIMITS, "write_ahead_days", 40000)
    monkeypatch.setitem(calendar.LIMITS, "parallel_films", 100)
    count = lambda: db.one("SELECT COUNT(*) n FROM films WHERE show='explainers'")["n"]
    calendar.plan(db)
    assert count() == 1
    i = db.one("SELECT id FROM films WHERE show='explainers'")["id"]
    last = {"te": "Kani asalu katha?", "te_script": "x", "en": "x"}
    with db.tx() as c:
        memory.save(c, i, "explainers", {"title": "Sachet"})
        core.script_ready(c, i, {"title": "Sachet", "lines": [{"id": 1, **last}], "next_hook": last["te"], "sources": []})
    calendar.plan(db)
    assert count() == 2
    with db.tx() as c:
        two = core.film(c, c.execute("SELECT MAX(id) FROM films WHERE show='explainers'").fetchone()[0])
    text = story._brief(db, two)
    assert "This is episode 2 of 3" in text and "the hook for today's film: Kani asalu katha?" in text and "hook for episode 3" in text


def test_films_in_production_or_waiting_do_not_block_new_screenplays(plan, monkeypatch):
    db, go = plan
    go("2026-12-29")
    monkeypatch.setitem(calendar.LIMITS, "write_ahead_days", 40000)
    for n in (1, 2):
        _write(db, "animals", n, "producing")
        _write(db, "potta_man", n, "script_wait")
    assert calendar.plan(db) == 3


def test_festival_dates_are_complete():
    f = daily.festivals()
    names = " ".join(x["name"] for x in f)
    assert all(n in names for n in ("Sankranti", "Holi", "Ugadi", "Ramzan", "Vinayaka Chavithi", "Dasara", "Diwali", "Guru Nanak Jayanti", "Christmas", "Kanuma"))
    assert all(x["moon"] for x in f if x["faith"] == "Muslim") and all(date.fromisoformat(x["date"]) for x in f)
    assert not {"Muharram", "Milad-un-Nabi"} & {x["name"] for x in daily.story_days().values()}


def test_one_message_in_the_morning(plan):
    db, go = plan
    go("2026-12-29")
    m = daily.morning(db, "2026-12-29")
    assert not m["ready"] and len(m["missing"]) == 2 and not m["complete"]
    a = _write(db, "animals", 1, script={"title": "The dung incident", "lines": [], "sources": []})
    m = daily.morning(db, "2026-12-29")
    assert [x["film_id"] for x in m["ready"]] == [a] and m["ready"][0]["needs_yes"] and m["missing"][0]["show"] == "potta_man"
    _write(db, "potta_man", 1)
    m = daily.morning(db, "2026-12-29")
    assert m["complete"] and m["subject"] == "Screenplays for today: Animal stories 1 and Potta Man 1" and m["ready"][0]["script"]["title"] == "The dung incident"


def test_a_running_step_cannot_finish_into_a_film_on_hold(studio):
    db, i, r = studio.db, studio.begin(), studio.runner()
    with db.tx() as c:
        c.execute("INSERT INTO shows(id,name,format) VALUES('kohinoor','Kohinoor','explainers')")
        row = c.execute("INSERT INTO calendar_rows(date,show,topic,languages,platforms) VALUES('2027-01-01','kohinoor','x','Telugu','YouTube')").lastrowid
        c.execute("UPDATE films SET row_id=? WHERE id=?", (row, i))
        c.execute("UPDATE steps SET status='running' WHERE id=(SELECT MIN(id) FROM steps WHERE film_id=?)", (i,))
    s = db.one("SELECT * FROM steps WHERE film_id=? ORDER BY id", i)
    daily.start_plan(db, date.today())
    r._done(s, {"facts": []})
    assert studio.status(i) == "expired" and db.one("SELECT status FROM steps WHERE id=?", s["id"])["status"] == "queued"


def test_the_old_plan_goes_on_hold_and_comes_back_exactly(studio):
    db = studio.db
    day = date.today() + timedelta(1)
    with db.tx() as c:
        c.executemany("INSERT INTO shows(id,name,format) VALUES(?,?,?)", SHOWS)
        for show, topic in (("kohinoor", "Kohinoor 1"), ("animals", "Meet the four animals"), ("movie_reviews", "Dada"), ("movie_reviews", "A new film"), ("grey", "Mine")):
            c.execute("INSERT INTO calendar_rows(date,show,topic,languages,platforms) VALUES(?,?,?,'Telugu','YouTube')", (str(day), show, topic))
        rows = {r["topic"]: r["id"] for r in c.execute("SELECT * FROM calendar_rows")}
        films = {}
        for t, st in (("Kohinoor 1", "blocked"), ("Meet the four animals", "script_wait"), ("Dada", "script_wait"), ("A new film", "script_wait")):
            films[t] = core.new_film(c, kind="film", show="kohinoor" if t[0] == "K" else "animals", title=t, row_id=rows[t], due=str(day))
            core.set_status(c, films[t], st, "why it stopped")
    before = db.all("SELECT * FROM films ORDER BY id"), db.all("SELECT * FROM calendar_rows ORDER BY id")
    got = daily.start_plan(db, day)
    assert got["films_on_hold"] == 3 and got["rows_on_hold"] == 3
    st = {f["title"]: f["status"] for f in db.all("SELECT title,status FROM films")}
    assert st == {"Kohinoor 1": "expired", "Meet the four animals": "expired", "Dada": "expired", "A new film": "script_wait"}
    assert db.one("SELECT r.topic FROM calendar_rows r JOIN stories s ON s.row_id=r.id WHERE s.show='animals' AND s.date=?", str(day))["topic"] == "The dung incident"
    with pytest.raises(core.Refused, match="already running"):
        daily.start_plan(db, day)
    calendar.plan(db)
    assert not db.all("SELECT 1 FROM films WHERE show='kohinoor' AND status<>'expired'"), "rows on hold start no films"
    n = len(before[0])
    back = daily.undo_plan(db)
    assert back["films_back"] == 3 and back["rows_back"] == 3
    after = db.all("SELECT * FROM films ORDER BY id")[:n], db.all("SELECT * FROM calendar_rows ORDER BY id")[:len(before[1])]
    assert after == before
    with pytest.raises(core.Refused, match="not running"):
        daily.undo_plan(db)
    assert daily.start_plan(db, day)["films_on_hold"] == 3, "it can be started again"


def test_the_pages_get_their_answers(plan):
    db, go = plan
    go("2026-12-29")
    _write(db, "animals", 1)
    with TestClient(server.create(db, background=False)) as c:
        r = c.get("/api/rooms").json()
        assert [x["show"] for x in r["rooms"]] == ["animals", "potta_man", "explainers"] and r["plan"]["running"]
        a = c.get("/api/rooms/animals").json()
        assert a["progress"]["target"] == 300 and a["progress"]["made"] == 0 and a["progress"]["in_work"] == 1
        assert a["needed"][0]["link"].startswith("#/film/") and "9 am" in a["what"] + a["then"] or a["needed"]
        assert [s["state"] for s in a["next"]["steps"]][:3] == ["done", "done", "now"] and len(a["stories"]) == 5
        assert [s["title"] for s in c.get("/api/rooms/animals", params={"q": "shadow"}).json()["stories"]] == ["Night security"]
        assert c.get("/api/rooms/nothing").status_code == 400 and c.get("/api/week").json()["week"]
        assert c.get("/api/morning", params={"day": "2026-12-29"}).json()["ready"] and c.get("/api/morning", params={"day": "x"}).status_code == 400


def test_nothing_is_called_posted_unless_it_was(plan):
    db, go = plan
    go("2026-12-29")
    _write(db, "animals", 1, "in_reserve")
    e = next(x for x in daily.room(db, "animals")["stories"] if x["episode"] == 1)
    assert e["state"] == "ready" and "not posted" in e["sentence"] and e["steps"][-1]["state"] == "next"


def test_an_episode_is_written_from_the_plan_to_the_memory(plan, monkeypatch):
    """The real writing steps with a pretended writer who first picks a used idea."""
    db, go = plan
    go("2027-01-02")
    with db.tx() as c:
        s = c.execute("SELECT * FROM stories WHERE show='animals' AND episode=6").fetchone()
        i = core.new_film(c, kind="film", show="animals", title="Animal stories, episode 6", due=s["date"], row_id=s["row_id"])
        core.start_round(c, i, "writing", story.WRITING, new_round=False)
    idea = {"hook": "h", "story": "s", "why_it_holds": "w", "risk": "r", "problem": "A kite is stuck on the horns", "twist": "The wind takes the whole pot", "ending": "", "punchline": ""}
    line = {"speaker": "Dog", "te": "", "te_script": "", "en": "", "factual": False, "sources": [], "picture": "yard", "feeling": "calm", "action": "looks up", "sound": "", "camera": "", "scene": 1, "seconds": 5}
    script = {"title": "The kite", "lines": [{**line, "scene": 1 + n // 2} for n in range(10)], "hooks": [{"te": "", "te_script": "", "en": "a kite", "why": "x"}] * 3, "best_hook": 1, "characters": ["Dog"], "place": "yard", "time": "noon",
              "story": {"type": s["type"], "area": "", "lead": s["lead"], "want": "peace", "place": "yard", **{k: idea[k] for k in ("problem", "twist", "ending", "punchline")}}, "post": {"title": "t", "summary": "s", "hashtags": []}}
    asked = []

    def run(prompt, *, schema=None, **k):
        asked.append(prompt)
        d = {id(story.FACTS): {"facts": [{"claim": "a", "title": "t", "link": "https://example.org", "confidence": "certain"}] * 4, "careful": ""},
             id(story.IDEAS): {"options": [{**idea, "problem": "Milk is gone and the cat investigates everyone"}, idea, idea], "pick": 1, "why": "best"},
             id(story.SCRIPT): script, id(story.CHECKED): {**script, "changed": [], "careful": ""}}[id(schema)]
        return claude.Reply(ok=True, data=json.loads(json.dumps(d)))
    monkeypatch.setattr(claude, "run", run)
    from luxe.runner import Runner
    r = Runner(db)
    while r.tick("agent"):
        pass
    f = db.one("SELECT * FROM films WHERE id=?", i)
    assert (f["status"], f["title"]) == ("script_wait", "The kite"), db.all("SELECT name,error FROM steps WHERE film_id=?", i)
    v = db.one("SELECT path FROM versions WHERE film_id=?", i)
    saved = json.loads((core.DATA / v["path"]).read_text())
    assert saved["episode"] == 6 and saved["best_hook"] == 1 and len(saved["hooks"]) == 3 and saved["lines"][0]["id"] == 1
    assert "Chosen: number 2" in asked[2] and "The memory chose number 2" in asked[2] and f'"{s["type"]}"' in asked[1]
    assert db.one("SELECT problem,film_id,written FROM stories WHERE episode=6 AND show='animals'") == {"problem": "A kite is stuck on the horns", "film_id": i, "written": 1}


def test_the_sachet_goes_first_and_no_other_explainer_starts_before_the_yes(plan, monkeypatch):
    db, go = plan
    monkeypatch.setitem(calendar.LIMITS, "write_ahead_days", 40000)
    monkeypatch.setitem(calendar.LIMITS, "parallel_films", 100)
    go("2026-12-30")
    with db.tx() as c:                                        # the owner adds another one by hand
        c.execute("INSERT INTO calendar_rows(date,show,topic,languages,platforms) VALUES('2027-01-05','explainers','My own topic','Telugu','YouTube')")
    calendar.plan(db)
    films = lambda: [f["title"] for f in db.all("SELECT title FROM films WHERE show='explainers' ORDER BY due")]
    assert films() == [TOPIC + " (1 of 3)"]
    named = [(s["title"], s["format"]) for s in reversed(memory.used(db, "explainers")) if s["part"] == 1]
    assert named == [(x["topic"], x["format"]) for x in memory.formats()["first_films"]]


def test_a_year_of_explainers_never_repeats_one_of_the_last_five_formats(plan):
    db, go = plan
    go("2027-01-04")
    for n in (1, 2, 3):
        _write(db, "explainers", n, "in_reserve")
    rows = [r for r in go("2027-06-30", "2027-01-05") if r["show"] == "explainers"]
    assert len(rows) > 70 and [r["part"] for r in rows] == [1 + n % 3 for n in range(len(rows))]
    topics = [rows[n]["format"] for n in range(0, len(rows), 3)]
    assert all(r["format"] == topics[n // 3] for n, r in enumerate(rows)) and "comment_reply" not in topics
    assert all(k not in topics[max(0, n - 5):n] for n, k in enumerate(topics))
