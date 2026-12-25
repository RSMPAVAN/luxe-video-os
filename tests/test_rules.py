"""The owner's rules, tried directly against the database, not only through the app."""
import json
import sqlite3

import pytest

from luxe import checks, config, core, ff


def test_no_production_without_script_approval(studio):
    s, i = studio, studio.begin()
    s.drain(s.runner())
    assert s.status(i) == "script_wait"
    for status in ("producing", "final_wait", "approved", "in_reserve", "released"):
        with pytest.raises(sqlite3.IntegrityError), s.db.tx() as c:
            c.execute("UPDATE films SET status=? WHERE id=?", (status, i))
    with pytest.raises(sqlite3.IntegrityError), s.db.tx() as c:
        c.execute("INSERT INTO films(kind,show,title,status,since) VALUES('film','grey','x','producing',0)")
    with pytest.raises(sqlite3.IntegrityError), s.db.tx() as c:
        c.execute("INSERT INTO approvals(film_id,kind,version_id,decision,at) VALUES(?,'final',?,'approve',0)", (i, s.ver(i, "script")["id"]))


def test_a_new_script_needs_a_new_approval(studio):
    i, _ = studio.to_final()
    with studio.db.tx() as c:
        core.script_ready(c, i, {"lines": [], "sources": []})
    with pytest.raises(sqlite3.IntegrityError), studio.db.tx() as c:
        c.execute("UPDATE films SET status='producing' WHERE id=?", (i,))


def test_real_film_passes_and_waits_for_the_final_yes(studio):
    s = studio
    i, _ = s.to_final()
    v = s.ver(i, "final")
    assert all(x["ok"] for x in json.loads(v["checks"])) and v["checks_ok"]
    with pytest.raises(sqlite3.IntegrityError), s.db.tx() as c:
        c.execute("UPDATE films SET status='released' WHERE id=?", (i,))
    for q in ("UPDATE approvals SET decision='reject'", "DELETE FROM approvals", "UPDATE versions SET checks_ok=1", "DELETE FROM events"):
        with pytest.raises(sqlite3.IntegrityError), s.db.tx() as c:
            c.execute(q)
    s.yes(i, "final")
    assert s.status(i) == "in_reserve" and list((config.DATA / "release").glob("*/film_*.mp4"))


@pytest.mark.parametrize("missing", ["outro", "studio mark"])
def test_release_refused_without_outro_or_mark(studio, missing):
    s = studio
    i, _ = s.to_final()
    v = s.ver(i, "final")
    with s.db.tx() as c:
        n = core.add_version(c, i, "final", config.DATA / v["path"], checks=[x for x in json.loads(v["checks"]) if x["check"] != missing])
    with pytest.raises(core.Refused, match=missing):
        core.decide(s.db, i, n, "approve")
    assert s.status(i) == "final_wait"


def test_checks_notice_a_missing_outro_and_mark(studio, tmp_path):
    i, _ = studio.to_final()
    e = json.loads(studio.db.one("SELECT output FROM steps WHERE film_id=? AND name='edit'", i)["output"])
    film, clean, cut = config.DATA / e["file"], config.DATA / e["clean"], tmp_path / "cut.mp4"
    ff.run("-i", film, "-t", 31, "-c", "copy", cut)
    assert not {x["check"]: x["ok"] for x in checks.film(cut, clean=clean)}["outro"]
    assert not {x["check"]: x["ok"] for x in checks.film(clean, clean=clean)}["studio mark"]


def test_a_file_changed_after_it_was_made_is_not_approved(studio):
    i, _ = studio.to_final()
    (config.DATA / studio.ver(i, "final")["path"]).write_bytes(b"other")
    with pytest.raises(core.Refused, match="changed"):
        studio.yes(i, "final")


def test_fact_without_source_is_refused():
    line = {"id": 1, "factual": True, "sources": []}
    assert core.script_problems({"lines": [line], "sources": []})
    assert core.script_problems({"lines": [{**line, "sources": [9]}], "sources": [{"number": 1}]})
    assert not core.script_problems({"lines": [{**line, "sources": [1]}], "sources": [{"number": 1}]})


def test_money(studio):
    s = studio
    i, n = s.begin(), s.begin(kind="post")
    p = {"voice": 1.0, "odd": None}
    core.spend(s.db, i, "a", "voice", 4.99, p)
    for film, service, units in ((i, "voice", .02), (i, "odd", 1), (i, "new thing", 1), (n, "voice", .01)):
        with pytest.raises(core.Refused):
            core.spend(s.db, film, "a", service, units, p)
    assert core.spend(s.db, i, "a", "voice", .01, p) == .01


NEWS = [{"check": "Safe subject", "ok": True, "value": ""}, {"check": "Second reader", "ok": True, "value": ""}]


def _post(studio, kind="post", careful="", checks=NEWS):
    with studio.db.tx() as c:
        i = core.new_film(c, kind=kind, show="grey", title="Rain", careful=careful)
        c.execute("UPDATE films SET status='writing' WHERE id=?", (i,))
        p = core.folder(i) / "post.png"
        p.write_bytes(b"x")
        if kind == "post":
            c.execute("UPDATE films SET status='producing' WHERE id=?", (i,))
        core.final_ready(c, i, p, checks, {})
    return i


def test_checked_news_goes_on_without_the_owner_and_says_so(studio):
    i = _post(studio)
    assert studio.status(i) == "in_reserve"
    assert studio.db.one("SELECT decided_by FROM approvals WHERE film_id=?", i)["decided_by"] == "checks"


def test_news_without_both_checks_waits_and_careful_news_is_dropped(studio):
    assert studio.status(_post(studio, checks=NEWS[:1])) == "final_wait"
    assert studio.status(_post(studio, careful="court case")) == "rejected"


def test_a_film_can_never_be_approved_by_checks(studio):
    i, _ = studio.to_final()
    v = studio.ver(i, "final")["id"]
    with pytest.raises(sqlite3.IntegrityError), studio.db.tx() as c:
        c.execute("INSERT INTO approvals(film_id,kind,version_id,decision,at,decided_by) VALUES(?,'final',?,'approve',1,'checks')", (i, v))
    assert studio.status(i) == "final_wait"


# The change that luxe/db.py needs for the time rule. When it is there, this only writes the same trigger again.
GOOD = [{"check": n, "ok": True, "value": ""} for n in ("outro", "studio mark", "Anchor looks real", "Copyright")]


def _bulletin(studio, kind="bulletin", checks=GOOD, due="2026-01-01 09:00", careful=""):
    with studio.db.tx() as c:
        i = core.new_film(c, kind=kind, show="grey", title="Bulletin", due=due)
        c.execute("UPDATE films SET status='writing' WHERE id=?", (i,))
        v = core.script_ready(c, i, {"lines": [], "sources": []})
        c.execute("INSERT INTO approvals(film_id,kind,version_id,decision,at) VALUES(?,'script',?,'approve',0)", (i, v))
        c.execute("UPDATE films SET status='producing' WHERE id=?", (i,))
        p = core.folder(i) / "film.mp4"
        p.write_bytes(b"x")
        core.final_ready(c, i, p, checks, {})
        if careful:
            c.execute("UPDATE films SET careful=? WHERE id=?", (careful, i))
    return i


def test_a_bulletin_goes_out_at_its_time_and_never_as_his_yes(studio):
    i = _bulletin(studio)
    core.by_time(studio.db, i)
    a = studio.db.one("SELECT * FROM approvals WHERE film_id=? AND kind='final'", i)
    assert studio.status(i) == "in_reserve" and a["decided_by"] == "time rule"


@pytest.mark.parametrize("change,why", [({"due": "2099-01-01 09:00"}, "not time"), ({"due": None}, "not time"), ({"kind": "film"}, "Only a news bulletin"), ({"careful": "court"}, "needs your answer"),
                                        ({"checks": GOOD[:3]}, "copyright"), ({"checks": [*GOOD[:2], GOOD[3]]}, "anchor")])
def test_the_time_rule_has_firm_conditions_in_code_and_database(studio, change, why):
    i = _bulletin(studio, **change)
    with pytest.raises(core.Refused, match=why):
        core.by_time(studio.db, i)
    with pytest.raises(sqlite3.IntegrityError), studio.db.tx() as c:
        c.execute("INSERT INTO approvals(film_id,kind,version_id,decision,at,decided_by) VALUES(?,'final',?,'approve',1,'time rule')", (i, studio.ver(i, "final")["id"]))
    assert studio.status(i) == "final_wait"


def test_a_failed_check_never_goes_out_by_time(studio):
    i = _bulletin(studio, checks=[*GOOD, {"check": "loudness", "ok": False, "value": ""}])
    with pytest.raises(core.Refused, match="not waiting"):
        core.by_time(studio.db, i)
    assert studio.status(i) == "blocked"
