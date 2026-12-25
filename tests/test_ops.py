"""Logs, faults, alerts, money limits and the page of the system."""
import json
import logging
import time

import pytest
from fastapi.testclient import TestClient

from luxe import backup, claude, config, core, server
from luxe.ops import alerts, evals, faults, logs, status
from luxe.ops.watch import Watch


@pytest.fixture
def web(studio, monkeypatch, tmp_path):
    for m in ("server", "backup"):
        monkeypatch.setattr(f"luxe.{m}.DATA", tmp_path)
    return studio, TestClient(server.create(studio.db, background=False))


# -- the log ------------------------------------------------------------------------------------------------
def test_the_log_has_no_keys_and_no_addresses(tmp_path):
    h = logs.setup(tmp_path / "logs", size=2000, files=2)
    token = logs.request.set("abc123")
    try:
        log = logging.getLogger("luxe.t")
        log.info("key AIza%s and sk-ant-%s", "x" * 35, "y" * 30)
        log.info('{"password": "hunter2", "GEMINI_API_KEY": "topsecret", "Authorization": "Bearer abcdefghijk"} from someone@example.org, phone +91 98765 43210')
        try:
            raise RuntimeError("token=verysecret")
        except RuntimeError:
            log.exception("it broke")
        for _ in range(60):
            log.info("fill %s", "z" * 100)
    finally:
        logs.request.reset(token)
        logging.getLogger().removeHandler(h)
        h.close()
    files = sorted((tmp_path / "logs").glob("luxe.jsonl*"))
    assert len(files) == 3 and all(f.stat().st_size <= 2000 for f in files)          # old ones go by themselves
    rows = [json.loads(x) for f in files for x in f.read_text().splitlines()]
    assert all(r["request"] == "abc123" for r in rows)


@pytest.mark.parametrize("text", ["sk-ant-" + "a" * 30, "AIza" + "b" * 35, 'password: "hunter2x"', "LUXE_EMAIL_PASSWORD=abcd1234", "Authorization: Bearer abc.def-ghi", "a.b@example.org", "+91 98765 43210",
                                  "/Users/somebody/x", "GOOGLE_API_KEY = zzzzzz"])
def test_every_private_thing_is_hidden(text):
    out = logs.clean(f"before {text} after")
    for part in ("aaaa", "bbbb", "hunter2x", "abcd1234", "abc.def", "a.b@", "98765", "somebody", "zzzz"):
        assert part not in out
    assert out.startswith("before") and out.endswith("after")


# -- faults -------------------------------------------------------------------------------------------------
def test_the_same_fault_is_one_line_with_a_count(studio):
    Watch(studio.db)
    for n in range(4):
        faults.record(studio.db, "Movies", ValueError(f"no picture {n} in 'file{n}'"), film_id=n)
    faults.record(studio.db, "Movies", KeyError("other"))
    rows = studio.db.all("SELECT * FROM ops_faults ORDER BY n DESC")
    assert [r["n"] for r in rows] == [4, 1] and rows[0]["last"] >= rows[0]["first"] and rows[0]["film_id"] == 3


def test_one_broken_job_does_not_stop_the_others(studio):
    w, done = Watch(studio.db), []

    def bad():
        raise RuntimeError("broken wing")
    assert not w.job("Movies", bad) and w.job("Calendar", lambda: done.append(1)) and done == [1]
    rows = {r["name"]: r for r in studio.db.all("SELECT * FROM ops_jobs")}
    assert rows["Movies"]["ok"] == 0 and rows["Movies"]["last"] is None and rows["Calendar"]["ok"] == 1 and rows["Calendar"]["last"]
    w.job("Movies", lambda: None)
    assert studio.db.one("SELECT * FROM ops_jobs WHERE name='Movies'")["ok"] == 1
    assert studio.db.one("SELECT place FROM ops_faults")["place"] == "Movies"


def test_a_step_that_breaks_is_written_down(studio, monkeypatch):
    from luxe import packs
    i, r = studio.begin(), studio.runner()

    def bad(*a):
        raise RuntimeError("no such file")
    monkeypatch.setattr(packs, "agent", bad)
    r.tick("agent")
    f = studio.db.one("SELECT * FROM ops_faults")
    assert f["place"] == "Step research" and f["film_id"] == i


def test_an_unexpected_fault_is_one_sentence_with_a_number(web, monkeypatch):
    s, c = web

    def bad(*a, **k):
        raise RuntimeError("secret inside: token=abc")
    monkeypatch.setattr(core, "waiting", bad)
    r = c.get("/api/home")
    assert r.status_code == 500 and r.headers["x-request-id"] in r.json()["detail"] and "token" not in r.text
    assert s.db.one("SELECT place,what FROM ops_faults") == {"place": "GET /api/home", "what": "RuntimeError: secret inside: token=[hidden]"}


def test_faults_from_the_page(web):
    s, c = web
    for _ in range(2):
        assert c.post("/api/system/fault", json={"what": "x is undefined", "where": "#/film/3", "detail": "at line 1"}).status_code == 200
    assert s.db.one("SELECT n,place FROM ops_faults") == {"n": 2, "place": "Page #/film/3"}
    assert c.post("/api/system/fault", json={"what": "y" * 9000}).status_code == 400
    assert c.post("/api/system/fault", content=b"[1").status_code == 400 and c.post("/api/system/fault", json={}).status_code == 400


# -- alerts -------------------------------------------------------------------------------------------------
def test_an_alert_is_told_once_and_ends_by_itself(studio, monkeypatch):
    w, told, now = Watch(studio.db), [], time.time()
    monkeypatch.setattr(alerts.shutil, "disk_usage", lambda p: type("U", (), {"free": 500e9})())
    monkeypatch.setattr(alerts.backup, "listing", lambda: [{"at": now - 90 * 3600, "name": "x"}])
    for n in range(3):
        alerts.tick(studio.db, w, told.append, now + n)
    assert told == ["The last backup is 90 hours old."] and [a["level"] for a in alerts.pending(studio.db)] == ["problem"] and alerts.pending(studio.db)[0]["do"]
    monkeypatch.setattr(alerts.backup, "listing", lambda: [{"at": now, "name": "x"}])
    alerts.tick(studio.db, w, told.append, now + 5)
    assert alerts.pending(studio.db) == []
    monkeypatch.setattr(alerts.backup, "listing", lambda: [{"at": now - 90 * 3600, "name": "x"}])
    alerts.tick(studio.db, w, told.append, now + 10)
    assert len(alerts.pending(studio.db)) == 1 and len(told) == 1                       # shown again, but it does not knock again so soon
    alerts.tick(studio.db, w, lambda x: 1 / 0, now + 20)                                 # a notification that fails changes nothing


def test_alerts_for_silence_faults_disk_claude_and_money(studio, monkeypatch):
    s, now = studio, time.time()
    w = Watch(s.db)
    monkeypatch.setattr(alerts.shutil, "disk_usage", lambda p: type("U", (), {"free": 5e9})())
    monkeypatch.setattr(alerts.backup, "listing", lambda: [])
    w.jobs["News collection"] = {"ok": False, "last": now - 3600, "tried": now, "note": ""}
    w.now_running = ("Movies", now - 7200)
    for _ in range(5):
        faults.record(s.db, "Email", "no network", now=now)
    i = s.begin()
    with s.db.tx() as c:
        c.execute("UPDATE claude_limit SET paused=1, kind='down', since=? WHERE id=1", (now - 7200,))
        for _ in range(2):
            c.execute("INSERT INTO ledger(film_id,agent,service,units,usd,at) VALUES(?,'a','b',1,2.4,?)", (i, now))
    monkeypatch.setitem(config.LIMITS, "day_limit_usd", 5.0)
    keys = {k: lvl for k, lvl, *_ in alerts._rules(s.db, w, now)}
    assert keys.pop(next(k for k in keys if k.startswith("fault:"))) == "problem"
    assert keys == {"job:News collection": "problem", "job:Movies": "problem", "disk": "problem", "claude": "problem", "spend:day_limit_usd": "watch"}


# -- money -------------------------------------------------------------------------------------------------
def test_the_day_and_the_month_have_a_limit(studio, monkeypatch):
    s, price = studio, {"voice": 1.0}
    films = [s.begin(due=f"2027-01-{n:02d}") for n in range(1, 5)]
    monkeypatch.setitem(config.LIMITS, "day_limit_usd", 10.0)
    monkeypatch.setitem(config.LIMITS, "month_limit_usd", 12.0)
    s.runner()                                                      # the limits are rules in the database
    core.spend(s.db, films[0], "a", "voice", 5, price)
    core.spend(s.db, films[1], "a", "voice", 4, price)
    with pytest.raises(core.Refused, match="limit of the day"):
        core.spend(s.db, films[2], "a", "voice", 2, price)
    core.spend(s.db, films[2], "a", "voice", 1, price)
    monkeypatch.setitem(config.LIMITS, "day_limit_usd", 100.0)       # a new number counts from the next start
    s.runner()
    with pytest.raises(core.Refused, match="limit of the month"):
        core.spend(s.db, films[3], "a", "voice", 3, price)
    with pytest.raises(core.Refused, match="unknown"):
        core.spend(s.db, films[3], "a", "nobody knows", 1, price)
    assert s.db.one("SELECT SUM(usd) u FROM ledger")["u"] == 10


# -- the page of the system ----------------------------------------------------------------------------------
def test_the_system_answer_has_every_agreed_name(web, monkeypatch):
    s, c = web
    monkeypatch.setitem(config.LIMITS, "alerts", {**config.LIMITS["alerts"], "disk_gb": 0})
    i = s.begin()
    s.drain(s.runner())
    core.decide(s.db, i, s.ver(i, "script")["id"], "rework", [{"text": "Shorter, please"}])
    s.drain(s.runner())
    s.yes(i, "script")
    core.spend(s.db, i, "a", "voice", 2, {"voice": 1.0})
    c.get("/api/home")
    d = c.get("/api/system?days=3").json()
    assert set(d) >= {"state", "sentence", "since", "version", "alerts", "jobs", "queue", "cost", "quality", "speed", "faults", "health", "backup"}
    assert set(d["queue"]) == {"agent", "work", "waiting", "failed"} and set(d["backup"]) == {"last", "copies", "restore_tested"} and d["backup"]["last"] is None
    k = d["cost"]
    assert set(k) == {"today", "month", "day_cap", "month_cap", "film_cap", "days", "by_show", "services", "dear"} and k["today"] == k["month"] == 2 and len(k["days"]) == 3
    assert k["days"][-1]["day"] == time.strftime("%Y-%m-%d") and k["days"][-1]["usd"] == 2 and k["by_show"][0]["show"] == "Grey" and k["dear"][0]["film_id"] == i
    assert set(k["dear"][0]) == {"film_id", "title", "usd", "tokens", "seconds"} and all(set(x) == {"name", "used", "limit", "unit", "note"} for x in k["services"])
    o = d["quality"]["owner"]
    assert o == {"approved_first_time": 0, "decided": 1, "sent_back": 1, "reasons": [{"text": "Shorter, please", "n": 1}]} and d["quality"]["ran"] is None
    assert any(x["name"] == "GET /api/home" and x["n"] == 1 and x["p95"] >= x["p50"] for x in d["speed"])
    assert {x["name"] for x in d["speed"]} >= {"Step: research"} and d["health"]
    assert d["state"] == "good" and d["sentence"] == "Everything works." and d["version"]


def test_the_trace_of_a_film(web):
    s, c = web
    i, _ = s.to_final()
    spans = c.get(f"/api/system/film/{i}").json()["spans"]
    assert set(spans[0]) == {"name", "agent", "kind", "round", "started", "ended", "status", "tokens", "usd", "model", "tries", "error"}
    assert [x["name"] for x in spans][:2] == ["research", "script"] and spans[0]["tokens"] == 100 and spans[0]["status"] == "done"
    assert c.get("/api/system/film/999").status_code == 400


def test_each_claude_call_is_counted_once(studio, monkeypatch):
    s = studio
    i, sink = s.begin(), status.call_sink(s.db)
    Watch(s.db)
    step = s.db.one("SELECT id FROM steps WHERE film_id=?", i)["id"]
    now = time.time()
    base = {"at": now, "model": "opus", "tokens": 70, "usd": .1, "seconds": 3, "ok": True, "error": ""}
    sink({**base, "film_id": i, "step_id": step})
    sink({**base, "film_id": None, "step_id": None})
    with s.db.tx() as c:
        c.execute("INSERT INTO usage(step_id,film_id,at,tokens) VALUES(?,?,?,70)", (step, i, now))
    assert status._cost(s.db, 1, now)["days"][0]["tokens"] == 140 and status.trace(s.db, i)["spans"][0]["model"] == "opus"


def test_the_evals_run_in_the_background_and_are_kept(web):
    s, c = web
    assert c.post("/api/system/evals").json() == {"started": True}
    for _ in range(300):
        if (q := c.get("/api/system").json()["quality"])["ran"]:
            break
        time.sleep(.2)
    assert q["total"] == q["passed"] >= 70 and len(q["groups"]) == 10 and len(q["history"]) == 1, [g["wrong"] for g in q["groups"]]


def test_a_rule_that_lets_a_bad_sample_through_is_noticed(monkeypatch):
    monkeypatch.setattr(core, "script_problems", lambda s: [])
    r = evals.run()
    g = next(g for g in r["groups"] if g["name"] == "Facts with sources")
    assert g["passed"] == g["total"] - 3 and "should be refused" in g["note"]


# -- how long a task is -------------------------------------------------------------------------------------
def test_long_material_is_shortened_in_order_and_the_rules_never():
    P = claude.Part
    parts = [P("rules", ["RULE " * 50]), P("history", [f"old{n} " + "h " * 300 for n in range(5)]), P("outside", [f"page{n} " + "o " * 300 for n in range(5)]), P("script", ["SCRIPT " * 50]), P("comments", ["COMMENT"])]
    whole = claude.tokens(claude.fit(parts, 10**6))
    a = claude.fit(parts, whole - 300)
    assert "old0" not in a and "old4" in a and "page4" in a and "older item(s) left out" in a
    b = claude.fit(parts, whole - 1300)
    assert "old4" not in b and "page0" in b and "page4" not in b and b.count("RULE") == 50 and b.count("SCRIPT") == 50 and "COMMENT" in b
    assert claude.tokens(b) <= whole - 1300
    with pytest.raises(claude.TooLong, match="never shortened"):
        claude.fit(parts, 100)
    assert len(parts[1].items) == 5                                  # the caller's own list is not changed


def test_a_task_that_is_too_long_or_has_wrong_tools_is_never_sent(monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("Claude was started"))
    assert "too long" in claude.run("x" * 900_000).error
    assert "never both" in claude.run("x", tools="WebFetch,Read").error and "may not use Bash" in claude.run("x", tools="Bash").error


def test_backup_is_checked_and_goes_to_a_second_place(web, monkeypatch, tmp_path):
    s, _ = web
    s.begin()
    monkeypatch.setitem(config.LIMITS, "backup_second_folder", str(tmp_path / "disk" / "LUXE"))
    assert backup.run(s.db).exists() and not (tmp_path / "disk").exists()                # the disk is not there: nothing is invented
    (tmp_path / "disk").mkdir()
    p = backup.run(s.db)
    assert (tmp_path / "disk" / "LUXE" / p.name).read_bytes() == p.read_bytes() and backup.check(p)["films"] == 1
    p.write_bytes(p.read_bytes()[:-400])
    with pytest.raises(Exception):
        backup.check(p)


def test_a_damaged_backup_never_replaces_a_good_one(web, monkeypatch):
    s, _ = web
    good = backup.run(s.db).read_bytes()
    monkeypatch.setattr(backup, "check", lambda p: {"films": 99})
    with pytest.raises(RuntimeError):
        backup.run(s.db)
    assert (backup.folder() / backup.listing()[0]["name"]).read_bytes() == good


def test_only_the_last_fourteen_backups_stay(web):
    s, _ = web
    for n in range(1, 20):
        (backup.folder() / f"luxe_2020-01-{n:02d}.zip").write_bytes(b"x")
    backup.run(s.db)
    names = [b["name"] for b in backup.listing()]
    assert len(names) == backup.KEEP == 14 and names[-1] == "luxe_2020-01-07.zip"


def test_the_rented_graphics_card_is_watched(studio, tmp_path, monkeypatch):
    import json
    import time

    from luxe import config
    from luxe.ops import alerts, gpu
    monkeypatch.setattr(config, "DATA", tmp_path)
    d, now = tmp_path / "motion", time.time()
    d.mkdir(exist_ok=True)
    say = lambda: [x[0] for x in alerts._rules(studio.db, None, now) if x[0] == "gpu"]
    assert gpu.colab(now)["state"] == "never" and not say()
    run = {"at": now, "job": "film1", "machine": "A100", "units_at_most": 3, "ended": "done", "stopped": True}
    (d / "units.jsonl").write_text(json.dumps(run) + "\nbroken\n")
    assert gpu.colab(now)["state"] == "off" and not say()
    live = {"seen": now - 5, "since": now - 3600, "machine": "A100", "job": "film2", "rate": 9.6, "most": 25, "total": 4, "made": 1}
    (d / "live.json").write_text(json.dumps(live))
    c = gpu.colab(now)
    assert (c["state"], c["units_now"], c["sentence"]) == ("working", 9.6, "1 of 4 shots are made.") and not say()
    (d / "live.json").write_text(json.dumps({**live, "seen": now - 900}))
    assert gpu.colab(now)["state"] == "lost" and say()                          # the Mac was closed or the app was stopped: the machine may still cost units
    (d / "live.json").unlink()
    (d / "units.jsonl").write_text(json.dumps({**run, "stopped": False}))
    assert gpu.colab(now)["state"] == "check" and say()
