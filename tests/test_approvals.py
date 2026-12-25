"""One list of everything that waits, and four answers that can not be mixed up."""
import json

import pytest
from fastapi.testclient import TestClient

import small
from luxe import core, server
from luxe.wings import approvals, brand, daily, encounter


def web(s):
    return TestClient(server.create(s.db, background=False))


def test_the_list_says_what_why_what_a_yes_starts_and_when(studio, monkeypatch):
    i = small.written(studio)
    monkeypatch.setattr(daily, "waiting", lambda db: [{"title": "Pick", "what": "Pick one of 5 guests", "link": "#/encounter/1", "since": 1}], raising=False)
    r = web(studio).get("/api/approvals").json()
    x = r["films"][0]
    assert x["film_id"] == i and x["what"] == "Script" and x["why_it_waits"] and "film is made" in x["yes_starts"] and x["due"] == "2027-01-15" and x["actions"] == ["approve", "reject", "edit", "stop"]
    assert {"wing": "daily", "title": "Pick", "what": "Pick one of 5 guests", "link": "#/encounter/1", "since": 1} in r["other"] and r["count"] == 1 + len(r["other"])


def test_a_broken_wing_is_named_and_hides_nothing(studio, monkeypatch):
    small.written(studio)
    monkeypatch.setattr(daily, "waiting", lambda db: 1 / 0, raising=False)
    r = web(studio).get("/api/approvals").json()
    assert len(r["films"]) == 1 and any(x["wing"] == "daily" and "could not be read" in x["what"] for x in r["other"])


def test_reject_needs_a_comment_and_sends_it_back(studio):
    i, w = small.written(studio), web(studio)
    v = studio.ver(i, "script")["id"]
    assert "Stop" in w.post(f"/api/approvals/{i}", json={"action": "reject", "version_id": v}).json()["detail"] and studio.status(i) == "script_wait"
    assert w.post(f"/api/approvals/{i}", json={"action": "reject", "version_id": v, "comments": [{"line": 2, "text": "funnier"}]}).status_code == 200
    assert studio.status(i) == "writing" and studio.db.one("SELECT text FROM comments")["text"] == "Line 2: funnier"


def test_stop_for_good_is_a_separate_confirmed_action(studio):
    i, w = small.written(studio), web(studio)
    b = {"action": "stop", "version_id": studio.ver(i, "script")["id"]}
    assert w.post(f"/api/approvals/{i}", json=b).status_code == 400 and studio.status(i) == "script_wait"
    assert w.post(f"/api/approvals/{i}", json={**b, "confirm": True}).status_code == 200 and studio.status(i) == "rejected"
    assert studio.ver(i, "script")


def test_his_edit_is_used_as_it_is_and_the_old_version_stays(studio):
    i, w = small.written(studio), web(studio)
    v = studio.ver(i, "script")["id"]
    assert "voice reads" in w.post(f"/api/approvals/{i}", json={"action": "edit", "version_id": v, "lines": [{"id": 1, "te": "kotta"}]}).json()["detail"]
    w.post(f"/api/approvals/{i}", json={"action": "edit", "version_id": v, "lines": [{"id": 1, "te": "Naa maata", "te_script": "నా మాట", "camera": "close"}]})
    d = w.get(f"/api/approvals/{i}").json()
    assert d["script"]["lines"][0]["te_script"] == "నా మాట" and d["script"]["lines"][0]["camera"] == "close" and [x["number"] for x in d["versions"]] == [2, 1] and studio.status(i) == "script_wait"


def test_words_of_a_finished_film_can_be_edited_and_the_script_needs_a_new_yes(studio):
    i = small.written(studio)
    studio.yes(i, "script")
    small.finish(studio, i)
    d = web(studio).get(f"/api/approvals/{i}").json()
    approvals.decide(studio.db, i, {"action": "edit", "version_id": d["script_version_id"], "lines": [{"id": 1, "te": "b", "te_script": "బి"}]})
    assert studio.status(i) == "script_wait"


@pytest.mark.parametrize("fmt,wing,kind", [("podcasts", encounter, "final"), ("brand", brand, "script"), ("brand", brand, "final")])
def test_guest_and_brand_rules_are_asked_before_a_yes_counts(studio, monkeypatch, fmt, wing, kind):
    """A living guest is asked with the approved script, so for a guest the check begins at the film. Triggers in the encounter wing hold everything in between."""
    i = small.written(studio, show="other", fmt=fmt)
    if kind == "final":                                       # only the status matters here: the wings' own triggers are tested in their files
        c = studio.db.connect()
        for t in [r["name"] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND (name LIKE 'encounter%' OR name LIKE 'brand%')")]:
            c.execute(f"DROP TRIGGER {t}")
        c.close()
        monkeypatch.setattr(wing, "allowed", lambda db, i, *a: "")
        studio.yes(i, "script")
        small.finish(studio, i)
    n = len(studio.db.all("SELECT * FROM approvals"))
    monkeypatch.setattr(wing, "allowed", lambda db, i, *a: "No permission yet.")
    with pytest.raises(core.Refused, match="No permission"):
        studio.yes(i, kind)
    assert len(studio.db.all("SELECT * FROM approvals")) == n and studio.status(i) == f"{kind}_wait"
    x = approvals.entry(studio.db, {"id": i})
    assert x["blocked_by"] == "No permission yet." and "approve" not in x["actions"] and "reject" in x["actions"]
    monkeypatch.delattr(wing, "allowed")                      # a check that is missing counts as a no
    with pytest.raises(core.Refused):
        studio.yes(i, kind)


def test_never_say_is_shown_first(studio):
    from luxe.wings import requests
    i = small.written(studio)
    with studio.db.tx() as c:
        requests.put(c, i, {"never_say": ["kukka"], "must_say": ["Hyderabad"]})
    x = approvals.entry(studio.db, {"id": i})["look_first"]
    assert any("Line 2" in y for y in x) and any("Hyderabad" in y for y in x)


def test_wide_file_changed_after_approval_is_never_released(studio):
    from luxe import config
    i = small.written(studio)
    studio.yes(i, "script")
    small.finish(studio, i, wide=True)
    m = json.loads(studio.ver(i, "final")["meta"])
    (config.DATA / m["editions"]["16:9"]).write_bytes(b"x")
    with pytest.raises(core.Refused, match="16:9"):
        studio.yes(i, "final")
    assert studio.status(i) == "final_wait"


def test_a_movie_review_brings_its_second_look_and_its_hour(studio, monkeypatch):
    from luxe.wings import movies, rerelease
    monkeypatch.setattr(movies, "second_look", lambda db, i: {"same": False, "sentence": "The talk changed."})
    monkeypatch.setattr(movies, "release_at", lambda db, i: 1_800_000_000.0)
    i = small.written(studio, show="reviews", fmt="movie_reviews")
    x = approvals.entry(studio.db, {"id": i})
    assert x["look_first"] == ["The talk changed."] and x["release_at"] == 1_800_000_000.0
    assert rerelease.calendar(studio.db, "2027-01-15", "2027-01-15")["days"][0]["items"][0]["time"] == "13:30"
