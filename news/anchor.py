"""The anchor: the check that refuses a clip in which only the mouth moves, and the one place where a movement engine is plugged in.

The owner saw the first test (engines/talking/anchor.py, data/voicetest/anchor/anchor.mp4) and refused it: only the mouth moved. So a bulletin is made
only with an anchor that blinks, moves head and body, and uses the hands. Whether a gesture fits its words can not be measured: the owner sees that."""
from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from luxe import core, ff
from luxe.config import DATA, ROOT
from news.db import HERE, config

VENV = ROOT / "data" / "models" / "venv-talk" / "bin" / "python"
FACE = ROOT / "data" / "models" / "face" / "face_landmarker.task"
SHORTEST = 8                                                  # seconds. In less nobody can say how a person moves
# measured on 25 December 2026. The refused test clip: travel 0.033, turn 0.022, body 0.006, hands 0. All lengths are parts of the face's width
LEAST = {"blinks_per_minute": 6, "travel": .07, "turn": .04, "body": .012, "hands_share": .08}
MOST_BLINKS = 45
NOT_YET = "The bulletin is stopped: there is no anchor video yet in which the head, the body and the hands move like a real person. The picture posts go on as usual."

# name -> perform(sound file, file to write). An engine makes the anchor speak the whole bulletin. None is good enough yet, so the list is empty
ENGINES: dict[str, Callable[[Path, Path], None]] = {}


def measure(clip: Path) -> dict:
    if not VENV.exists() or not FACE.exists():
        raise core.Refused("The anchor can not be checked, because the tools for it are not installed. No bulletin goes out unchecked.")
    p = subprocess.run([VENV, HERE / "anchor_measure.py", clip, FACE], capture_output=True, text=True, timeout=900)
    if p.returncode:
        raise RuntimeError("The anchor check stopped: " + " ".join(p.stderr.splitlines()[-2:])[:300])
    return json.loads(p.stdout.splitlines()[-1])


def judge(m: dict) -> list[str]:
    """What is wrong with this anchor, in plain words. Empty: it may go on."""
    if m["seconds"] < SHORTEST:
        return [f"the clip is only {m['seconds']:.0f} seconds long, so nobody can say how she moves"]
    if m["face_seen"] < .8 or m["two_faces"] > .1:
        return ["one clear face is not seen all the time"]
    bad = []
    if m["blinks_per_minute"] < LEAST["blinks_per_minute"]:
        bad.append(f"the eyes hardly blink ({m['blinks_per_minute']:g} times a minute)")
    if m["blinks_per_minute"] > MOST_BLINKS:
        bad.append(f"the eyes blink too often ({m['blinks_per_minute']:g} times a minute)")
    if m["travel"] < LEAST["travel"] or m["turn"] < LEAST["turn"]:
        bad.append("the head hardly moves or turns")
    if m["body"] < LEAST["body"]:
        bad.append("the body does not move")
    if m["hands_seen"] < .1:
        bad.append("the hands are not in the picture")
    elif m["hands_share"] < LEAST["hands_share"] or m["gestures"] < max(1, m["looked_at"] / 20):
        bad.append("the hands do not move")
    return bad


def check(clip: Path) -> dict:
    """The line "anchor" for the list of checks. The numbers are kept beside the clip's own name, so the same file is not measured twice."""
    keep = DATA / "cache" / "anchor" / f"{core.sha(clip)}_2.json"
    if keep.exists():
        m = json.loads(keep.read_text())
    else:
        m = measure(clip)
        keep.parent.mkdir(parents=True, exist_ok=True)
        keep.write_text(json.dumps(m))
    bad = judge(m)
    return {"check": "anchor", "ok": not bad, "value": "Refused: " + ", ".join(bad) if bad else
            f"{m['blinks_per_minute']:g} blinks a minute, head and body move, hands move {m['hands_share'] * 100:.0f}% of the time", "measured": m}


def engine() -> Callable[[Path, Path], None] | None:
    return ENGINES.get(config()["anchor"]["engine"])


def ready() -> tuple[bool, str]:
    """Is it worth starting a bulletin? The finished clip of every bulletin is checked again."""
    return (True, "") if engine() else (False, NOT_YET)


def perform(sound: Path, to: Path) -> Path:
    """The anchor for this sound. A clip already lying at `to` is used as it is, so any clip from any tool can be tried."""
    if not to.exists():
        go = engine()
        if not go:
            raise core.Refused(NOT_YET)
        to.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=to.parent) as t:
            part = Path(t) / to.name
            go(sound, part)
            part.replace(to)
    have, want = ff.info(to)["seconds"], ff.info(sound)["seconds"]
    if have < want - .5:
        raise core.Refused(f"The bulletin is stopped: the anchor speaks for {have:.0f} seconds and the news needs {want:.0f}.")
    return to
