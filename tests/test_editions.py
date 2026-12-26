"""Both shapes of a film, silent lines, the hook, and subtitles that keep off faces. The models are replaced; ffmpeg is real."""
import json

import pytest
from PIL import Image

from luxe import checks, core, editions as e, ff, production as p
from test_production import KNOWN, NONE, ANIMALS, SCRIPT, film, plan, shot  # noqa: F401 (film is a fixture)


def start(s, i, script):
    """The film of the fixture with another script, approved by the owner."""
    with s.db.tx() as c:
        c.execute("INSERT INTO films(kind,show,title,language,due,status,since) VALUES('film','farm','T2','te','2099-01-02','planned',0)")
        n = c.execute("SELECT MAX(id) FROM films").fetchone()[0]
        core.script_ready(c, n, script)
    s.yes(n, "script")
    return n


def test_both_shapes_pass_every_check(film):
    s, seen = film
    i = seen["id"]
    s.yes(i, "script")
    s.drain(s.runner())
    v = s.ver(i, "final")
    assert s.status(i) == "final_wait", s.film(i)["blocked_why"]
    m, names = json.loads(v["meta"]), {x["check"]: x["ok"] for x in json.loads(v["checks"])}
    assert set(m["editions"]) == {"9:16", "16:9"} and m["editions"]["9:16"] == v["path"]
    for shape, path in m["editions"].items():
        x = ff.info(p.DATA / path)
        assert (x["w"], x["h"]) == e.SIZE[shape]
    assert all(names.values()) and {"outro", "studio mark", "wide film: outro", "wide film: studio mark", "wide film: loudness", "starts with the hook"} <= set(names)
    assert "te_" not in json.dumps(seen["cast"]) and seen["said"][0]["feeling"] == "excited"
    # shot 3 is a close-up: its words stand high on the phone, where they would cover the mouth, and low on the wide film
    high = {sh: {round(w["until"], 2) for w in ws if w["high"]} for sh, ws in seen["words"].items()}
    assert len(high["9:16"]) == 1 and not high["16:9"]
    # the words of a line are gone when its pictures are gone
    end = {t["line"]: t["t1"] for t in m["timeline"]}
    assert {w["until"] for w in seen["words"]["9:16"]} == set(end.values())


def test_the_wide_check_sees_a_missing_outro_and_mark(film, tmp_path):
    s, seen = film
    s.yes(seen["id"], "script")
    s.drain(s.runner())
    from luxe.runner import output
    o, cache = output(s.db, seen["id"], "edit"), tmp_path / "c"
    cache.mkdir()
    clean = p.DATA / o["wide_clean"]
    assert not {x["check"]: x["ok"] for x in e.check(clean, clean, e.WIDE, cache)}["wide film: studio mark"]
    cut = tmp_path / "cut.mp4"
    ff.run("-i", p.DATA / o["wide"], "-t", "31", "-c", "copy", cut)
    assert not {x["check"]: x["ok"] for x in e.check(cut, clean, e.WIDE, cache)}["wide film: outro"]


def test_the_wide_outro_shows_the_whole_mark(tmp_path):
    w = e.outro(e.WIDE, tmp_path)
    x = ff.info(w)
    assert (x["w"], x["h"], x["frames"], x["sound"]) == (1920, 1080, 60, True)
    tall, wide = (Image.frombytes("RGB", z, ff.frame(q, 1.8, z)) for q, z in ((checks.OUTRO, (1080, 1920)), (w, (1920, 1080))))
    bright = lambda im: im.convert("L").point(lambda v: 255 * (v > 60)).getbbox()
    a, b = bright(tall), bright(wide)
    assert all(abs(n) <= 2 for n in (b[0] - a[0] - 420, b[2] - a[2] - 420, b[1] - a[1] + 420, b[3] - a[3] + 420))


def test_when_no_wide_picture_is_right_the_film_is_not_finished(film, monkeypatch):
    s, seen = film
    import pictures
    seeds, paint = [], pictures.picture
    monkeypatch.setattr(pictures, "picture", lambda words, refs=(), seed=1, size=(576, 1024), run=None: (seeds.append(seed) if size[0] > size[1] else None) or paint(words, refs, seed, size))
    seen["seam"] = True                                       # the check of the painted sides says no each time
    s.yes(seen["id"], "script")
    s.drain(s.runner())
    v = s.ver(seen["id"], "final")
    assert s.status(seen["id"]) == "blocked" and [x["check"] for x in json.loads(v["checks"]) if not x["ok"]] == ["wide film: every picture is wide"]
    assert "In the wide film, shot 1, 2, 3, 4 shows the tall picture" in v["change_plan"]
    # this fault has a step that can mend it: the pictures are made again, with new seeds, and then the film is right
    before, asked = set(seeds), seen["sides"]
    seen["seam"] = False
    core.try_again(s.db, seen["id"])
    assert s.status(seen["id"]) == "producing"
    s.drain(s.runner())
    assert s.status(seen["id"]) == "final_wait" and s.ver(seen["id"], "final")["number"] == v["number"] + 1
    assert set(seeds) - before == {11} and seen["sides"] == asked + 3, "one new picture each (shots 1 and 2 are the same picture), and the refused ones are not looked at again"


def test_empty_sides_are_seen(tmp_path):
    tall = tmp_path / "t.png"
    Image.effect_noise((576, 1024), 80).convert("RGB").save(tall)
    assert e.unfilled(e.room(tall, tmp_path / "r.png"))
    Image.effect_noise((1024, 576), 80).convert("RGB").save(tmp_path / "w.png")
    assert not e.unfilled(tmp_path / "w.png")


@pytest.mark.parametrize("mute", [False, True])
def test_silent_lines(film, mute):
    s, seen = film
    lines = [{**x, "te": "", "te_script": "", "seconds": 11} if mute or x["id"] == 2 else x for x in SCRIPT["lines"]]
    seen["plan"] = plan(voices=[] if mute else plan()["voices"][:1])
    assert p.problems(seen["plan"], {"lines": lines}, ANIMALS, KNOWN, NONE) == []       # the cat has no words, so it needs no voice
    i = start(s, seen["id"], {**SCRIPT, "lines": lines})
    s.drain(s.runner())
    assert s.status(i) == "final_wait", s.film(i)["blocked_why"]
    t = [x for x in json.loads(s.ver(i, "final")["meta"])["timeline"] if x["line"] == 2][0]
    assert abs(t["t1"] - t["t0"] - 11) < .04
    assert len(seen["words"]["9:16"]) == (0 if mute else 6)


def test_a_silent_line_needs_a_length():
    with pytest.raises(RuntimeError, match="Line 1 has no words and no length"):
        p.scenes({"lines": [{"id": 1, "speaker": "Dog", "te": ""}]})


def test_the_film_starts_with_the_best_hook():
    hook = lambda t: {"te": t, "te_script": "x", "en": "Who took it?"}
    ids = lambda **k: [x["id"] for x in p.scenes({**SCRIPT, **k})]
    assert ids() == [1, 2, 3]
    assert ids(hooks=[hook("evaru teesaru"), hook("Okati, rendu moodu!")], best_hook=1) == [1, 2, 3]     # the script opens with it already
    assert ids(hooks=[hook("evaru teesaru"), hook("x")], best_hook=0) == [0, 1, 2, 3]
    mute = [{**SCRIPT["lines"][0], "te": "", "seconds": 3}]
    assert ids(lines=mute, hooks=[hook("evaru teesaru")], best_hook=0) == [1]


def test_subtitles_avoid_a_face_only_when_it_helps():
    assert e.stands_high("9:16", {"top": .3, "bottom": .75}) and not e.stands_high("9:16", {"top": .2, "bottom": .5})
    assert not e.stands_high("9:16", None) and not e.stands_high("16:9", {"top": 0, "bottom": 0})


def test_the_ai_label_is_only_for_realistic_shows(film, monkeypatch):
    s, seen = film
    im = Image.open(e.label("9:16", p._made("brand", "t.png")))
    assert im.size == (1080, 1920) and im.getbbox()[0] >= 60 and im.getbbox()[1] >= 1920 * .12 and im.getbbox()[2] < 918
    asked, real = [], e.label
    monkeypatch.setattr(e, "label", lambda *a: asked.append(a[0]) or real(*a))
    s.yes(seen["id"], "script")
    r = s.runner()
    s.drain(r)
    assert not asked
    was = p.look
    monkeypatch.setattr(p, "look", lambda f: {**was(f), "realistic": True})
    with s.db.tx() as c:
        c.execute("UPDATE steps SET status='queued' WHERE film_id=? AND name='edit'", (seen["id"],))
    p.edit(s.db, s.film(seen["id"]) | {"format": "animals"}, dict(s.db.one("SELECT * FROM steps WHERE film_id=? AND name='edit'", seen["id"])))
    assert asked == ["9:16", "16:9"]


def test_an_official_poster_is_shown_whole_with_its_credit_and_counts_as_a_picture(film, monkeypatch, tmp_path):
    s, seen = film
    src = p.DATA / "poster.png"
    Image.new("RGB", (400, 600), (200, 30, 30)).save(src)
    monkeypatch.setattr(p, "posters", lambda db, f: [{"kind": "poster", "path": "poster.png", "credit": "Poster: A Studio", "source": "x"}])
    seen["plan"] = plan(shots=[shot(1, .5), shot(1, .5), shot(2, who=[], poster=1), shot(3)])
    s.yes(seen["id"], "script")
    s.drain(s.runner())
    from luxe.runner import output
    q = output(s.db, seen["id"], "pictures")["shots"][2]
    assert s.status(seen["id"]) == "final_wait" and q["credit"] == "Poster: A Studio"
    for key, size in (("file", (1080, 1920)), ("wide", (1920, 1080))):
        im = Image.open(p.DATA / q[key])
        assert im.size == size and im.getpixel((size[0] // 2, size[1] * 3 // 8)) == (200, 30, 30)
    with pytest.raises(RuntimeError, match="credit"):
        e.poster(src, "", "9:16", tmp_path / "x.png")


def test_only_the_sunday_special_may_be_longer(studio, monkeypatch):
    from luxe.wings import movies
    f = {"id": 1, "parent_id": None, "format": "movie_reviews"}
    monkeypatch.setattr(movies, "link", lambda db, i: {"mode": "sunday"})
    assert p.length(studio.db, f) == [30, 180] and p.length(studio.db, {**f, "format": "animals"}) == [30, 60]
    monkeypatch.setattr(movies, "link", lambda db, i: {"mode": "public"})
    assert p.length(studio.db, f) == [30, 60]


def test_waiting_for_the_free_voices_costs_no_try(film):
    s, seen = film
    seen["busy"] = 3600
    s.yes(seen["id"], "script")
    r = s.runner()
    s.drain(r)
    st = s.db.one("SELECT * FROM steps WHERE film_id=? AND name='voice'", seen["id"])
    assert (st["status"], st["tries"]) == ("queued", 0) and st["wait_until"] == s.t + 3600 and "free voices" in st["error"]
    seen["busy"], s.t = 0, s.t + 3601
    s.drain(r)
    assert s.status(seen["id"]) == "final_wait"
