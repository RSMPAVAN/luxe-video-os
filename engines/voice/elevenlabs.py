"""Speech from ElevenLabs. The owner chose it on 25 December 2026, because the free plan of Google has room for ten lines a day.
It costs money, so speak.py books the price before every line. Only the words of a script are sent."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://api.elevenlabs.io/v1/text-to-speech/{}?output_format=mp3_44100_128"
MODEL = "eleven_v4"                                       # speaks Telugu; the older Multilingual v2 does not
# The owner's key lives in the Encounter project. It is read there when a line is made, so there is no second copy to look after.
KEYS = [Path(__file__).resolve().parents[2] / ".env", Path.home() / "navura" / "encounter" / ".env"]
LANGS = ("te", "en")
TAGS = {"excited": "[excited] ", "sad": "[sad] ", "angry": "[angry] ", "secret": "[whispers] ", "funny": "[mischievously] "}      # how v4 is told to act


class Refused(RuntimeError):
    pass


class Busy(Refused):
    """ElevenLabs has no room now or cannot be reached. Try again after `seconds`."""
    def __init__(self, why: str, seconds: float):
        super().__init__(why)
        self.seconds = seconds


def key() -> str:
    """The owner's key. It is used for the request and never shown or written anywhere."""
    for f in KEYS:
        for x in f.read_text().splitlines() if f.exists() else []:
            k, _, v = x.partition("=")
            v = v.split(" #")[0].strip().strip("\"'")
            if k.strip() == "ELEVENLABS_API_KEY" and v:
                return v
    raise Refused("The ElevenLabs key is missing. It belongs in the .env file of the Encounter project")


def speak(key: str, text: str, voice: str, *, open_=urllib.request.urlopen) -> bytes:
    """An MP3 file, 44.1 kHz. One request and no second try here, because every request may cost money."""
    q = urllib.request.Request(URL.format(voice), json.dumps({"text": text, "model_id": MODEL}).encode(),
                               {"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        with open_(q, timeout=180) as r:
            sound = r.read()
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read())["detail"]
            why, kind = (str(d.get("message")), str(d.get("status"))) if isinstance(d, dict) else (str(d), "")
        except (ValueError, KeyError, TypeError):
            why, kind = f"error {e.code}", ""
        why = why[:300].replace(key, "the key")
        if "quota" in kind:
            raise Refused(f"The ElevenLabs credits of this month are used up. {why}") from None
        if e.code == 429 or e.code >= 500:
            raise Busy(why, 600) from None
        raise Refused(why) from None
    except OSError as e:
        raise Busy(f"ElevenLabs could not be reached ({type(e).__name__})", 600) from None
    if len(sound) < 1000:
        raise Refused("ElevenLabs answered without a voice")
    return sound
