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
