"""How the anchor says what is written. The script keeps its digits, because the code compares them with the reports, but the free Telugu voice can say
neither digits nor Latin letters. So 2,047 becomes words and BSNL becomes its letters, by rule and not by an agent."""
from __future__ import annotations

import re

ONES = "సున్నా ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది పదకొండు పన్నెండు పదమూడు పద్నాలుగు పదిహేను పదహారు పదిహేడు పద్దెనిమిది పందొమ్మిది".split()
TENS = "_ _ ఇరవై ముప్పై నలభై యాభై అరవై డెబ్బై ఎనభై తొంభై".split()
LETTERS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "ఏ బీ సీ డీ ఈ ఎఫ్ జీ హెచ్ ఐ జే కే ఎల్ ఎమ్ ఎన్ ఓ పీ క్యూ ఆర్ ఎస్ టీ యూ వీ డబ్ల్యూ ఎక్స్ వై జెడ్".split()))
NUM = r"\d[\d,]*(?:\.\d+)?"
TE = r"[\u0c00-\u0c7f]"


def number(n: int, more: bool = False) -> str:
    """Whole numbers in Indian counting. more: something follows, so "two hundreds" becomes "two hundred of"."""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (" " + ONES[n % 10] if n % 10 else "")
    for size, one, many, of in ((10_000_000, "కోటి", "కోట్లు", "కోట్ల"), (100_000, "లక్ష", "లక్షలు", "లక్షల"), (1000, "వెయ్యి", "వేలు", "వేల"), (100, "వంద", "వందలు", "వందల")):
        if n >= size:
            a, rest = divmod(n, size)
            if a == 1:
                head = ("నూట" if size == 100 else one) if rest else one
            else:
                head = f"{number(a, True)} {of if rest or more else many}"
            return head + (" " + number(rest, more) if rest else "")
    raise AssertionError


def _say(text: str, more: bool) -> str:
    whole, _, part = text.replace(",", "").partition(".")
    return number(int(whole), more and not part) + (" పాయింట్ " + " ".join(ONES[int(d)] for d in part) if part else "")


def say(text: str) -> str:
    """A line as the voice gets it."""
    t = text.translate({0x0C66 + i: str(i) for i in range(10)}).replace("₹", "రూ.")
    t = re.sub(rf"({NUM})\s*%", r"\1 శాతం", t)
    # rupees are written before the number and said after it
    t = re.sub(rf"రూ\.?\s*({NUM})(?:\s*(వేల|లక్ష|కోట్ల|కోటి){TE}*)?(?=\s|[.,!?]|$)", lambda m: f"{m[1]} " + {"వేల": "వేల ", "లక్ష": "లక్షల ", "కోట్ల": "కోట్ల ", "కోటి": "కోటి "}.get(m[2] or "", "") + "రూపాయలు", t)
    t = re.sub(r"(\d{1,2}):(\d\d)\b", lambda m: m[1] if m[2] == "00" else f"{m[1]} {m[2]}", t)
    t = re.sub(rf"({NUM})\s*[-–—]\s*({NUM})", lambda m: f"{m[1]} {'నుంచి ' if float(m[2].replace(',', '')) > float(m[1].replace(',', '')) else ''}{m[2]}", t)
    t = re.sub(rf"({TE}|[A-Z])[-–]?(?=\d)", r"\1 ", t)
    t = re.sub(r"\b[A-Z]{2,6}\b", lambda m: "".join(LETTERS[c] for c in m[0]), t)

    def one(m: re.Match) -> str:
        rest = t[m.end():]
        more = bool(re.match(rf"\s?{TE}", rest))
        if m[0] == "1" and rest.startswith(" ") and more and not re.search(r"\d (?:నుంచి )?$", t[:m.start()]):
            return "ఒక"
        return _say(m[0].rstrip(","), more) + ("," if m[0].endswith(",") else "")
    t = re.sub(NUM, one, t)
    t = re.sub(r"[–—:;/()\[\]\"“”‘’'|]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def problem(text: str) -> str:
    """The part the voice can not say, or ""."""
    m = re.search(r"\S*[A-Za-z\u0900-\u097f]\S*", say(text))
    return m[0] if m else ""
