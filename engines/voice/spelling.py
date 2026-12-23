"""Telugu in English letters for the subtitles, always spelled the same way. Guide: config/spelling.yaml"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

GUIDE = Path(__file__).resolve().parents[2] / "config" / "spelling.yaml"
CONS = dict(zip("కఖగఘఙచఛజఝఞటఠడఢణతథదధనపఫబభమయరఱలళవశషసహ",
                "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r r l l v sh sh s h".split()))
VOW = dict(zip("అఆఇఈఉఊఋఎఏఐఒఓఔ", "a aa i ee u oo ru e e ai o o au".split()))
SIGN = dict(zip("ాిీుూృెేైొోౌ", "aa i ee u oo ru e e ai o o au".split()))
SHORT = {"aa": "a", "ee": "i", "oo": "u"}
VIRAMA = "్"


@lru_cache(1)
def _guide() -> list[tuple[str, str]]:
    d = yaml.safe_load(GUIDE.read_text(encoding="utf-8"))["words"]
    return sorted(d.items(), key=lambda x: -len(x[0]))


def _letters(s: str) -> str:
    out, s = [], s.replace("\u200c", "").replace("\u200d", "").replace("జ్ఞ", "గ్న")
    for i, c in enumerate(s):
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if c in CONS:
            out.append(CONS[c] + ("" if nxt in SIGN or nxt == VIRAMA else "a"))
        elif c in VOW:
            out.append(VOW[c])
        elif c in SIGN:
            out.append(SIGN[c])
        elif c == "ం":
            out.append("n" if nxt and nxt in "కఖగఘఙచఛజఝఞటఠడఢణతథదధన" else "m")
        elif c == "ః":
            out.append("ha")
        elif c not in (VIRAMA, "ఁ"):
            out.append(c)
    if out and out[-1] in SHORT and len(out) > 1:
        out[-1] = SHORT[out[-1]]
    return re.sub(r"chch", "cch", "".join(out))


def roman(word: str) -> str:
    """One written word in English letters. Punctuation and English words stay as they are."""
    def one(m):
        w = m[0]
        for telugu, english in _guide():
            if w.startswith(telugu):
                rest = w[len(telugu):]
                if rest and rest[0] in SIGN:           # the ending replaces the last vowel: చోళ + ుడు = Choludu
                    english = re.sub(r"[aeiou]+$", "", english)
                elif rest and rest[0] == VIRAMA:
                    english = re.sub(r"a$", "", english)
                tail = _letters("క" + rest)[1:] if rest and rest[0] in SIGN else _letters(rest)
                return english + tail
        return _letters(w)
    return re.sub(r"[\u0c00-\u0c7f\u200c\u200d]+", one, word)
