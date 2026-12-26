"""ElevenLabs costs money: booked before each request, asked once, and the key stays hidden. No test calls the service."""
import io
import json
import sys
import urllib.error

import pytest

from luxe import core
from luxe.config import ROOT, load

sys.path[:0] = [str(ROOT / "engines/voice")]
import elevenlabs  # noqa: E402
import speak  # noqa: E402

SOUND = b"x" * 2000


def error(code, detail):
    def go(q, timeout):
        raise urllib.error.HTTPError("u", code, "m", {}, io.BytesIO(json.dumps({"detail": detail}).encode()))
    return go


def test_a_request_has_the_words_and_hides_the_key():
    seen = []
    assert elevenlabs.speak("SECRET", "కదా", "v1", open_=lambda q, timeout: seen.append(q) or io.BytesIO(SOUND)) == SOUND
    assert json.loads(seen[0].data) == {"text": "కదా", "model_id": "eleven_v4"} and "/v1?" in seen[0].full_url and "SECRET" not in seen[0].full_url


@pytest.mark.parametrize("code,detail,busy,says", [(429, {"message": "slow SECRET"}, True, "slow the key"), (401, {"status": "quota_exceeded", "message": "m"}, False, "used up"),
                                                   (401, {"status": "invalid_api_key", "message": "bad SECRET"}, False, "bad the key"), (503, "down", True, "down")])
def test_what_went_wrong_is_said_without_the_key(code, detail, busy, says):
    with pytest.raises(elevenlabs.Refused, match=says) as e:
        elevenlabs.speak("SECRET", "x", "v", open_=error(code, detail))
    assert isinstance(e.value, elevenlabs.Busy) is busy and "SECRET" not in str(e.value)


def test_the_key_is_found_in_the_second_place(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    monkeypatch.setattr(elevenlabs, "KEYS", [a, b])
    with pytest.raises(elevenlabs.Refused, match="key is missing"):
        elevenlabs.key()
    a.write_text("OTHER=1\n")
    b.write_text('ELEVENLABS_API_KEY="K"  # mine\n')
    assert elevenlabs.key() == "K"


def test_a_line_is_booked_first_and_paid_once(tmp_path, monkeypatch):
    did = []
    monkeypatch.setattr(elevenlabs, "key", lambda: "K")
    monkeypatch.setattr(elevenlabs, "speak", lambda key, text, voice: did.append(("asked", text)) or SOUND)
    v = speak.act(speak.person("el_story", speak.voices())[1], "secret")[0]
    book = lambda n: did.append(("booked", n))
    a = speak.ask("కదా", v, tmp_path, book)
    assert speak.ask("కదా", v, tmp_path, book) == a and did == [("booked", len("[whispers] కదా")), ("asked", "[whispers] కదా")]
    with pytest.raises(elevenlabs.Refused, match="nobody books"):
        speak.ask("వేరే", v, tmp_path)

    def no(n):
        raise core.Refused("over the limit")
    with pytest.raises(core.Refused):
        speak.ask("వేరే", v, tmp_path, no)
    assert len(did) == 2


def test_a_sound_that_never_came_is_not_booked_again(tmp_path, monkeypatch):
    booked, answers = [], [elevenlabs.Busy("slow down", 60), elevenlabs.Busy("slow down", 60), SOUND, SOUND]

    def say(key, text, voice):
        x = answers.pop(0)
        if isinstance(x, Exception):
            raise x
        return x
    monkeypatch.setattr(elevenlabs, "key", lambda: "K")
    monkeypatch.setattr(elevenlabs, "speak", say)
    v = speak.act(speak.person("el_story", speak.voices())[1], "calm")[0]
    for _ in range(2):
        with pytest.raises(elevenlabs.Busy):
            speak.ask("కదా", v, tmp_path, booked.append)
    f = speak.ask("కదా", v, tmp_path, booked.append)
    assert len(booked) == 1 and f.exists() and not list(tmp_path.glob("*.booked"))
    speak.ask("వేరే", v, tmp_path, booked.append)
    assert len(booked) == 2, "another sound is another payment"


def test_the_price_is_known_and_a_whole_film_stays_far_below_the_limit(studio):
    i = studio.begin()
    assert 0 < core.spend(studio.db, i, "Dubbing Artist", "elevenlabs_letter", 1500) < .5
    assert load("prices")["services"]["elevenlabs_letter"] == .00008
    with pytest.raises(core.Refused):
        core.spend(studio.db, i, "Dubbing Artist", "elevenlabs_letter", 1_000_000)
