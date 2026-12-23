"""The Trend Scout: once a week, evidence with links, Claude's limit respected, the calendar filled only when it is nearly empty."""
import json
import time
from datetime import date, timedelta

import pytest

from luxe import calendar, claude, core, scout, story

DAY = 86400
EV = {"link": "https://example.org/a", "account": "A", "number": "1,234 views", "published": "not found", "shows": "x"}


def concept(**k):
    return {"name": "Mystery in parts", "mechanism": "cliffhanger", "evidence": [dict(EV, **k)], "judgement": "good", "strength": "weak"}


def series(id="moon_well", format="explainers"):
    return {"id": id, "name": id.title(), "format": format, "pitch": "p", "why": "w", "from_concept": "c", "idea": "One\nidea", "rules": ["a", "b", "c"], "uncertain": ["is it true"],
            "episodes": [{"title": f"Part {i}", "story": "s", "glimpse": "g"} for i in range(8)]}


@pytest.fixture
def desk(studio, monkeypatch, tmp_path):
    monkeypatch.setattr(scout, "DATA", tmp_path)
    monkeypatch.setattr(scout, "PACKS", tmp_path / "packs")
    studio.calls, studio.replies = [], {}
    studio.data = {id(scout.CONCEPTS): {"concepts": [concept()], "not_found": ["x"]}, id(scout.SERIES): {"series": [series(), series("yard", "animals")]}}

    def run(prompt, *, schema=None, tools="", **k):
        studio.calls.append((prompt, tools))
        return studio.replies.pop(id(schema), None) or claude.Reply(ok=True, data=json.loads(json.dumps(studio.data[id(schema)])), tokens=5)
    monkeypatch.setattr(claude, "run", run)
    studio.today = date.fromtimestamp(studio.t)
    studio.tick = lambda: scout.tick(studio.db, studio.t, wait=True)
    studio.report = lambda d=None: json.loads((tmp_path / "scout" / f"{d or studio.today}.json").read_text())
    studio.rows = lambda: studio.db.all("SELECT * FROM calendar_rows ORDER BY date")
    return studio


def fill(s, days):
    with s.db.tx() as c:
        for n in range(days):
            c.execute("INSERT INTO calendar_rows(date,show,topic,languages,platforms) VALUES(?,'grey',?,'Telugu','YouTube')", (str(s.today + timedelta(n)), f"t{n}"))


def test_once_a_week_and_only_a_proposal_when_ten_days_are_planned(desk):
    fill(desk, 10)
    assert desk.tick() and not desk.tick() and len(desk.calls) == 2
    r = desk.report()
    assert [x["id"] for x in r["series"]] == ["moon_well", "yard"] and r["added"] is None and len(desk.rows()) == 10
    assert r["concepts"][0]["evidence"][0]["seen"] == str(desk.today)
    assert [t for _, t in desk.calls] == ["WebSearch,WebFetch", ""]          # the planner of series has no web
    assert "https://example.org/a" in (scout.DATA / "scout" / f"{desk.today}.md").read_text()
    desk.t += 6 * DAY
    assert not desk.tick()
    desk.t += DAY
    assert desk.tick() and len(desk.calls) == 4
    assert "Moon_Well" in desk.calls[-1][0]                                  # last week's proposals are known


def test_a_nearly_empty_calendar_gets_the_best_series(desk):
    fill(desk, 9)
    with desk.db.tx() as c:
        c.execute("INSERT INTO shows(id,name,format) VALUES('old','Old','explainers')")
        c.execute("INSERT INTO calendar_rows(date,show,topic,languages,platforms) VALUES(?,'old','last','Telugu','YouTube')", (str(desk.today + timedelta(5)),))
    desk.tick()
    got = [r for r in desk.rows() if r["show"] == "moon_well"]
    assert [r["date"] for r in got] == [str(desk.today + timedelta(6 + n)) for n in range(8)]
    assert not [r for r in desk.rows() if r["show"] == "yard"]
    text = (scout.PACKS / "explainers/series/moon_well.md").read_text()
    assert "One idea" in text and "8. Part 7. s Then the question: g" in text and "is it true" in text
    assert not desk.db.all("SELECT * FROM films") and not desk.db.all("SELECT * FROM approvals")


def test_nothing_happens_while_claude_is_paused(desk):
    with desk.db.tx() as c:
        c.execute("UPDATE claude_limit SET paused=1, resets_at=?, next_try=? WHERE id=1", (desk.t + 100, desk.t + 220))
    assert not desk.tick() and not desk.calls
    desk.t += 220
    assert desk.tick() and not desk.db.one("SELECT * FROM claude_limit")["paused"]


def test_a_pause_without_a_reset_time_and_a_busy_window_are_left_alone(desk):
    with desk.db.tx() as c:
        c.execute("UPDATE claude_limit SET paused=1, next_try=? WHERE id=1", (desk.t - 1,))
    assert not desk.tick()
    with desk.db.tx() as c:
        c.execute("UPDATE claude_limit SET paused=0, five=.7, five_resets=? WHERE id=1", (desk.t + 10,))
    assert not desk.tick() and not desk.calls


def test_a_limit_in_the_middle_keeps_the_research(desk):
    desk.replies[id(scout.SERIES)] = claude.Reply(error="limit", limited=True, limit_kind="five_hour", resets_at=desk.t + 3600)
    desk.tick()
    lim = desk.db.one("SELECT * FROM claude_limit")
    assert lim["paused"] and lim["next_try"] == desk.t + 3720 and "series" not in desk.report() and not desk.rows()
    assert not desk.tick()
    first, desk.t = desk.today, lim["next_try"]
    assert desk.tick() and [bool(t) for _, t in desk.calls] == [True, False, False] and desk.report(first)["series"]


def test_three_failures_then_a_week_of_rest(desk):
    for _ in range(3):
        desk.replies[id(scout.CONCEPTS)] = claude.Reply(error="bad")
        assert desk.tick() and not desk.tick()
        desk.t += scout.AGAIN
    assert not desk.tick() and len(desk.calls) == 3
    desk.t += 7 * DAY
    assert desk.tick() and desk.report(date.fromtimestamp(desk.t))["series"]


def test_evidence_without_a_link_or_number_and_bad_series_do_not_pass(desk):
    fill(desk, 10)
    bad = concept(link="somewhere")
    desk.data[id(scout.CONCEPTS)]["concepts"] = [concept(number="many views"), bad]
    desk.data[id(scout.SERIES)]["series"] = [series("../../x"), series("grey"), series("good_one")]
    desk.tick()
    r = desk.report()
    assert len(r["concepts"]) == 1 and r["concepts"][0]["evidence"][0]["number"] == "not found" and [x["id"] for x in r["series"]] == ["good_one"]
    assert len(scout.accept(desk.db, "good_one", desk.today)) == 8
    with pytest.raises(core.Refused):
        scout.accept(desk.db, "good_one", desk.today)


def test_tick_does_not_make_the_caller_wait(desk, monkeypatch):
    monkeypatch.setattr(scout, "run", lambda *a: time.sleep(.5))
    t = time.time()
    assert scout.tick(desk.db, desk.t) and not scout.tick(desk.db, desk.t) and time.time() - t < .4
    time.sleep(.6)
    assert not scout._one.locked()


def test_our_series_fit_the_calendar_and_the_writers_read_their_rules(studio):
    db = studio.db
    with db.tx() as c:
        c.execute("INSERT INTO shows(id,name,format) VALUES('kohinoor','Kohinoor','explainers')")
        c.execute("INSERT INTO calendar_rows(date,show,topic,languages,platforms) VALUES('2027-01-03','kohinoor','Kohinoor 10','Telugu','YouTube')")
    plans = scout.plans()
    assert {p["id"] for p in plans} >= {"tenali", "chess_machine", "locked_room"}
    for p in plans:
        text = (scout.PACKS / p["format"] / "series" / f"{p['id']}.md").read_text()
        assert all(f"{i}. {e}." in text for i, e in enumerate(p["episodes"], 1)) and text.count("Next: ") == len(p["episodes"]) - 1
        assert len(scout.add(db, p)) == len(p["episodes"]) in range(8, 11)
        assert p["format"] in calendar.packs.ENGINES
        assert text in story._rules({"format": p["format"], "show": p["id"]})
    rows = db.all("SELECT r.*, s.format FROM calendar_rows r JOIN shows s ON s.id=r.show WHERE r.show<>'kohinoor'")
    assert min(r["date"] for r in rows) == "2027-01-04"
    ex = [r["date"] for r in rows if r["format"] == "explainers"]
    assert len(ex) == len(set(ex))
    with db.tx() as c:                                                       # the owner moves an episode: it does not come back
        c.execute("UPDATE calendar_rows SET date='2027-02-20' WHERE show='tenali' AND topic LIKE 'Tenali 3%'")
    assert not any(scout.add(db, p) for p in plans)
    with pytest.raises(core.Refused):
        scout.add(db, {**plans[0], "id": "tenali", "format": "explainers", "label": "Other", "start": "2027-01-14", "every": 1, "note": ""})
    assert not db.all("SELECT 1 FROM calendar_rows WHERE topic LIKE 'Other%'")
