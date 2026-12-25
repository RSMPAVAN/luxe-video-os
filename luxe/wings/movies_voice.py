"""The owner's voice note becomes text on this Mac, with the Whisper model that already checks our own voices. Nothing leaves the Mac and it costs nothing."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

from luxe import ff
from luxe.config import ROOT

PYTHON = ROOT / "data" / "models" / "venv-voice" / "bin" / "python"
CHECK = ROOT / "engines" / "voice" / "check.py"
TYPES, MAX_MB, MAX_SECONDS, PIECE = (".webm", ".m4a", ".mp3", ".wav"), 40, 600, 12


def ready() -> bool:
    return PYTHON.exists() and (ROOT / "data" / "models" / "whisper-te").exists()


def cuts(total: float, silences: list[float]) -> list[tuple[float, float]]:
    """Short pieces, cut where he breathes. One long piece of Telugu does not fit into the model and its end would be lost."""
    out, a = [], 0.0
    while total - a > PIECE:
        b = max((s for s in silences if a + 3 < s <= a + PIECE), default=a + PIECE)
        out.append((a, b))
        a = b
    return [*out, (a, total)] if total - a > .3 or not out else out


def listen(note: Path, lang: str = "te") -> str:
    """One line of text for each piece. Raises an error with a plain sentence."""
    if not ready():
        raise RuntimeError("The tool that turns speech into text is not installed on this Mac.")
    with tempfile.TemporaryDirectory(prefix="luxe-note-") as t:
        wav = Path(t) / "note.wav"
        ff.run("-i", note, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav)
        quiet = [(float(a) + float(b)) / 2 for a, b in re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+)", ff.run("-i", wav, "-af", "silencedetect=n=-32dB:d=0.25", "-f", "null", "-"), re.S)]
        jobs = []
        for n, (a, b) in enumerate(cuts(ff.info(wav)["seconds"], quiet)):
            p = Path(t) / f"{n}.wav"
            ff.run("-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", wav, "-c:a", "pcm_s16le", p)
            jobs.append({"file": str(p), "lang": lang, "text": ""})
        job = Path(t) / "job.json"
        job.write_text(json.dumps(jobs), encoding="utf-8")
        r = subprocess.run([ROOT / "scripts" / "heavy.sh", PYTHON, CHECK, job], capture_output=True, text=True, timeout=7200)
        if r.returncode:
            raise RuntimeError("The speech tool stopped before it was done.")
        return "\n".join(h for x in json.loads(r.stdout.splitlines()[-1]) if (h := x["heard"].strip()))
