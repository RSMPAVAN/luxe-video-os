import base64
import io
import json
import sys
import urllib.error

import pytest

from luxe.config import ROOT

sys.path[:0] = [str(ROOT / "engines/voice"), str(ROOT / "scripts")]
import connect_voice  # noqa: E402
import gemini  # noqa: E402

GOOD = {"steps": [{"content": [{"type": "audio", "data": base64.b64encode(b"RIFFxxxxWAVE").decode()}]}]}
err = lambda code, m: urllib.error.HTTPError("u", code, m, {}, io.BytesIO(json.dumps({"error": {"message": m}}).encode()))


def test_it_waits_when_google_is_busy_and_never_shows_the_key():
    answers, waits, seen = [err(429, "slow down"), io.BytesIO(json.dumps(GOOD).encode())], [], []

    def go(q, timeout):
        seen.append(q)
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    assert gemini.speak("SECRET", "కదా", "Puck", "s", open_=go, sleep=waits.append)[:4] == b"RIFF" and waits == [25]
    assert "SECRET" not in seen[0].full_url and "SECRET" not in seen[0].data.decode()
    answers.append(err(400, "bad key SECRET"))
    with pytest.raises(gemini.Refused, match="bad key the key"):
        gemini.speak("SECRET", "కదా", "Puck", "s", open_=go)


def test_a_wrong_key_saves_nothing_and_a_good_one_keeps_the_other_lines(tmp_path, monkeypatch):
    env = tmp_path / "env"
    env.write_text("OTHER=1\n")
    monkeypatch.setattr(connect_voice, "ENV", env)
    monkeypatch.setattr(connect_voice, "OUT", tmp_path / "out")
    monkeypatch.setattr(connect_voice.getpass, "getpass", lambda *_: "K")
    monkeypatch.setattr(connect_voice.subprocess, "run", lambda *a, **k: None)

    def no(*a, **k):
        raise gemini.Refused("wrong key")
    monkeypatch.setattr(gemini, "speak", no)
    with pytest.raises(SystemExit):
        connect_voice.main()
    assert env.read_text() == "OTHER=1\n"
    monkeypatch.setattr(gemini, "speak", lambda *a, **k: b"RIFF")
    connect_voice.main()
    assert env.read_text() == "OTHER=1\nGEMINI_API_KEY=K\n" and env.stat().st_mode & 0o77 == 0 and len(list((tmp_path / "out").iterdir())) == 8


def test_the_shows_speak_with_the_voices_the_owner_chose():
    import speak
    v = speak.voices()
    for name, mine in (("1 Storyteller", "gem_story"), ("2 News anchor", "gem_news"), ("3 Potta Man", "gem_potta"), ("4 Movie reviewer", "gem_movie"), ("5 Dog", "gem_dog"),
                       ("6 Cat", "gem_cat"), ("7 Cow", "gem_cow"), ("8 Buffalo", "gem_buffalo")):
        assert connect_voice.CAST[name][:2] == (v[mine]["voice"], v[mine]["style"])
    assert gemini.WAY["te"] == connect_voice.WAY


def test_the_key_is_read_from_its_place_and_a_missing_one_says_what_to_do(tmp_path, monkeypatch):
    monkeypatch.setattr(gemini, "ENV", tmp_path / "env")
    with pytest.raises(gemini.Refused, match="Connect voice.command"):
        gemini.key()
    (tmp_path / "env").write_text("OTHER=1\nGEMINI_API_KEY=K\n")
    assert gemini.key() == "K"


@pytest.mark.parametrize("body,seconds", [({"message": "retry in 41.2s"}, 60), ({"message": "x", "details": [{"retryDelay": "300s"}]}, 305),
                                          ({"message": "x", "details": [{"quotaId": "RequestsPerDayPerProject", "retryDelay": "2s"}]}, 3600), ({"message": "x"}, 120)])
def test_a_full_free_plan_says_how_long_to_wait(body, seconds):
    def go(q, timeout):
        raise urllib.error.HTTPError("u", 429, "m", {}, io.BytesIO(json.dumps({"error": body}).encode()))
    with pytest.raises(gemini.Busy) as e:
        gemini.speak("K", "x", "Puck", "s", tries=1, open_=go)
    assert e.value.seconds == seconds


def test_a_line_is_one_request_with_its_feeling_and_is_asked_once(tmp_path, monkeypatch):
    import speak
    asked = []
    monkeypatch.setattr(gemini, "key", lambda: "K")
    monkeypatch.setattr(gemini, "speak", lambda key, text, voice, style, **k: asked.append((text, voice, style)) or b"RIFF")
    _, v = speak.person("gem_dog", speak.voices())
    v = speak.act(v, "urgent", "scared, breathless")[0]
    a = speak.ask("ఆగండి! ఎవరు?", v, tmp_path)
    assert speak.ask("ఆగండి! ఎవరు?", v, tmp_path) == a and len(asked) == 1
    assert asked[0][0] == "ఆగండి! ఎవరు?" and asked[0][1] == "Puck" and asked[0][2].startswith(gemini.WAY["te"]) and "scared, breathless" in asked[0][2]
    en = speak.act(speak.person({"voice": "gem_dog", "lang": "en"}, speak.voices())[1], None)[0]
    assert en["style"].startswith(gemini.WAY["en"]) and "size" not in v and "pace" not in v
