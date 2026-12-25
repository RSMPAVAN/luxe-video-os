"""Speech from Google's Gemini. Telugu is on Google's list. Needs the owner's own key; with a key without billing it costs nothing.
Only the words of a script are sent. On the free plan Google may read what is sent, so never send anything private."""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = "gemini-3.8-flash-tts"
ENV = Path(__file__).resolve().parents[2] / ".env"       # where scripts/connect_voice.py keeps the key
# how every line is spoken, before the style of the character. The owner chose the voices with exactly these Telugu words.
WAY = {"te": "Natural everyday Telugu of Andhra and Telangana, as people talk at home, with soft dental sounds, never bookish, never like a reader. ",
       "en": "Natural everyday Indian English, as people talk at home, never like a reader. "}


class Refused(RuntimeError):
    pass


class Busy(Refused):
    """The free plan has no room now, or Google cannot be reached. Try again after `seconds`; nothing is ever moved to a paid plan."""
    def __init__(self, why: str, seconds: float):
        super().__init__(why)
        self.seconds = seconds


def key() -> str:
    """The owner's key. It is used for the request and never shown or written anywhere."""
    for x in ENV.read_text().splitlines() if ENV.exists() else []:
        k, _, v = x.partition("=")
        if k.strip() == "GEMINI_API_KEY" and v.strip().strip("\"'"):
            return v.strip().strip("\"'")
    raise Refused("The Gemini key for the voices is missing. Open Connect voice.command and paste the key once")


def _wait(e: dict, code: int) -> float:
    """How long Google asks us to wait. The limit of a day comes back at midnight in California, so look once an hour."""
    text = json.dumps(e)
    if code == 429 and re.search(r"per[ _]?day|daily", text, re.I):
        return 3600
    m = re.search(r'"retryDelay":\s*"([\d.]+)s"', text) or re.search(r"retry in ([\d.]+)\s*s", text)
    return min(3600, max(60, float(m[1]) + 5)) if m else 120


def speak(key: str, text: str, voice: str, style: str, *, tries: int = 4, open_=urllib.request.urlopen, sleep=time.sleep) -> bytes:
    """A WAV file, 24 kHz mono."""
    body = {"model": MODEL, "input": [{"type": "user_input", "content": [{"type": "text", "text": text, "annotations": [{"type": "speech_metadata", "style": style}]}]}],
            "response_format": {"type": "audio"}, "generation_config": {"speech_config": [{"voice": voice}]}}
    for n in range(tries):
        q = urllib.request.Request(URL, json.dumps(body).encode(), {"x-goog-api-key": key, "Content-Type": "application/json"})
        try:
            with open_(q, timeout=180) as r:
                d = json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                d = json.loads(e.read())["error"]
                why = d["message"][:300]
            except (ValueError, KeyError, TypeError):
                d, why = {}, f"error {e.code}"
            if e.code in (429, 500, 503):
                if n < tries - 1:
                    sleep(25)
                    continue
                raise Busy(why.replace(key, "the key"), _wait(d, e.code)) from None
            raise Refused(why.replace(key, "the key")) from None
        except (OSError, ValueError) as e:                # no network, or an answer cut off in the middle
            raise Busy(f"Google could not be reached ({type(e).__name__})", 300) from None
        for s in d.get("steps", []):
            for c in s.get("content") or []:
                if c.get("data"):
                    wav = base64.b64decode(c["data"])
                    if wav[:4] == b"RIFF":
                        return wav
        if n == tries - 1:
            raise Refused("Google answered without a voice")
    raise Refused("Google is busy")
