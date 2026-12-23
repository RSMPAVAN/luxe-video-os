"""Writes down what a voice file says, with a local Whisper model. Runs in the voice environment: check.py job.json
job: [{"file", "lang", "text"}]. Prints a JSON list with `heard` and `wrong`, the share of letters that differ."""
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
from faster_whisper import WhisperModel

MODELS = Path(__file__).resolve().parents[2] / "data" / "models"


def plain(s):
    return re.sub(r"[\W_\u200c\u200d]+", "", re.sub(r"[\u0c00-\u0c7f]+", lambda m: m[0].replace("్", "~"), s)).lower()


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        old, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            old, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, old + (x != y))
    return row[-1]


if __name__ == "__main__":
    out, loaded = [], {}
    for j in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")):
        name = str(MODELS / "whisper-te") if j["lang"] == "te" else "Systran/faster-whisper-small"
        m = loaded.setdefault(name, None) or WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4)
        loaded[name] = m
        seg, _ = m.transcribe(j["file"], language=j["lang"], beam_size=1, temperature=0, without_timestamps=True, condition_on_previous_text=False)
        heard = " ".join(s.text.strip() for s in seg)
        a, b = plain(j["text"]), plain(heard)
        out.append({"file": j["file"], "heard": heard, "wrong": round(distance(a, b) / max(len(a), 1), 3)})
    print(json.dumps(out, ensure_ascii=False))
