"""Mouth shapes for 3D characters from a voice file, with Rhubarb Lip Sync (MIT, free). Works for Telugu because it listens
to sounds, not words. Needs the Apple chip build made by build_tools.sh."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

RHUBARB = Path(__file__).resolve().parents[2] / "data" / "models" / "rhubarb-arm" / "rhubarb"
# A closed (m b p), B teeth nearly shut, C open, D wide open, E rounded, F pucker (u o), G teeth on lip (f v), H tongue up (l), X rest
SHAPES = "ABCDEFGHX"


def mouth(wav: Path | str) -> list[dict]:
    """[{"start", "end", "shape"}] covering the whole file. Kept next to the voice file, so it is made once."""
    wav = Path(wav); side = Path(f"{wav}.mouth.json")
    if not side.exists():
        if not RHUBARB.exists():
            raise RuntimeError("Rhubarb is not installed: run engines/voice/build_tools.sh")
        p = subprocess.run([RHUBARB, "-r", "phonetic", "-f", "json", "--extendedShapes", "GHX", "-q", wav], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError("mouth: " + p.stderr.strip()[-300:])
        cues = [{"start": c["start"], "end": c["end"], "shape": c["value"]} for c in json.loads(p.stdout)["mouthCues"]]
        side.write_text(json.dumps(cues), encoding="utf-8")
    return json.loads(side.read_text(encoding="utf-8"))
