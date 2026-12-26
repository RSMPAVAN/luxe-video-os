"""Claude's limits: nothing is lost, nothing is done twice."""
import json

import pytest

from luxe import claude, core
from luxe.runner import AFTER_RESET, NO_TIME_GIVEN, ORDER, usage


def limited(kind=None, resets=None):
    w = {kind: {"utilization": 1, "resetsAt": resets, "status": "rejected"}} if kind else {}
    return claude.Reply(error="You've hit your session limit", limited=True, limit_kind=kind, resets_at=resets, windows=w)


def test_two_limits_and_a_restart_in_the_middle_of_a_film(studio):
    s, i, r = studio, studio.begin(), studio.runner()
    assert r.tick("agent")                                            # research is done
    s.fake.first = [limited("five_hour", s.t + 3600), limited("seven_day", s.t + 3600 + 90000)]
    r.tick("agent")                                                   # the script step meets the 5-hour limit
    lim, n = r.limit(), len(s.fake.calls)
    assert lim["paused"] and lim["kind"] == "five_hour" and lim["next_try"] == lim["resets_at"] + AFTER_RESET == s.t + 3720
    r = s.runner()                                                    # restart during the wait
    s.t += 3719
    assert not r.tick("agent") and len(s.fake.calls) == n
    s.t += 1
    r.tick("agent")                                                   # two minutes after the reset: now the weekly limit
    lim = r.limit()
    assert lim["kind"] == "seven_day" and lim["waits"] == 2 and len(s.fake.calls) == n + 1
    r = s.runner()
    s.t = lim["next_try"]
    s.drain(r)
    assert s.status(i) == "script_wait" and not r.limit()["paused"]
    s.yes(i, "script")
    s.drain(r)
    assert s.status(i) == "final_wait"
    steps = s.db.all("SELECT * FROM steps WHERE film_id=?", i)
    assert len(steps) == 7 and all(x["status"] == "done" and x["tries"] == 1 for x in steps)
    assert sum("Give 3 simple" in c for c in s.fake.calls) == 1
    assert s.ver(i, "script")["number"] == s.ver(i, "final")["number"] == 1


def test_work_without_claude_continues_during_a_limit(studio):
    s, i, r = studio, studio.begin(), studio.runner()
    s.drain(r)
    s.yes(i, "script")
    j = s.begin(due="2027-01-01")
    s.fake.first = [limited("five_hour", s.t + 3600)]
    r.tick("agent")
    s.drain(r)
    done = {x["name"] for x in s.db.all("SELECT name FROM steps WHERE film_id=? AND status='done'", i)}
    assert {"voice", "shots", "edit", "checks"} <= done and "score" not in done and s.status(j) == "writing"


def test_without_a_reset_time_one_small_task_every_half_hour(studio):
    s, _, r = studio, studio.begin(), studio.runner()
    s.fake.first = [limited()]
    r.tick("agent")
    for _ in range(3):
        n = len(s.fake.calls)
        s.t += NO_TIME_GIVEN - 1
        assert not r.tick("agent") and len(s.fake.calls) == n
        s.fake.first = [limited()]
        s.t += 1
        assert not r.tick("agent") and s.fake.calls[n:] == ["probe"]
    n = len(s.fake.calls)
    s.t += NO_TIME_GIVEN
    assert r.tick("agent") and s.fake.calls[n] == "probe" and len(s.fake.calls) == n + 2


def test_killed_in_the_middle_of_a_step(studio):
    s, i, r = studio, studio.begin(), studio.runner()
    r.tick("agent")
    with s.db.tx() as c:
        c.execute("UPDATE steps SET status='running' WHERE film_id=? AND name='script'", (i,))
    s.drain(s.runner())
    assert s.status(i) == "script_wait" and len(s.fake.calls) == 2


def test_order_news_rework_nearest_date_then_the_rest(studio):
    s = studio
    rework, r = s.begin(due="2027-03-01"), s.runner()
    s.drain(r)
    core.decide(s.db, rework, s.ver(rework, "script")["id"], "rework", [{"text": "shorter"}])
    post, far, near = s.begin(kind="post", due=None), s.begin(due="2027-02-01"), s.begin(due="2027-01-01")
    news = s.begin(kind="bulletin", due="2027-01-01 21:00")
    got = []
    while x := s.db.one(ORDER, "agent", s.t, s.t):
        got.append(x["film_id"])
        with s.db.tx() as c:
            c.execute("UPDATE steps SET status='done' WHERE film_id=?", (x["film_id"],))
    assert got == [news, rework, near, far, post]


def test_a_step_that_keeps_failing_blocks_only_its_film(studio):
    s = studio
    i, j = s.begin(due="2027-01-01"), s.begin(due="2027-01-02")
    s.fake.first = [claude.Reply(error="bad")] * 3
    s.drain(s.runner())
    assert s.status(i) == "blocked" and "3 different tries did not work" in s.film(i)["blocked_why"] and s.status(j) == "script_wait"


def test_reading_claudes_messages():
    ev = lambda **k: json.dumps({"type": "rate_limit_event", "rate_limit_info": k})
    res = lambda **k: json.dumps({"type": "result", "subtype": "success", **k})
    ok = claude.read([ev(status="allowed", isUsingOverage=False, unifiedWindows={"five_hour": {"utilization": .36}}), res(is_error=False, result="ok", total_cost_usd=.1)])
    assert ok.ok and not ok.limited and ok.windows["five_hour"]["utilization"] == .36
    bad = claude.read([ev(status="rejected", resetsAt=5, rateLimitType="seven_day"), json.dumps({"type": "assistant", "error": "rate_limit"}),
                       res(is_error=True, result="You've hit your weekly limit", api_error_status=429)])
    assert (bad.ok, bad.limited, bad.limit_kind, bad.resets_at) == (False, True, "seven_day", 5)
    paid = claude.read([ev(status="allowed", isUsingOverage=True, resetsAt=9, rateLimitType="five_hour"), res(is_error=False, result="x")])
    assert paid.limited and paid.ok                                   # the answer is kept, but work stops: credits are never used
    assert claude.read([]).error


def test_usage_is_counted(studio):
    i, _ = studio.to_final()
    u = usage(studio.db, i)
    assert u["steps"] == 3 and u["tokens"] == 300 and u["five_hour"] == pytest.approx(.02)


def test_a_missing_claude_program_waits_and_costs_no_try(studio):
    s, i = studio, studio.begin()
    s.fake.first = [claude.Reply(error="Claude could not be started: not found")] * 5
    r = s.runner()
    for _ in range(5):
        assert r.tick("agent") is False
    s.drain(r)
    assert s.status(i) == "script_wait" and s.db.one("SELECT tries FROM steps WHERE film_id=? AND name='research'", i)["tries"] == 1


def test_claude_is_down_nothing_is_lost_and_the_pauses_grow(studio):
    s, i, r = studio, studio.begin(), studio.runner()
    down = lambda: claude.Reply(error="API Error: 529 Overloaded", trouble="down")
    s.fake.first = [down()]
    assert r.tick("agent")
    waits = []
    for _ in range(6):                                                # more often than a step has tries
        lim, n = r.limit(), len(s.fake.calls)
        assert lim["paused"] and lim["kind"] == "down" and "Nothing is lost" in claude.sentence(lim)
        waits.append(lim["next_try"] - s.t)
        s.t = lim["next_try"] - 1
        assert not r.tick("agent") and len(s.fake.calls) == n
        s.t += 1
        s.fake.first = [down()]
        assert not r.tick("agent") and s.fake.calls[n:] == ["probe"]  # one small question, never the queue
    assert waits == [60, 120, 300, 900, 1800, 1800]
    s.t = r.limit()["next_try"]
    s.drain(s.runner())                                               # also after a restart
    assert s.status(i) == "script_wait" and not r.limit()["paused"] and claude.sentence(r.limit()) == ""
    assert all(x["tries"] == 1 for x in s.db.all("SELECT tries FROM steps WHERE film_id=?", i))
    s.fake.first = [down()]
    s.begin(due="2027-01-20")
    r.tick("agent")
    assert r.limit()["next_try"] - s.t == 60                          # the next trouble starts small again


def test_a_task_that_is_always_too_slow_stops_after_three_tries(studio):
    s, i, r = studio, studio.begin(), studio.runner()
    for n in range(3):
        if n:
            s.t = r.limit()["next_try"]
        s.fake.first = [*([claude.Reply(ok=True)] if n else []), claude.Reply(error="Claude took too long", trouble="slow")]
        r.tick("agent")
    assert s.status(i) == "blocked"


def test_a_work_step_that_asked_claude_in_vain_keeps_its_tries(studio, monkeypatch):
    from luxe import packs
    s, i, r = studio, studio.begin(), studio.runner()
    s.drain(r)
    s.yes(i, "script")
    real, n = packs.work, [0]

    def work(*a):
        n[0] += 1
        if n[0] <= 5:
            claude._here.trouble = "down"                             # what claude.run leaves behind
            raise RuntimeError("API Error: 529 Overloaded")
        return real(*a)
    monkeypatch.setattr(packs, "work", work)
    for _ in range(5):
        assert r.tick("work")
        s.t += 2000
    assert s.status(i) == "producing" and s.db.one("SELECT MAX(tries) t FROM steps WHERE film_id=? AND kind='work'", i)["t"] == 0


@pytest.mark.parametrize("error,status,kind", [("API Error: 529 Overloaded", 529, "down"), ("Connection error.", None, "down"), ("Internal server error", 500, "down"), ("Please run /login", 401, "signed_out"),
                                               ("OAuth token has expired", None, "signed_out"), ("Claude's answer did not have the agreed shape", None, ""), ("Prompt is too long", 400, "")])
def test_what_is_claudes_fault_and_what_is_not(error, status, kind):
    r = claude.read([json.dumps({"type": "result", "is_error": True, "result": error, "api_error_status": status})])
    assert r.trouble == kind and not r.limited
