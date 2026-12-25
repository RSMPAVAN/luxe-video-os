"""The post pack: inside every platform's limit, true to the film, and his own words stay his."""
import time

import pytest
from fastapi.testclient import TestClient

import small
from luxe import claude, config, core, ff, server
from luxe.wings import postpack, requests


def text(p, k):
    return next(x for x in p["copy"] if x["id"] == k)


def test_a_finished_film_gets_its_whole_pack(studio, monkeypatch):
    small.answers(monkeypatch)
    i = small.ready(studio, wide=True)
    monkeypatch.setattr(postpack._worker, "go", lambda job, *a: job(*a))
    postpack.tick(studio.db)
    p = postpack.view(studio.db, i)
    assert p["state"] == "ready" and p["in_use"] and [x["id"] for x in p["copy"]] == ["title", "summary", *postpack.PLATFORMS, "hashtags"]
    assert text(p, "instagram")["text"].endswith("#Kukka #TeluguStory #Pilli") and p["films"]["16:9"] and not p["films"]["note"]
    from PIL import Image
    assert {k: Image.open(config.DATA / v).size for k, v in p["files"]["covers"].items()} == {"9:16": (1080, 1920), "16:9": (1280, 720)}
    folder = core.release_folder({**studio.film(i)})
    assert (folder / "post pack" / "Instagram caption.txt").exists() and len(list(folder.glob("*.mp4"))) == 2
    assert p["clips"] == [] and "long films" in p["clips_note"]
    n = len(studio.db.all("SELECT * FROM packs"))
    postpack.tick(studio.db)                                  # nothing is made twice
    assert len(studio.db.all("SELECT * FROM packs")) == n


def test_one_shape_only_is_said(studio, monkeypatch):
    small.answers(monkeypatch)
    i = small.ready(studio)
    assert "16:9 film was not made" in postpack.make(studio.db, i)["films"]["note"]


def test_limits_are_kept_by_code():
    long = "తెలుగు మాట " * 900
    t = postpack.fitted({**{k: long for k in small.TEXTS}, "hashtags": ["#a1", "#b1", "#c1", "#d1", "#e1", "#f1"], "youtube": long + "<b>"})
    for k in ("title", "summary", *postpack.PLATFORMS):
        n, most = postpack.size(k, t[k])
        assert n <= most
    assert len(t["hashtags"]) == 5 and t["instagram"].count("#") == 5 and "<" not in t["youtube"] and len(t["youtube"].encode()) <= 5000


def test_telugu_letters_stay_whole_in_hashtags():
    assert postpack.tidy_tags(["#షాంపూ సాచెట్", "Rain!"]) == ["#షాంపూసాచెట్", "#Rain"]
    t = postpack.fitted({**small.TEXTS, "instagram": "చూడండి #కుక్క #పిల్లి"})
    assert t["instagram"].count("#") == 3 and t["instagram"].startswith("చూడండి\n")


def test_a_number_that_is_not_in_the_film_is_written_again_then_refused(studio, monkeypatch):
    bad = {**small.TEXTS, "title": "500 కుక్కలు"}
    seen = small.answers(monkeypatch, claude.Reply(ok=True, data=dict(bad)))
    i = small.ready(studio)
    assert "500" not in text(postpack.make(studio.db, i), "title")["text"] and "500" in seen[1]
    small.answers(monkeypatch, texts=bad)
    with pytest.raises(RuntimeError, match="500"):
        postpack.make(studio.db, i, 1)


def test_never_say_also_counts_for_the_post(studio, monkeypatch):
    small.answers(monkeypatch)
    i = small.ready(studio)
    with studio.db.tx() as c:
        requests.put(c, i, {"never_say": ["కుక్క"]})
    with pytest.raises(RuntimeError, match="never be said"):
        postpack.make(studio.db, i)


def test_his_words_stay_when_the_pack_is_written_again(studio, monkeypatch):
    small.answers(monkeypatch)
    i, w = small.ready(studio), TestClient(server.create(studio.db, background=False))
    postpack.make(studio.db, i)
    assert w.post(f"/api/pack/{i}", json={"texts": {"title": "Naa title"}}).json()["copy"][0]["yours"]
    assert "too long" in w.post(f"/api/pack/{i}", json={"texts": {"title": "x" * 101}}).json()["detail"]
    assert "5 hashtags" in w.post(f"/api/pack/{i}", json={"texts": {"instagram": "#a1 #b1 #c1 #d1 #e1 #f1"}}).json()["detail"]
    w.post(f"/api/pack/{i}/again", json={})
    assert postpack.one(studio.db)
    assert text(postpack.view(studio.db, i), "title")["text"] == "Naa title"
    w.post(f"/api/pack/{i}/again", json={"reset": ["title"]})
    postpack.one(studio.db)
    assert text(postpack.view(studio.db, i), "title")["text"] == small.TEXTS["title"]


def test_another_hook_gives_another_pack(studio, monkeypatch):
    seen = small.answers(monkeypatch)
    i, w = small.ready(studio), TestClient(server.create(studio.db, background=False))
    postpack.make(studio.db, i)
    assert w.post(f"/api/pack/{i}/hook", json={"hook": 9}).status_code == 400
    assert w.post(f"/api/pack/{i}/hook", json={"hook": 2}).json()["state"] == "waiting"
    postpack.one(studio.db)
    p = postpack.view(studio.db, i)
    assert p["hook"] == 2 and p["in_use"] and p["state"] == "ready" and "hook 2" in seen[-1] and "Earlier posts" in seen[-1]


def test_labels_that_must_be_on_stay_on(studio, monkeypatch):
    from luxe.wings import encounter
    monkeypatch.setattr(encounter, "allowed", lambda *a: "")
    f = {"kind": "film", "format": "podcasts"}
    assert postpack.settings_for(f, {}, {})["ai_label"]["must"] and postpack.settings_for({**f, "format": "brand"}, {}, {})["paid"]["must"]
    assert postpack.settings_for({**f, "format": "brand"}, {}, {"realistic": True})["ai_label"]["must"] and not postpack.settings_for({**f, "format": "animals"}, {}, {})["ai_label"]["on"]
    small.answers(monkeypatch)
    i = small.ready(studio)
    postpack.make(studio.db, i)
    with studio.db.tx() as c:
        c.execute("UPDATE packs SET settings=? WHERE film_id=?", ('{"ai_label":{"on":true,"must":true,"why":"Real."}}', i))
    with pytest.raises(core.Refused, match="must stay on"):
        postpack.edit(studio.db, i, 0, {}, {"ai_label": False})


def test_the_claude_limit_pauses_and_is_not_a_fault(studio, monkeypatch):
    small.answers(monkeypatch, claude.Reply(limited=True, resets_at=time.time() + 1000, limit_kind="five_hour"))
    i = small.ready(studio)
    with studio.db.tx() as c:
        postpack.want(c, i, 0)
    postpack.one(studio.db)
    r = studio.db.one("SELECT * FROM packs")
    assert r["state"] == "waiting" and r["tries"] == 0 and r["next_try"] > time.time() + 1000 and studio.db.one("SELECT paused FROM claude_limit")["paused"]
    assert not postpack.one(studio.db) and "Claude limit" in postpack.view(studio.db, i)["sentence"]


def test_three_failures_stop_and_ask_for_him(studio, monkeypatch):
    small.answers(monkeypatch, *[claude.Reply(error="broken")] * 3)
    i = small.ready(studio)
    with studio.db.tx() as c:
        postpack.want(c, i, 0)
    for _ in range(3):
        with studio.db.tx() as c:
            c.execute("UPDATE packs SET next_try=0")
        postpack.one(studio.db)
    assert postpack.view(studio.db, i)["state"] == "failed" and "broken" in postpack.waiting(studio.db)[0]["what"]


def test_clips_are_whole_lines_and_the_right_length():
    lines = [{"line": n, "t0": n * 5.0, "t1": n * 5.0 + 5} for n in range(1, 25)]
    c = lambda a, b: {"first_line": a, "last_line": b, "hook": "h", "why": "w"}
    got = postpack.good_clips([c(2, 6), c(5, 9), c(10, 10), c(12, 24), c(9, 7), c(99, 3), c(12, 15)], lines)
    assert [(x["t0"], x["t1"]) for x in got] == [(10, 35), (60, 80)]


def test_long_films_get_clips_and_short_ones_never(studio, monkeypatch):
    clips = claude.Reply(ok=True, data={"clips": [{"first_line": 2, "last_line": 3, "hook": "చూడండి", "why": "Strong end."}]})
    small.answers(monkeypatch, claude.Reply(ok=True, data=dict(small.TEXTS)), clips)
    monkeypatch.setattr("luxe.wings.movies.allowed", lambda *a: "", raising=False)
    i = small.ready(studio, show="reviews", fmt="movie_reviews", seconds=70)
    p = postpack.make(studio.db, i)
    assert len(p["clips"]) == 1 and abs(ff.info(config.DATA / p["clips"][0]["file"])["seconds"] - 28) < .2
    tl = lambda t: {"timeline": [{"t1": t}]}
    assert not postpack.wants_clips({"format": "brand", "kind": "film"}, tl(60)) and not postpack.wants_clips({"format": "animals", "kind": "film"}, tl(200)) and postpack.wants_clips({"format": "news", "kind": "bulletin"}, tl(100))


def test_no_pack_before_his_yes(studio, monkeypatch):
    small.answers(monkeypatch)
    i = small.written(studio)
    studio.yes(i, "script")
    small.finish(studio, i)
    with pytest.raises(core.Refused, match="after you approve"):
        postpack.make(studio.db, i)


def test_a_brand_label_stands_in_every_caption():
    t = postpack.fitted(small.TEXTS, "Paid promotion with Asha")
    assert all("Paid promotion with Asha" in t[k] for k in postpack.PLATFORMS)


def test_linked_parts_carry_their_number_and_point_to_the_next(studio, monkeypatch):
    seen = small.answers(monkeypatch)
    i = small.ready(studio, part=1, parts=3, topic="Sachet")
    p = postpack.make(studio.db, i)
    assert text(p, "title")["text"].endswith("| భాగం 1/3") and all("భాగం 2/3" in text(p, k)["text"] for k in postpack.PLATFORMS) and p["part"]["number"] == 1 and "భాగం 1/3" in seen[-1]
    assert "చివరి భాగం" in postpack.part_words(studio.db, {"show": "x"}, {"part": 3, "parts": 3})[1] and postpack.part_words(studio.db, {"show": "x"}, {}) == ("", "")
    long = postpack.fitted({**small.TEXTS, "title": "మాట " * 60}, part=("భాగం 1/3", "x"))
    assert len(long["title"]) <= 100 and long["title"].endswith("భాగం 1/3")
