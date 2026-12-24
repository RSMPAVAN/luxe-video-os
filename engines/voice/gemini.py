"""Speech from Google's Gemini. Telugu is on Google's list. Needs the owner's own key; with a key without billing it costs nothing.
Only the words of a script are sent. On the free plan Google may read what is sent, so never send anything private."""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = "gemini-3.8-flash-tts"


class Refused(RuntimeError):
    pass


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
                why = json.loads(e.read())["error"]["message"][:300]
            except (ValueError, KeyError, TypeError):
                why = f"error {e.code}"
            if e.code in (429, 500, 503) and n < tries - 1:
                sleep(25)
                continue
            raise Refused(why.replace(key, "the key")) from None
        for s in d.get("steps", []):
            for c in s.get("content") or []:
                if c.get("data"):
                    wav = base64.b64decode(c["data"])
                    if wav[:4] == b"RIFF":
                        return wav
        if n == tries - 1:
            raise Refused("Google answered without a voice")
    raise Refused("Google is busy")
