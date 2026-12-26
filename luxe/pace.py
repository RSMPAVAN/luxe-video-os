"""How long a script takes when its own voices speak it, before any voice is paid for. The numbers are in config/voice_pace.yaml."""
from __future__ import annotations

import re

import yaml

from luxe.config import LIMITS, ROOT, load

LEAD, GAP, TAIL, ENDING, SPARE = .35, .22, .7, 2.2, .04      # seconds, and the share an estimate may be wrong
FASTEST = 1.15                                               # how much a voice may be played faster, if the look of the show says nothing else
LETTER = re.compile(r"[\u0c05-\u0c39\u0c58-\u0c61]")


def letters(line: dict) -> float:
    """Telugu letters carry a sound each, two Latin letters make about one, and a digit is a whole word."""
    t = line.get("te_script") or ""
    n = len(LETTER.findall(t))
    if not n:                                                 # not in Telugu script: a word has about 3.3 of them
        return 3.3 * len((line.get("te") or "").split())
    return n + len(re.findall(r"[A-Za-z]", t)) / 2 + 3 * len(re.findall(r"\d", t))


def look(f: dict) -> dict:
    p = ROOT / "packs" / f["format"] / "look.yaml"
    return yaml.safe_load(p.read_text()) if p.exists() else {}


def speaking(line: dict, k: dict, rates: dict | None = None) -> float:
    rates = rates or load("voice_pace")
    cast = {w.lower(): v for w, v in (k.get("cast") or {}).items()}
    return letters(line) / rates.get(cast.get((line.get("speaker") or "").lower()), rates["unknown"])


def measure(lines: list[dict], k: dict) -> tuple[float, float, int]:
    """Seconds of words at the natural pace, seconds without words, and the number of spoken lines."""
    said, rates = [x for x in lines if (x.get("te") or "").strip()], load("voice_pace")
    return sum(speaking(x, k, rates) for x in said), sum(float(x.get("seconds") or 0) for x in lines if not (x.get("te") or "").strip()), len(said)


def seconds(lines: list[dict], k: dict) -> float:
    """The whole film with its ending, at the natural pace."""
    talk, still, n = measure(lines, k)
    return LEAD + talk + still + GAP * n + TAIL + ENDING


def too_long(lines: list[dict], k: dict, most: float | None = None) -> str:
    """One sentence if the voices cannot say this in the longest allowed film, even at their fastest. Otherwise empty."""
    talk, still, n = measure(lines, k)
    room = (most or LIMITS["film_seconds"][1]) - LEAD - TAIL - ENDING - GAP * n - still
    top = k.get("fastest", FASTEST)
    if talk <= room * top / (1 + SPARE):
        return ""
    words = sum(len(x["te"].split()) for x in lines if (x.get("te") or "").strip())
    fit = max(0, int(words * room * top / (1 + SPARE) / talk))
    return (f"The voices of this show need about {talk / top:.0f} seconds for these words, even at their fastest, and only {max(0, room):.0f} are free. "
            f"Use at most {fit} Telugu words instead of {words}, or shorten the silent lines.")
