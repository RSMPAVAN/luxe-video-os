import json

import pytest
from fastapi.testclient import TestClient

from luxe import core, journey, server


@pytest.fixture
def web(studio, monkeypatch, tmp_path):
    for m in ("server", "backup", "journey"):
        monkeypatch.setattr(f"luxe.{m}.DATA", tmp_path)
    return studio, TestClient(server.create(studio.db, background=False))


def see(c, i):
    j = c.get(f"/api/films/{i}/journey").json()
    return j, {s["id"]: s for s in j["stages"]}


def test_a_film_moves_through_the_stages(web):
    s, c = web
    i = s.begin()
    j, st = see(c, i)
    assert (j["here"], st["research"]["state"], st["idea"]["state"]) == ("research", "queued", "done")
    assert j["sentence"].startswith("In the queue. Next, Researcher") and [x["state"] for x in j["stages"]].count("next") == 1
    s.drain(s.runner())
    j, st = see(c, i)
    assert j["here"] == "yes_script" and st["yes_script"]["state"] == "waiting" and j["sentence"] == "Waiting for you: read the script."
    assert st["story"]["state"] == "skipped" and st["research"]["made"]["facts"][0]["claim"] == "a"
    assert [x["state"] for x in j["stages"][5:]] == ["next"] + ["later"] * 7
    s.yes(i, "script")
    s.drain(s.runner())
    j, st = see(c, i)
    assert j["here"] == "yes_final" and st["yes_script"]["decisions"][0]["by"] == "owner" and st["yes_script"]["decisions"][0]["at"]
    assert len([x for x in st["shots"]["made"]["files"] if x["kind"] == "video"]) == 5 and all("t0" in x for x in st["shots"]["made"]["files"])
    voice = st["sound"]["made"]["files"][0]
    assert voice["kind"] == "sound" and voice["text"]["en"] == "line 0 one two"
    assert {x["check"] for x in st["checks"]["made"]["checks"]} >= {"outro", "studio mark"} and st["checks"]["made"]["score"]["clarity"] == 4
    row = c.get("/api/home").json()["waiting"][0]["journey"]
    assert row["here"] == "yes_final" and len(row["stages"]) == 13


def test_sent_back_is_a_loop_with_his_comment(web, monkeypatch):
    s, c = web
    i, r = s.to_final()
    monkeypatch.setattr("luxe.core.time.time", lambda: s.t)
    core.decide(s.db, i, s.ver(i, "final")["id"], "rework", [{"t": 2.0, "text": "bigger", "changes_words": False}])
    j, st = see(c, i)
    loop, = j["loops"]
    assert loop["from"] == "yes_final" and loop["comments"][0]["text"] == "bigger" and loop["to"] == j["here"] and st[loop["to"]]["back"] == [loop]
    assert st["yes_final"]["state"] == "later" and st["yes_script"]["state"] == "done"
    assert st["checks"]["state"] == "later" and st["checks"]["made"]["checks"]             # the older result is still there to read
    s.t += 5
    s.drain(r)
    assert see(c, i)[0]["here"] == "yes_final" and see(c, i)[0]["loops"][0]["to"] == loop["to"]


def test_rejected_and_blocked_stop_where_they_are(web):
    s, c = web
    i = s.begin()
    s.drain(s.runner())
    core.decide(s.db, i, s.ver(i, "script")["id"], "reject")
    j, st = see(c, i)
    assert st["yes_script"]["state"] == "ended" and j["sentence"] == "You rejected it." and st["shots"]["state"] == "skipped"
    b = s.begin(due="2027-01-16", title="B")
    with s.db.tx() as t:
        t.execute("UPDATE steps SET status='failed', error='no page opened' WHERE film_id=? AND name='research'", (b,))
        core.set_status(t, b, "blocked", "research failed three times.")
    j, st = see(c, b)
    assert j["here"] == "research" and st["research"]["state"] == "blocked" and "failed three times" in j["sentence"]


def test_approved_without_picture_steps_says_so_and_unknown_steps_are_shown(web, tmp_path):
    s, c = web
    i = s.begin()
    s.drain(s.runner())
    with s.db.tx() as t:
        v = s.ver(i, "script")["id"]
        t.execute("INSERT INTO approvals(film_id,kind,version_id,decision,at) VALUES(?,?,?,'approve',1)", (i, "script", v))
        core.start_round(t, i, "producing", [])
    j, st = see(c, i)
    assert j["here"] == "places" and st["places"]["state"] == "next" and j["sentence"] == "Approved. Waiting for the picture engine."
    (tmp_path / "films" / str(i) / "a.png").write_bytes(b"x")
    out = {"path": f"films/{i}/a.png", "gone": "films/none.png", "outside": "../../etc/x.png", "takes": 3}
    with s.db.tx() as t:
        core.start_round(t, i, "producing", [["looks", "work", "Production Designer"], ["polish_faces", "work", "Makeup and Look"], ["shots", "work", "Animation Director"]])
        t.execute("UPDATE steps SET status='done', output=?, started=5, ended=6 WHERE film_id=? AND name IN('looks','polish_faces')", (json.dumps(out), i))
    j, st = see(c, i)
    other, = st["places"]["made"]["other"]
    assert other["name"] == "polish_faces" and [x["path"] for x in other["files"]] == [out["path"]] and "takes: 3" in other["text"]
    assert [x["path"] for x in st["places"]["made"]["files"]] == [out["path"]] and not st["places"]["steps"][-1]["known"]
    assert "Makeup and Look" in st["places"]["who"] and j["here"] == "shots"


def test_every_real_step_name_is_in_the_table():
    from luxe import greybox, story
    from news import bulletin, post
    for m in (greybox, story, bulletin, post):
        for k in ("WRITING", "PRODUCTION", "REWRITING", "FACT_CHECK"):
            for name, _, _ in getattr(m, k, []):
                assert name in journey.STEPS, name


def test_news_has_its_own_journey_and_can_be_pulled_back(web):
    s, c = web
    with s.db.tx() as t:
        i = core.new_film(t, kind="post", show="grey", title="Rain")
        core.start_round(t, i, "writing", [["research", "agent", "Verifier"], ["write", "agent", "Telugu News Writer"]], new_round=False)
        t.execute("UPDATE steps SET status='running', started=1 WHERE film_id=? AND name='research'", (i,))
    j, st = see(c, i)
    assert [x["id"] for x in j["stages"]] == ["found", "checked", "written", "designed", "ready", "posted"] and st["checked"]["state"] == "now"
    assert j["sentence"].startswith("Verifier is")
    assert c.post(f"/api/films/{i}/pull_back").json()["status"] == "rejected"
    j, st = see(c, i)
    assert j["sentence"] == "Ended. You pulled it back." and not s.db.one("SELECT 1 FROM steps WHERE film_id=? AND status IN('queued','running')", i)
    assert c.post(f"/api/films/{i}/pull_back").status_code == 400
    f = s.begin()
    assert c.post(f"/api/films/{f}/pull_back").status_code == 400 and s.status(f) == "writing"


def test_news_says_who_passed_it(web):
    s, c = web
    with s.db.tx() as t:
        i = core.new_film(t, kind="post", show="grey", title="Rain")
        core.start_round(t, i, "producing", [["picture", "work", "Visual Editor"], ["reader", "agent", "Second Reader"]], new_round=False)
        t.execute("UPDATE steps SET status='done', output='{}', started=1, ended=2 WHERE film_id=?", (i,))
        p = core.folder(i) / "post.png"
        p.write_bytes(b"x")
        core.final_ready(t, i, p, [{"check": n, "ok": True, "value": ""} for n in core.NEWS_CHECKS], {})
    j, st = see(c, i)
    assert s.status(i) == "in_reserve" and j["here"] == "ready" and j["sentence"].startswith("Checked automatically")
    assert st["ready"]["decisions"][0]["by"] == "checks" and len(st["ready"]["made"]["checks"]) == 2 and "Second Reader" in st["designed"]["who"]
    assert c.post(f"/api/films/{i}/pull_back").json()["status"] == "rejected"
    assert see(c, i)[1]["ready"]["state"] == "ended"


def test_missing_film(web):
    assert web[1].get("/api/films/99/journey").status_code == 404


def test_every_answer_says_what_he_does_now_and_what_comes_next(studio):
    import small
    i = small.written(studio)
    x = journey.short(studio.db, studio.film(i))
    assert "script" in x["needs"] and "film is made" in x["then"] and "2027-01-15" in x["then"]
    b = {**studio.film(i), "kind": "bulletin", "status": "final_wait"}
    assert "do not answer" in journey.then(b) and "10 days" in journey.then({**b, "kind": "film", "status": "in_reserve"})


def test_pictures_are_not_done_while_the_voices_are_made_first(web):
    s, c = web
    i = s.begin()
    s.drain(s.runner())
    s.yes(i, "script")
    with s.db.tx() as x:                                      # the order of the real films: plan, voice, looks, pictures
        x.execute("DELETE FROM steps WHERE film_id=? AND round=(SELECT round FROM films WHERE id=?) AND status='queued'", (i, i))
        for n, st in (("plan", "done"), ("voice", "queued"), ("looks", "queued"), ("pictures", "queued"), ("motion", "queued"), ("edit", "queued"), ("checks", "queued")):
            x.execute("INSERT INTO steps(film_id,round,name,kind,status,output) SELECT id,round,?,'work',?,'{}' FROM films WHERE id=? ON CONFLICT DO UPDATE SET status=excluded.status", (n, st, i))
    j, st = see(c, i)
    assert (j["here"], st["sound"]["state"], st["places"]["state"], st["shots"]["state"]) == ("sound", "queued", "next", "later")
    with s.db.tx() as x:
        x.execute("UPDATE steps SET status='done' WHERE film_id=? AND name IN('voice','looks')", (i,))
    j, st = see(c, i)
    assert (j["here"], st["sound"]["state"], st["places"]["state"], st["edit"]["state"]) == ("shots", "done", "done", "next")


def test_the_pictures_go_on_while_the_voices_wait(studio, monkeypatch):
    from luxe import packs, production
    i, did = studio.begin(), []
    studio.drain(studio.runner())
    studio.yes(i, "script")
    with studio.db.tx() as x:
        x.execute("DELETE FROM steps WHERE film_id=? AND status='queued'", (i,))
        for n in ("voice", "looks", "pictures", "motion"):
            x.execute("INSERT INTO steps(film_id,round,name,kind) SELECT id,round,?,'work' FROM films WHERE id=?", (n, i))

    def work(db, f, s):
        did.append(s["name"])
        if s["name"] == "voice" and did.count("voice") == 1:
            raise production.Later(3600, "no room")
        return {}
    monkeypatch.setattr(packs, "work", work)
    monkeypatch.setattr(packs, "finish", lambda c, f: None)
    r = studio.runner()
    studio.drain(r)
    assert did == ["voice", "looks", "pictures"], "the movement needs the voices"
    studio.t += 3700
    studio.drain(r)
    assert did == ["voice", "looks", "pictures", "voice", "motion"]
