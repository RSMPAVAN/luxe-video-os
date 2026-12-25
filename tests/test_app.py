from datetime import date

import pytest
from fastapi.testclient import TestClient

from luxe import backup, calendar, core, crew, server


@pytest.fixture
def web(studio, monkeypatch, tmp_path):
    for m in ("server", "backup"):
        monkeypatch.setattr(f"luxe.{m}.DATA", tmp_path)
    return studio, TestClient(server.create(studio.db, background=False))


def test_production_cannot_start_through_the_api_without_approval(web):
    s, c = web
    i = s.begin()
    r = c.post(f"/api/films/{i}/decision", json={"version_id": 1, "decision": "approve"})
    assert r.status_code == 400 and s.status(i) == "writing"
    s.drain(s.runner())
    d = c.get(f"/api/films/{i}").json()
    assert d["script"]["script"]["lines"][0]["sources"] == [1] and d["item"]["status"] == "script_wait"
    assert c.post(f"/api/films/{i}/decision", json={"version_id": d["script"]["id"], "decision": "rework"}).json()["detail"].startswith("Write at least")
    assert c.post(f"/api/films/{i}/decision", json={"version_id": d["script"]["id"], "decision": "approve"}).json()["status"] == "producing"


def test_hand_edited_line_is_a_new_version_to_approve(web):
    s, c = web
    i = s.begin()
    s.drain(s.runner())
    v = c.get(f"/api/films/{i}").json()["script"]
    r = c.post(f"/api/films/{i}/lines", json={"version_id": v["id"], "lines": [{"id": 2, "te": "kotha line"}]})
    assert r.json()["status"] == "script_wait"
    new = c.get(f"/api/films/{i}").json()["script"]
    assert new["number"] == 2 and new["script"]["lines"][1]["te"] == "kotha line"
    with pytest.raises(core.Refused):
        core.decide(s.db, i, v["id"], "approve")


def test_other_websites_cannot_press_the_buttons(web):
    s, c = web
    for h in ({"origin": "https://evil.example"}, {"host": "evil.example"}, {"sec-fetch-site": "cross-site"}):
        assert c.post("/api/settings/clear-sample", headers=h).status_code == 403


def test_files_stay_inside(web, tmp_path):
    s, c = web
    (tmp_path / "ok.json").write_text("{}")
    assert c.get("/files/ok.json").status_code == 200
    for p in ("/files/..%2f..%2fetc%2fpasswd", "/files/luxe.db", "/files/brand/../.env", "/files/%2e%2e/%2e%2e/x.json"):
        assert c.get(p).status_code == 404


def test_every_screen_answers(web):
    _, c = web
    for p in ("home", "calendar", "shows", "library", "news", "crew", "health", "settings"):
        assert c.get(f"/api/{p}").status_code == 200, p
    assert next(p for p in c.get("/api/shows").json()["packs"] if p["id"] == "restoration")["status"] == "coming_soon"


def test_calendar_lists_every_problem(studio):
    rows = [dict(date=d, show=s, topic=t, language=l, platforms=p, notes="") for d, s, t, l, p in [
        ("2027-01-10", "Grey", "a", "telugu + english", "YouTube"), ("2027-01-10", "Grey", "a", "Telugu", "YouTube"), ("2020-01-01", "Grey", "b", "Telugu", "YouTube"),
        ("2027-01-11", "Nobody", "", "Telugu", "YouTube"), ("2027-01-12", "Old films to 4K", "", "Telugu", "YouTube"), ("2027-01-13", "POTTA MAN", "", "Hindi", "TV"), ("15/1/27", "Grey", "", "Telugu", "X")]]
    got = [r["problems"] for r in calendar.check(studio.db, rows, today=date(2027, 1, 1))]
    assert got[0] == [] and len(got[1]) == 2 and "past" in got[2][0] and "no show" in got[3][0] and "coming soon" in got[4][0] and len(got[5]) == 3 and "2027-01-15" in got[6][0]
    template = calendar.read("t.csv", (server.ROOT / "docs/templates/calendar_30_days.csv").read_bytes())
    assert all(any("example" in p for p in r["problems"]) for r in calendar.check(studio.db, template))


def test_two_shows_can_share_a_day_but_one_show_cannot_repeat(studio):
    row = dict(date="2027-01-15", language="Telugu", platforms="YouTube", notes="")
    names = [s["name"] for s in studio.db.all("SELECT name FROM shows")][:1] + ["Another show"]
    got = calendar.check(studio.db, [{**row, "show": names[0], "topic": "a"}, {**row, "show": names[1], "topic": "b"}, {**row, "show": names[0], "topic": "c"}], today=date(2027, 1, 1))
    clash = "This show already has a film on this date."
    assert [clash in r["problems"] for r in got] == [False, False, True]


def test_excel_calendar(studio):
    import io
    from datetime import datetime

    from openpyxl import Workbook
    w = Workbook()
    w.active.append(["Date", "Show", "Topic", "Language", "Platforms", "Notes"])
    w.active.append([datetime(2099, 1, 15), "Grey", None, "Telugu", "YouTube", None])
    b = io.BytesIO()
    w.save(b)
    rows = calendar.read("c.xlsx", b.getvalue())
    assert rows[0]["date"] == "2099-01-15" and calendar.accept(studio.db, rows) == 1


def test_waiting_items_do_not_stop_the_planner(studio, monkeypatch):
    s = studio
    monkeypatch.setitem(calendar.LIMITS, "write_ahead_days", 40000)
    calendar.accept(s.db, [dict(date=f"2099-01-{d:02d}", show="Grey", topic=f"t{d}", language="Telugu", platforms="YouTube", notes="") for d in range(1, 8)])
    assert calendar.plan(s.db) == 3 and calendar.plan(s.db) == 0
    s.drain(s.runner())
    assert calendar.plan(s.db) == 3 and len(core.waiting(s.db)) == 3
    assert [f["due"] for f in s.db.all("SELECT due FROM films ORDER BY id")] == [f"2099-01-{d:02d}" for d in range(1, 7)]


def test_backup_opens(web):
    import sqlite3
    import zipfile
    s, _ = web
    i = s.begin()
    s.drain(s.runner())
    z = zipfile.ZipFile(backup.run(s.db))
    out = z.extract("luxe.db", backup.DATA / "x")
    assert sqlite3.connect(out).execute("SELECT status FROM films WHERE id=?", (i,)).fetchone()[0] == "script_wait" and not backup.due()


def test_crew_is_complete():
    rooms = crew.rooms()
    own, shows = rooms[:7], rooms[7:]
    assert [len(r["agents"]) for r in own] == [3, 5, 1, 9, 6, 7, 10] and all(a["job"] and a["never"] for r in own for a in r["agents"])
    # the owner described these two crews himself, and gave only some of them a "never"
    assert [(r["name"], len(r["agents"])) for r in shows] == [("Animal stories", 9), ("Potta Man", 8)] and all(a["job"] for r in shows for a in r["agents"])


def test_scripts_are_written_only_a_few_days_ahead(studio):
    from datetime import timedelta
    with studio.db.tx() as c:
        for n in (1, 30):
            c.execute("INSERT INTO calendar_rows(date,show,topic,languages,platforms) VALUES(?,'grey',?,'Telugu','YouTube')", ((date.today() + timedelta(n)).isoformat(), f"in {n}"))
    assert calendar.plan(studio.db) == 1 and calendar.plan(studio.db) == 0
    assert [f["title"] for f in studio.db.all("SELECT title FROM films")] == ["in 1"]
