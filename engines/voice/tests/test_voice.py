"""Quick tests: .venv/bin/python -m pytest engines/voice/tests. Tests that need the models are skipped when they are not installed."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for d in ("voice", "music"):
    sys.path.insert(0, str(ROOT / "engines" / d))
import compose
import mix
import mouth
import speak
import spelling
import subtitles

models = pytest.mark.skipif(not speak.PYTHON.exists(), reason="voice models not installed")


def test_spelling_is_fixed():
    r = spelling.roman
    assert r("తంజావూరులో,") == "Thanjavurulo," and r("చోళుడు") == "Choludu" and r("శ్రీవిజయ.") == "Srivijaya."
    assert r("నుంచి") == "nunchi" and r("సముద్రం") == "samudram" and r("యుద్ధంలో") == "yuddhamlo" and r("LUXE") == "LUXE"


def test_pronunciation_keeps_endings():
    rules = [{"write": "Chola", "say": "Chohla"}, {"write": "RSM", "say": "R S M", "endings": False}]
    assert speak.say("\"Cholas,", rules) == "\"Chohlas," and speak.say("RSM.", rules) == "R S M." and speak.say("RSMs", rules) == "RSMs"


def test_groups_are_short():
    ws = [{"show": w, "start": i * .4, "end": i * .4 + .3} for i, w in enumerate("one two three four five. six seven, eight nine".split())]
    g = subtitles.groups(ws)
    assert [w["show"] for x in g for w in x] == [w["show"] for w in ws] and all(1 <= len(x) <= 4 for x in g)
    assert any(x[-1]["show"] == "five." for x in g)


def test_every_voice_has_a_licence_for_business_use():
    for k, v in speak.voices().items():
        assert "commercial use allowed" in v["licence"] and v["credit"], k
        assert "NC" not in v["licence"], k


def test_delivery_says_what_it_cannot_do():
    v = speak.voices()
    assert speak.act(v["te_story_tiny"], "angry")[2] and not speak.act(v["te_story_original"], "angry")[2]
    with pytest.raises(ValueError):
        speak.act(v["te_story_tiny"], "crying")


def test_voices_are_locked(tmp_path):
    v = speak.voices()
    speak.lock({"king": "te_char_king", "narrator": "te_story_tiny"}, tmp_path, v)
    speak.lock({"king": "te_char_king"}, tmp_path, v)
    with pytest.raises(ValueError, match="locked"):
        speak.lock({"king": "te_story_piper"}, tmp_path, v)
    with pytest.raises(ValueError, match="same voice"):
        speak.lock({"minister": "te_char_king"}, tmp_path, v)


@models
def test_a_small_scene_end_to_end(tmp_path):
    cast = {"narrator": "te_story_original", "king": "te_char_king"}
    lines = [{"id": "a", "who": "narrator", "text": "రాజేంద్ర చోళుడు సముద్రాన్ని చూశాడు."},
             {"id": "b", "who": "king", "text": "నౌకలు సిద్ధం చేయండి!", "delivery": "angry"}]
    one = speak.speak(lines, cast, tmp_path)
    two = speak.speak(lines, cast, tmp_path)
    assert all(r["made"] for r in one) and not any(r["made"] for r in two) and [r["file"] for r in one] == [r["file"] for r in two]
    words, voice, t = [], [], .3
    for r in one:
        assert r["match"] > .5 and all(a["end"] <= b["start"] + .05 for a, b in zip(r["words"], r["words"][1:])) and r["words"][-1]["end"] <= r["seconds"] + .05
        words += [{**w, "start": w["start"] + t, "end": w["end"] + t} for w in r["words"]]; voice.append((r["file"], t)); t += r["seconds"] + .3
    m = compose.compose(t, tmp_path, [(0, .2), (t, .8)])
    got = mix.mix(tmp_path / "mix.wav", t, voice, m)
    assert abs(got["lufs"] + 14) < 1 and got["peak"] <= -1
    for script in ("roman", "telugu"):
        f = subtitles.overlay(words, t, tmp_path / script, script)
        d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_streams", f], capture_output=True, text=True).stdout)["streams"][0]
        assert (d["width"], d["height"], d["pix_fmt"]) == (1080, 1920, "argb") and abs(float(d["duration"]) - t) < .1
    if mouth.RHUBARB.exists():
        c = mouth.mouth(one[0]["file"])
        assert abs(c[-1]["end"] - one[0]["seconds"]) < .1 and {x["shape"] for x in c} <= set(mouth.SHAPES) and len(c) > 8


@models
def test_no_letter_leaves_the_safe_area(tmp_path):
    """Drawn for real in both shapes and both places, with tall signs and long tails. The drawer itself refuses what leaves the area."""
    ws = [{"text": w, "show": w, "start": i * .2, "end": i * .2 + .15, "high": hi, "until": 1 if i < 2 else 2} for hi in (True, False) for i, w in enumerate(["Aagandi!", "Jpgy", "క్ష్మీ!", "క్రౌర్యం"])]
    for shape in subtitles.SHAPES:
        for hi in (True, False):
            subtitles.overlay([w for w in ws if w["high"] is hi], 2, tmp_path / f"{hi}", shape=shape)


def test_words_leave_with_their_shot():
    ws = [{"show": "one", "start": 0, "end": .4, "until": 1.0}, {"show": "two", "start": .5, "end": .9, "until": 1.0}, {"show": "three", "start": 1.3, "end": 1.6, "until": 3}]
    assert [len(g) for g in subtitles.groups(ws)] == [2, 1]
    st = subtitles.states(ws, 3)
    assert (1.0, None, None) in st and st[-1][0] == pytest.approx(2.1)


@models
def test_a_gemini_answer_becomes_a_line_with_word_times(tmp_path, monkeypatch):
    """Google is replaced by a voice of the Mac; the reading, levelling and word times are real."""
    import gemini
    one = speak.speak([{"id": 1, "text": "ఒకటి రెండు మూడు."}], "te_story_tiny", tmp_path / "a")[0]
    monkeypatch.setattr(gemini, "key", lambda: "K")
    monkeypatch.setattr(gemini, "speak", lambda *a, **k: Path(one["file"]).read_bytes())
    r = speak.speak([{"id": 1, "who": "Dog", "text": "ఒకటి రెండు మూడు.", "feeling": "proud"}], {"Dog": "gem_dog"}, tmp_path / "b", raw=tmp_path / "raw")[0]
    assert r["match"] > .5 and len(r["words"]) == 3 and abs(r["seconds"] - one["seconds"]) < .4
