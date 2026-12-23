"""Telugu script to rough Latin sound keys, so that రేవంత్ రెడ్డి and Revanth Reddy give the same key."""
from __future__ import annotations

import re
import unicodedata

CONS = dict(zip("కఖగఘఙచఛజఝఞటఠడఢణతథదధనపఫబభమయరఱలళవశషసహఴ",
                "k k g g n c c j j n t t d d n t t d d n p p b b m y r r l l v s s s h l".split()))
VOWEL = dict(zip("అఆఇఈఉఊఋఎఏఐఒఓఔ", "a a i i u u ru e e ai o o au".split()))
SIGN = dict(zip("ాిీుూృెేైొోౌ", "a i i u u ru e e ai o o au".split()))
VIRAMA, ANUSVARA = "్", "ం"


def latin(word: str) -> str:
    """Rough Latin spelling of a Telugu word."""
    out, open_a = [], False
    for ch in unicodedata.normalize("NFC", word):
        if ch in CONS:
            if open_a:
                out.append("a")
            out.append(CONS[ch])
            open_a = True
        elif ch in SIGN:
            out.append(SIGN[ch])
            open_a = False
        elif ch == VIRAMA:
            open_a = False
        elif ch in VOWEL or ch == ANUSVARA or ch == "ః":
            if open_a:
                out.append("a")
            out.append(VOWEL.get(ch, "n" if ch == ANUSVARA else "h"))
            open_a = False
        elif ch.isascii() and ch.isalnum():
            if open_a:
                out.append("a")
            out.append(ch.lower())
            open_a = False
    return "".join(out) + ("a" if open_a else "")


def sound(word: str) -> str:
    """Consonants only, with the letters that Telugu and English spell differently made equal."""
    w = latin(word) if re.search(r"[\u0c00-\u0c7f]", word) else word.lower()
    for a, b in (("tion", "sn"), ("sh", "s"), ("ch", "c"), ("ck", "k"), ("ph", "p"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("gh", "g"), ("kh", "k"), ("jh", "j"),
                 ("x", "ks"), ("ce", "se"), ("ci", "si"), ("cy", "sy"), ("c", "k") if not re.search(r"[\u0c00-\u0c7f]", word) and "ch" not in w else ("", ""),
                 ("w", "v"), ("f", "p"), ("z", "j"), ("q", "k")):
        if a:
            w = w.replace(a, b)
    w = re.sub(r"[mn](?=[kgcjtdpbs]|$)", "n", w)
    first = w[:1] if w[:1] in "aeiou" else ""
    w = re.sub(r"[aeiouyh]", "", w[1:] if first else w)
    return ("a" if first else "") + re.sub(r"(.)\1+", r"\1", w)


# endings that Telugu glues to a noun: in, to, of, from, with, and
_END = re.compile(r"(లోని|లోనే|లోకి|లోనూ|లో|కు|కి|కూ|కీ|కోసం|నుంచి|నుండి|పైన|పై|తోనే|తో|ను|ని|నూ|నీ|లకు|లను|లపై|లతో|ల|లు|లూ|గా|యొక్క|వద్ద|చే|కే|నే|దే)$")


def stem(word: str) -> str:
    for _ in range(2):
        w = _END.sub("", word)
        if len(w) < 3 or w == word:
            break
        word = w
    return word
