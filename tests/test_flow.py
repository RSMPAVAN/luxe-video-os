import json

import pytest

from luxe import core


def test_a_comment_at_one_time_changes_only_that_shot(studio):
    s = studio
    i, r = s.to_final()
    v1, n = s.ver(i, "final"), len(s.fake.calls)
    a = json.loads(v1["meta"])["timeline"]
    with pytest.raises(core.Refused, match="comment"):
        core.decide(s.db, i, v1["id"], "rework")
    core.decide(s.db, i, v1["id"], "rework", [{"t": a[1]["t0"] + 1, "text": "bigger"}])
    s.drain(r)
    v2 = s.ver(i, "final")
    b = json.loads(v2["meta"])["timeline"]
    assert [x["shot"] for x, y in zip(a, b) if x["sha256"] != y["sha256"]] == [2]
    assert v2["change_plan"].startswith("Made again: shot 2.") and s.status(i) == "final_wait"
    assert len(s.fake.calls) == n + 1                                 # only the score was asked again
    with pytest.raises(core.Refused, match="newer"):
        core.decide(s.db, i, v1["id"], "approve")


def test_a_comment_on_words_goes_back_to_the_script(studio):
    s = studio
    i, r = s.to_final()
    core.decide(s.db, i, s.ver(i, "final")["id"], "rework", [{"t": 3, "text": "say it simply", "changes_words": True}])
    assert s.status(i) == "writing"
    s.drain(r)
    assert s.status(i) == "script_wait" and s.ver(i, "script")["number"] == 2 and "say it simply" in s.fake.calls[-1]


def test_reject_closes_the_item_and_keeps_everything(studio):
    s, i = studio, studio.begin()
    s.drain(s.runner())
    core.decide(s.db, i, s.ver(i, "script")["id"], "reject")
    assert s.status(i) == "rejected" and s.ver(i, "script")


def test_list_shows_news_first_then_oldest(studio):
    s = studio
    a, b, n = s.begin(), s.begin(), s.begin(kind="bulletin", due="2027-01-15 09:00")
    s.drain(s.runner())
    assert [x["id"] for x in core.waiting(s.db)] == [n, a, b]


def test_older_bulletin_expires_only_when_the_newer_is_ready(studio):
    s = studio
    old, r = s.to_final(kind="bulletin", due="2027-01-15 09:00")
    new = s.begin(kind="bulletin", due="2027-01-15 21:00")
    s.drain(r)
    assert s.status(old) == "final_wait"
    s.yes(new, "script")
    s.drain(r)
    assert s.status(old) == "expired" and s.status(new) == "final_wait"
    with pytest.raises(core.Refused):
        s.yes(old, "final")


def test_english_follows_telugu_and_needs_its_own_yes(studio):
    s = studio
    with s.db.tx() as c:
        row = c.execute("INSERT INTO calendar_rows(date,show,languages,platforms) VALUES('2027-01-15','grey','Telugu+English','YouTube')").lastrowid
    i, r = s.to_final(row=row)
    s.yes(i, "final")
    s.drain(r)
    en = s.db.one("SELECT * FROM films WHERE parent_id=?", i)
    assert en["language"] == "en" and en["status"] == "final_wait"
