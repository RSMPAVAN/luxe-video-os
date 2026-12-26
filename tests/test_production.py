"""Production of story films. The models are replaced; ffmpeg, the times and the rules are real."""
import json

import pytest
import yaml
from PIL import Image

from luxe import claude, core, packs, production as p
from luxe.config import ROOT

LINES = [{"id": i, "speaker": w, "te": "okati rendu moodu", "te_script": "ఒకటి రెండు మూడు", "en": "one two three", "picture": "x", "feeling": g}
         for i, (w, g) in enumerate([("Dog", "excited"), ("Cat", "dry, slow"), ("Dog", "sad")], 1)]
SCRIPT = {"title": "t", "lines": LINES, "sources": []}


def shot(line, share=1, **k):
    return {"line": line, "share": share, "who": ["dog"], "poses": [], "place": "yard", "picture": f"dog {line} {share}", "movement": "runs", "camera": "push_in", "sounds": [], "take": 1, **k}


def plan(**k):
    return {"people": [], "places": [], "energy": [.2, .5, .3], "voices": [{"speaker": "Dog", "voice": "gem_dog", "size": 1}, {"speaker": "Cat", "voice": "gem_cat", "size": 1}],
            "shots": [shot(1, .5), shot(1, .5), shot(2), shot(3)], "changed": "", **k}


ANIMALS = yaml.safe_load((ROOT / "packs/animals/look.yaml").read_text())
KNOWN, NONE = p._known(ANIMALS), {"people": {}, "places": {}}


def test_every_show_has_a_look_and_real_voices():
    p._tools()
    import speak
    all_ = speak.voices()
    for name in ("explainers", "animals", "potta_man", "movie_reviews"):
        k = yaml.safe_load((ROOT / "packs" / name / "look.yaml").read_text())
        p._known(k)
        for v in [*k["voices"], *k["cast"].values()]:         # the owner refused the first free voices, so no show may name one
            assert v in all_ and all_[v]["engine"] in ("gemini", "elevenlabs"), (name, v)
        assert set(k["cast"].values()) <= set(k["voices"]) and k["realistic"] is False and "english" not in k


def test_a_good_plan_passes_and_bad_ones_do_not():
    assert p.problems(plan(), SCRIPT, ANIMALS, KNOWN, NONE) == []
    for wrong, word in [(dict(shots=[shot(1), shot(2)]), "Every script line"), (dict(shots=[shot(1, .5), shot(2), shot(3)]), "add up"),
                        (dict(shots=[shot(1, who=["lion"]), shot(2), shot(3)]), "lion"), (dict(shots=[shot(1, place="moon"), shot(2), shot(3)]), "moon"),
                        (dict(voices=[{"speaker": "Dog", "voice": "gem_dog", "size": 1}]), "Cat has no voice"),
                        (dict(voices=[{"speaker": "Dog", "voice": "gem_dog", "size": 1}, {"speaker": "Cat", "voice": "gem_dog", "size": 1}]), "same voice"),
                        (dict(shots=[shot(1, poses=[{"who": "dog", "pose": "flying", "face": "sad"}]), shot(2), shot(3)]), "flying")]:
        assert word in " ".join(p.problems(plan(**wrong), SCRIPT, ANIMALS, KNOWN, NONE)), wrong


def test_shots_fill_the_film_without_gaps():
    spoken = [{"id": i, "seconds": s} for i, s in ((1, 3.1), (2, 2.0), (3, 4.4))]
    lines, tl, end = p.times(spoken, plan()["shots"])
    assert tl[0]["t0"] == 0 and tl[-1]["t1"] == end and all(a["t1"] == b["t0"] for a, b in zip(tl, tl[1:]))
    assert abs(end - (3.1 + 2 + 4.4 + p.LEAD + 2 * p.GAP + p.TAIL)) < .04
    assert tl[2]["t0"] <= lines[1]["start"] < tl[2]["t1"]


def test_feelings_become_ways_to_speak():
    assert [p.deliver(x) for x in ("sharp, urgent", "hushed, tense", "tender, tired", "dry, curious", "warm, drawing in")] == ["urgent", "secret", "calm", "normal", "calm"]


@pytest.fixture
def film(studio, monkeypatch, tmp_path):
    """A film with an approved script. Voices, pictures and Claude are fakes."""
    from luxe import checks, ff
    p._tools()
    import colab, gemini, compose, mix, pictures, speak, subtitles  # noqa: E401
    s, seen = studio, {"judged": 0, "bad": set(), "limit": False}
    with s.db.tx() as c:
        c.execute("INSERT INTO shows(id,name,format) VALUES('farm','Farm','animals')")
        i = core.new_film(c, kind="film", show="farm", title="T", due="2099-01-01")
        core.script_ready(c, i, SCRIPT)

    def say(lines, cast, out, raw=None, book=None):
        seen["cast"], seen["said"] = cast, lines
        if seen.get("busy"):
            raise gemini.Busy("slow down", seen["busy"])
        res = []
        for x in lines:
            f = tmp_path / f"v{x['id']}.wav"
            if not f.exists():
                ff.run("-f", "lavfi", "-i", f"sine=f={200 + 50 * x['id']}:d=10:r=48000", f)
            res.append({"id": x["id"], "file": str(f), "seconds": 10.0, "match": .9, "words": [{"text": w, "start": n, "end": n + .8} for n, w in enumerate(x["text"].split())]})
        return res

    def paint(words, refs=(), seed=1, size=(576, 1024), run=None):
        q = p.DATA / "cache" / f"{p._key(words, seed, [str(r) for r in refs], size)}.png"
        q.parent.mkdir(parents=True, exist_ok=True)
        if not q.exists():
            Image.effect_noise(size, 60).convert("RGB").save(q)
        return q

    def judge(files, shot, ask=None):
        seen["judged"] += 1
        if seen["limit"]:
            raise p.Limited(claude.Reply(limited=True, resets_at=s.t + 600, limit_kind="five_hour"))
        ok = shot["text"] not in seen["bad"]
        checks = [{"what": "x", "result": "no" if seen.get("stranger") and not ok else "yes"}] * 9
        return [{"characters": [{"name": n, "checks": checks, "counts": dict.fromkeys(pictures.CAST["characters"][n]["counts"], 0)} for n in shot["who"]], "shows_the_shot": ok,
                 "file": str(files[0]), "passed": ok, "score": 9 if ok else 5, "faults": "none" if ok else "ear is wrong", "bodies_right": True, "only_these": True, "same_cartoon_style": True}]

    def tune(sec, out, *a, **k):
        f = out / f"m{sec:.2f}.wav"
        ff.run("-f", "lavfi", "-i", f"sine=f=110:d={sec}:r=48000", f)
        return f

    def subs(words, sec, out, script="roman", shape="9:16"):
        seen.setdefault("words", {})[shape], wh = words, 'x'.join(map(str, subtitles.SHAPES[shape]['size']))
        f = out.with_suffix(".mov")
        ff.run("-f", "lavfi", "-i", f"color=black@0.0:s={wh}:r=30:d={sec},format=rgba", "-c:v", "qtrle", f)
        return f

    def ask(prompt, *, schema=None, **k):
        if "Animation Director" in prompt:
            return claude.Reply(ok=True, data=seen.get("plan") or plan())
        if "Subtitles must not cover faces" in prompt:
            box = lambda a, b: [{"shot": n, "top": a if n == 3 else 0, "bottom": b if n == 3 else 0} for n in range(1, 5)]
            return claude.Reply(ok=True, data={"tall": box(.3, .75), "wide": box(.2, .6)})
        if "both joins and both sides" in prompt:
            seen["sides"] = seen.get("sides", 0) + 1
            return claude.Reply(ok=True, data={"seam": bool(seen.get("seam")), "same_light": True, "somebody_new": False, "same_place": True, "why": ""})
        if "Propose shorter words" in prompt:
            seen["shorten"] = prompt
            return claude.Reply(ok=True, data={"lines": seen["shorter"].pop(0)})
        return claude.Reply(ok=True, data={"picture": "simpler words"})

    def animate(d, units):
        """Colab is replaced: it brings back a short real clip for every picture."""
        import hashlib
        (d / "out").mkdir(exist_ok=True)
        tall = [x["h"] > x["w"] for x in json.loads((d / "job.json").read_text())["items"]]
        assert tall == sorted(tall, reverse=True)             # the film for phones first
        for x in json.loads((d / "job.json").read_text())["items"]:
            v = d / "out" / f"{x['id']}.mp4"
            ff.run("-f", "lavfi", "-i", f"testsrc2=s={'108x192' if x['h'] > x['w'] else '192x108'}:r=16:d=5", "-pix_fmt", "yuv420p", v)
            (d / "out" / f"{x['id']}.json").write_text(json.dumps({"sha256": hashlib.sha256(v.read_bytes()).hexdigest()}))
        return {"left": [], "ended": "done"}

    made, own = p._made, tmp_path / "clips"                     # the shared cache outlives a run, and an old clip there would look like a character that moves, and an old .good like a checked picture
    own.mkdir()
    monkeypatch.setattr(p, "_made", lambda kind, name: own / name if kind in ("clips", "wide") else made(kind, name))
    monkeypatch.setitem(p.LIMITS, "motion", "colab")
    monkeypatch.setattr(colab, "run", animate)
    monkeypatch.setattr(speak, "speak", say)
    monkeypatch.setattr(pictures, "picture", paint)
    monkeypatch.setattr(pictures, "judge", judge)
    monkeypatch.setattr(compose, "compose", tune)
    monkeypatch.setattr(subtitles, "overlay", subs)
    monkeypatch.setattr(claude, "run", ask)
    monkeypatch.setattr(p, "SHARP", 1)
    monkeypatch.setattr(p, "X264", ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "26", "-pix_fmt", "yuv420p", "-r", "30"])
    seen["id"] = i
    return s, seen


def test_a_story_film_from_yes_to_rework(film):
    s, seen = film
    i = seen["id"]
    s.yes(i, "script")
    r = s.runner()
    s.drain(r)
    assert s.status(i) == "final_wait", s.film(i)["blocked_why"]
    one = json.loads(s.ver(i, "final")["meta"])["timeline"]
    assert len(one) == 4 and "only the camera moves" not in s.ver(i, "final")["change_plan"]
    from luxe.runner import output
    assert output(s.db, i, "motion")["camera_only"] == [] and all(t["wide"] != t["file"] for t in one)     # both shapes are animated, each from its own picture
    # one comment on one moment: only that shot is made again
    new = plan(changed="Shot 3 is made again, softer.")
    new["shots"][2] = shot(2, take=2)
    seen["plan"] = new
    core.decide(s.db, i, s.ver(i, "final")["id"], "rework", [{"t": one[2]["t0"] + .5, "text": "softer", "changes_words": False}])
    s.drain(r)
    two = json.loads(s.ver(i, "final")["meta"])["timeline"]
    assert [a["file"] == b["file"] for a, b in zip(one, two)] == [True, True, False, True]
    assert "Made again: shot 3." in s.ver(i, "final")["change_plan"]


def test_a_limit_inside_a_picture_step_pauses_and_costs_no_try(film):
    s, seen = film
    i = seen["id"]
    s.yes(i, "script")
    r, seen["limit"] = s.runner(), True
    s.drain(r)
    st = s.db.one("SELECT * FROM steps WHERE film_id=? AND name='pictures'", i)
    assert (st["status"], st["tries"]) == ("queued", 0) and st["wait_until"] > s.t and r.limit()["paused"]
    seen["limit"], s.t = False, s.t + 1000
    s.drain(r)
    assert s.status(i) == "final_wait"


def test_a_picture_that_never_gets_right_is_told_to_the_owner(film):
    s, seen = film
    i = seen["id"]
    seen["bad"] = {"dog 2 1", "simpler words"}
    s.yes(i, "script")
    s.drain(s.runner())
    assert "Look at shot 3: ear is wrong" in s.ver(i, "final")["change_plan"]


def test_a_wrong_character_never_gets_through(film):
    s, seen = film
    seen["bad"], seen["stranger"] = {"dog 2 1", "simpler words"}, True
    s.yes(seen["id"], "script")
    s.drain(s.runner())
    assert s.status(seen["id"]) == "blocked" and "no usable picture" in s.film(seen["id"])["blocked_why"]


MALLI = {"id": "malli", "label": "Malli", "look": "ten-year-old girl, a small pale scar across the left eyebrow, yellow blouse, green skirt with a scarred old belt",
         "must": ["small pale scar across the left eyebrow", "yellow blouse and green skirt"], "real_name": ""}


def test_a_tiny_mark_never_stops_a_character_but_her_clothes_still_count(film):
    s, seen = film
    i = seen["id"]
    seen["plan"] = plan(people=[MALLI])
    s.yes(i, "script")
    s.drain(s.runner())
    x = p.album(s.film(i))["people"]["malli"]
    assert s.status(i) == "final_wait" and x["must"] == ["yellow blouse and green skirt"] and "eyebrow" not in x["look"] and "scarred old belt" in x["look"]
    assert "Malli is shown without: a small pale scar across the left eyebrow" in s.ver(i, "final")["change_plan"]
    only = {**MALLI, "must": MALLI["must"][:1]}
    assert p._plain(only) == (only, [])


def test_a_stopped_film_goes_on_with_new_pictures_after_try_again(film, monkeypatch):
    import pictures
    s, seen = film
    i, seeds, real = seen["id"], [], pictures.picture
    monkeypatch.setattr(pictures, "picture", lambda w, r=(), n=1, *a, **k: (seeds.append(n) if "studio background" in w else None) or real(w, r, n, *a, **k))
    judge = pictures.judge
    monkeypatch.setattr(pictures, "judge", lambda files, shot, ask=None: [{**v, "bodies_right": not seen.get("wrong"), "passed": v["passed"] and not seen.get("wrong")} for v in judge(files, shot, ask)])
    seen["plan"], seen["wrong"] = plan(people=[MALLI]), True
    with pytest.raises(core.Refused):
        core.try_again(s.db, i)
    s.yes(i, "script")
    r = s.runner()
    s.drain(r)
    assert s.status(i) == "blocked" and "No good picture of Malli" in s.film(i)["blocked_why"] and len(seeds) == len(set(seeds)) == 15
    seen["wrong"] = False
    core.try_again(s.db, i)
    assert s.status(i) == "producing"
    s.drain(r)
    assert s.status(i) == "final_wait"


def test_an_old_plan_speaks_with_the_new_voices():
    k = yaml.safe_load((ROOT / "packs/explainers/look.yaml").read_text())
    v = p._voices({"voices": [{"speaker": "N", "voice": "gem_story", "size": 1}, {"speaker": "M", "voice": "gem_dog", "size": 1}]}, k)
    assert [x["voice"] for x in v] == ["el_story_c", "gem_dog"] and set(k["swap"].values()) <= set(k["voices"])


def test_small_marks_may_be_off_only_when_two_share_a_shot():
    v = lambda n, bodies=True: {"score": 5, "bodies_right": bodies, "only_these": True, "same_cartoon_style": True, "shows_the_shot": False, "faults": "ear",
                                "characters": [{"name": w, "counts": dict.fromkeys(KNOWN["characters"][w]["counts"], 0), "checks": [{"what": "x", "result": "no" if i < n else "yes"} for i in range(4)]} for w in ("dog", "cat")]}
    assert p._close([v(2)], ["dog", "cat"])["faults"] == "ear"
    assert not p._close([v(3)], ["dog", "cat"]) and not p._close([v(1, False)], ["dog", "cat"]) and not p._close([v(1)], ["dog"])


def test_no_free_card_waits(film, monkeypatch):
    s, seen = film
    import colab
    monkeypatch.setitem(p.LIMITS, "motion", "colab")
    monkeypatch.setattr(colab, "run", lambda d, u: {"left": ["x"], "ended": "none free"})
    s.yes(seen["id"], "script")
    s.drain(s.runner())
    st = s.db.one("SELECT * FROM steps WHERE film_id=? AND name='motion'", seen["id"])
    assert st["status"] == "queued" and st["tries"] == 0 and "free graphics card" in st["error"] and s.status(seen["id"]) == "producing"


def test_a_film_where_only_the_camera_moves_is_a_trial_and_can_not_be_approved(film, monkeypatch):
    s, seen = film
    monkeypatch.setitem(p.LIMITS, "motion", "camera")
    s.yes(seen["id"], "script")
    s.drain(s.runner())
    v = s.ver(seen["id"], "final")
    bad = [x["check"] for x in json.loads(v["checks"]) if not x["ok"]]
    assert bad == ["properly animated"] and s.status(seen["id"]) == "blocked" and "This is a trial, not a finished film" in v["change_plan"]
    with pytest.raises(core.Refused):
        s.yes(seen["id"], "final")


def test_a_poster_is_short_real_and_has_nobody_in_it():
    k = lambda **q: " ".join(p.problems(plan(shots=[shot(1, .5), shot(1, .5), shot(2, who=[], **q), shot(3)]), SCRIPT, ANIMALS, KNOWN, NONE, 1))
    assert k(poster=1) == "" and "poster" in k(poster=2) and "poster" in " ".join(p.problems(plan(shots=[shot(1, poster=1), shot(2), shot(3)]), SCRIPT, ANIMALS, KNOWN, NONE, 1))
    slow = {"lines": [{**LINES[0], "te": "", "seconds": 8}, *LINES[1:]]}
    assert "at most 3.5 seconds" in " ".join(p.problems(plan(shots=[shot(1, who=[], poster=1), shot(2), shot(3)]), slow, ANIMALS, KNOWN, NONE, 1))


@pytest.mark.parametrize("fastest", [None, 1.25])
def test_a_show_may_allow_faster_speech(film, monkeypatch, fastest):
    import speak
    s, seen = film
    say, real = speak.speak, p.look
    most = p.LIMITS["film_seconds"][1] - p.ff.info(p.checks.OUTRO)["seconds"] - .2
    each = 1.2 * (most - p.LEAD - 3 * p.GAP - p.TAIL) / 3     # needs speech that is 20% faster
    monkeypatch.setattr(speak, "speak", lambda *a, **k: [{**x, "seconds": each * len(x["words"]) / 3} for x in say(*a, **k)])
    monkeypatch.setattr(p, "look", lambda f: {**real(f), **({"fastest": fastest} if fastest else {})})
    s.yes(seen["id"], "script")
    r = s.runner()
    if fastest:
        for _ in range(3):
            r.tick("agent") or r.tick("work")
        assert abs(s.db.one("SELECT json_extract(output,'$.faster') x FROM steps WHERE name='voice' AND film_id=?", seen["id"])["x"] - 1.2) < .01
    else:
        i, old = seen["id"], s.ver(seen["id"], "script")
        one = {"id": 2, "te": "rendu", "te_script": "రెండు", "en": "two", "seconds": 0}
        seen["shorter"] = [[{**one, "te": "okati rendu moodu", "te_script": "ఒకటి రెండు మూడు"}], [one]]     # the first proposal is no shorter: it is sent back
        s.drain(r)
        new = s.ver(i, "script")
        a, b = (json.loads((p.DATA / v["path"]).read_text()) for v in (old, new))
        assert s.status(i) == "script_wait" and new["number"] == old["number"] + 1 and "did not get shorter" in seen["shorten"]
        assert a["lines"][1]["te"] == "okati rendu moodu" and b["lines"][1]["te"] == "rendu" and b["lines"][0] == a["lines"][0], "what he approved is not touched"
        assert "Shorter now: line 2" in new["change_plan"] and not s.db.one("SELECT 1 x FROM steps WHERE film_id=? AND name='voice' AND status='failed' AND tries>1", i)
        assert not r.tick("work") and not r.tick("agent"), "nothing goes on before his yes"
        with pytest.raises(Exception, match="script"):
            with s.db.tx() as c:
                core.set_status(c, i, "producing")
        s.yes(i, "script")
        while not s.db.one("SELECT 1 x FROM steps WHERE film_id=? AND name='voice' AND status='done' AND round=(SELECT round FROM films WHERE id=?)", i, i):
            assert r.tick("agent") or r.tick("work")
        out = json.loads(s.db.one("SELECT output x FROM steps WHERE film_id=? AND name='plan' ORDER BY round DESC", i)["x"])
        assert out["changed"].startswith("Only words were made shorter") and seen["said"][1]["text"] == "రెండు"


def test_the_wide_picture_is_told_its_own_place(film, monkeypatch):
    """A place of this film's own album, all the way from the plan to the words for the painter."""
    import pictures
    s, seen = film
    seen["plan"] = plan(places=[{"id": "shop", "look": "a tiny shop with a teak counter."}])
    for x in seen["plan"]["shots"]:
        x["place"] = "shop"
    asked, real = [], pictures.picture
    monkeypatch.setattr(pictures, "picture", lambda w, *a, **k: asked.append(w) or real(w, *a, **k))
    s.yes(seen["id"], "script")
    s.drain(s.runner())
    wide = [w for w in asked if "wide film picture" in w]
    assert wide and all("The place: a tiny shop with a teak counter. " in w and "tree" not in w for w in wide)


def test_the_middle_of_a_wide_picture_is_the_checked_one(tmp_path):
    from luxe import editions
    Image.new("RGB", (576, 1024), "red").save(tmp_path / "tall.png")
    w, h = editions.PAINT[editions.WIDE]
    Image.new("RGB", (w, h), "blue").save(tmp_path / "sides.png")
    canvas = editions.room(tmp_path / "tall.png", tmp_path / "room.png")
    im = Image.open(editions.join(tmp_path / "sides.png", canvas, tmp_path / "out.png"))
    assert im.size == (w, h) and im.getpixel((w // 2, h // 2)) == (255, 0, 0) and im.getpixel((5, 5)) == im.getpixel((w - 5, 5)) == (0, 0, 255)


def test_a_wide_picture_with_a_seam_is_refused_and_the_shot_words_give_the_light(film, monkeypatch, tmp_path):
    import pictures
    s, seen = film
    asked, real = [], pictures.picture
    monkeypatch.setattr(pictures, "picture", lambda w, *a, **k: asked.append(w) or real(w, *a, **k))
    monkeypatch.setattr(p, "DATA", tmp_path)
    Image.new("RGB", (576, 1024), "red").save(tmp_path / "tall.png")
    seen["seam"] = True
    assert p._wide("A door. A dark night sky.", tmp_path / "tall.png", 1, "a lane, low morning light, red roofs")[1] is True and seen["sides"] == 4
    assert "The place: a lane, red roofs. " in asked[0] and "A dark night sky." in asked[0] and "morning" not in asked[0]
    seen["seam"] = False
    assert p._wide("A door. A dark night sky.", tmp_path / "tall.png", 1, "a lane")[1] is False


@pytest.mark.parametrize("over,fits", [(.1, True), (.5, False)])
def test_a_moment_too_long_takes_a_shorter_breath(film, monkeypatch, over, fits):
    import speak
    s, seen = film
    say, most = speak.speak, p.LIMITS["film_seconds"][1] - p.ff.info(p.checks.OUTRO)["seconds"] - .2
    each = p.FASTEST * (most - p.LEAD - 3 * p.GAP - p.TAIL + over) / 3
    monkeypatch.setattr(speak, "speak", lambda *a, **k: [{**x, "seconds": each} for x in say(*a, **k)])
    s.yes(seen["id"], "script")
    r = s.runner()
    for _ in range(4):
        r.tick("agent") or r.tick("work")
    out = s.db.one("SELECT output x FROM steps WHERE name='voice' AND film_id=? AND status='done'", seen["id"])
    assert bool(out) == fits
    if fits:
        lines = json.loads(out["x"])["lines"]
        assert p.TIGHT <= lines[0]["gap"] < p.GAP and p.times(lines, plan()["shots"])[2] <= most + .02


def test_a_machine_without_a_clip_costs_a_try_and_used_units_ask_the_owner(film, monkeypatch):
    import colab
    s, seen = film
    skips = []

    def run(d, units):
        """Each machine runs until its units are used and makes nothing."""
        skips.append((json.loads((d / "job.json").read_text())["skip"], units))
        with open(d.parent / "units.jsonl", "a") as f:
            f.write(json.dumps({"job": d.name, "units_at_most": 11}) + "\n")
        return {"machine": "A100", "made": 0, "left": ["a"], "ended": "exit 1"}
    monkeypatch.setattr(colab, "run", run)
    s.yes(seen["id"], "script")
    s.drain(s.runner())
    most = p.LIMITS["motion_units_per_film"]
    assert skips == [(0, most), (1, most - 11)], "another machine for the second try, and never more units than the film has"
    from luxe import trouble
    t = trouble.of(s.db, s.film(seen["id"]))
    assert (s.status(seen["id"]), t["class"], t["step"]) == ("blocked", "owner", "motion") and "units" in t["reason"] and "more units" in t["question"]
    core.try_again(s.db, seen["id"])
    s.drain(s.runner())
    assert len(skips) == 2 and s.status(seen["id"]) == "blocked", "trying again gives no new units"
