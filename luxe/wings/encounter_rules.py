"""The rules of The Encounter that a program can check: who may be a guest, and what a script must have. Each check gives plain sentences, or nothing."""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from difflib import SequenceMatcher

S, I, B = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}


def _obj(**p) -> dict:
    return {"type": "object", "required": list(p), "properties": p}


def _list(x: dict, lo: int = 0, hi: int | None = None) -> dict:
    return {"type": "array", "items": x, "minItems": lo, **({"maxItems": hi} if hi else {})}


def _one(*names) -> dict:
    return {"type": "string", "enum": list(names)}


FIELDS = ("freedom and public life", "science", "cinema and theatre", "music and dance", "literature", "sport", "business", "medicine", "art and design", "teaching", "exploration")
OWN_WORDS = ("speech", "letter", "book", "interview")            # what an answer may rest on
PARTS = ("hook", "entry", "topic", "final_question", "final_answer", "closing")
KINDS = ("question", "answer", "reaction", "follow_up", "interruption", "pause", "greeting", "statement")

GUESTS = _obj(guests=_list(_obj(
    name=S, field=_one(*FIELDS), who=S, why=S, state=_one("dead", "living", "unknown"), died=S, died_source=S, sacred=B,
    topics=_list(_obj(title=S, question=S, sources=_list(_obj(title=S, link=S, kind=_one(*OWN_WORDS, "archive", "other")), 1, 4)), 5, 5)), 5, 5))
FACT = _obj(topic=I, claim=S, words=S, title=S, link=S, kind=_one(*OWN_WORDS, "archive", "other"), confidence=_one("certain", "likely", "debated"))
FACTS = _obj(facts=_list(FACT, 12, 40), careful=S)
LINE = _obj(part=_one(*PARTS), topic=I, speaker=_one("Nithya", "Guest"), kind=_one(*KINDS), te=S, te_script=S, en=S, factual=B, sources=_list(I),
            feeling=S, action=S, camera=S, picture=S, sound=S, key_words=S, seconds={"type": "number"})
HOOK = _obj(te=S, te_script=S, en=S, why=S)
_SCRIPT = dict(title=S, hooks=_list(HOOK, 3, 3), best_hook=I, lines=_list(LINE, 40, 170), post=_obj(title=S, summary=S, hashtags=_list(S, 3, 12)))
SCRIPT = _obj(**_SCRIPT)
CHECKED = _obj(**_SCRIPT, changed=_list(S), careful=S, neutral=B, neutral_why=S)
RECHECKED = _obj(lines=_list(_obj(id=I, supported=B, factual=B, sources=_list(I), note=S)), new_facts=_list(FACT))
LOOK = _obj(face=_obj(age=S, notes=S, references=_list(_obj(what=S, link=S, licence=S, free=B), 0, 6)), outfit=_obj(guest=S, why=S, nithya=S),
            voice=_obj(recording=_obj(found=B, title=S, link=S, licence=S, free=B, clear=B), designed=_obj(age=S, region=S, way_of_speaking=S, description=S), why=S), careful=S)


def key(name: str) -> str:
    """The same person written in two ways should give the same key: accents, titles, dots and spaces do not count."""
    t = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\(.*?\)", " ", t)
    words = [w for w in re.findall(r"[a-z]+", t) if w not in ("dr", "sir", "shri", "sri", "smt", "mr", "mrs", "ms", "prof", "pandit", "ustad", "netaji", "the")]
    return "".join(words)


def on_hold(name: str) -> bool:
    """The owner put the Gandhi episode of the older project on hold."""
    k = key(name)
    return k in ("gandhi", "gandhiji", "mkgandhi") or ("gandhi" in k and ("mahatma" in k or "mohandas" in k))


def is_link(x: str) -> bool:
    return bool(re.fullmatch(r"https?://[^\s/]+\.[^\s/]+(/\S*)?", (x or "").strip()))


def is_living(g: dict, today: date) -> bool:
    """Only a dated death with a source makes a person historical. Everything else means living."""
    m = re.match(r"(\d{4})(-\d{2}-\d{2})?$", (g.get("died") or "").strip())
    return not (g.get("state") == "dead" and m and g["died"].strip() <= (today.isoformat() if m[2] else str(today.year)) and is_link(g.get("died_source")))


def guest_problems(guests: list[dict], used: set[str], today: date) -> list[str]:
    bad, keys = [], [key(g["name"]) for g in guests]
    if len(guests) != 5 or len(set(keys)) != 5 or "" in keys:
        bad.append("There must be five different people.")
    if len({g["field"] for g in guests}) < 4:
        bad.append("The five people must come from at least four different fields.")
    if sum(not is_living(g, today) for g in guests) < 2:
        bad.append("At least two people must be historical, with the date of death and a page that shows it.")
    for g in guests:
        if key(g["name"]) in used:
            bad.append(f"{g['name']} was already a guest.")
        if on_hold(g["name"]):
            bad.append(f"{g['name']} is on hold by the owner.")
        if g.get("sacred"):
            bad.append(f"{g['name']} is a prophet or a god and is never pictured.")
        titles = {t["title"].strip().lower() for t in g["topics"]}
        if len(g["topics"]) != 5 or len(titles) != 5 or "" in titles:
            bad.append(f"{g['name']} needs five different topics.")
        if any(not t["sources"] or not all(is_link(x["link"]) for x in t["sources"]) for t in g["topics"]):
            bad.append(f"Every topic of {g['name']} needs a source with a full link.")
        elif weak := [t["title"] for t in g["topics"] if not any(x["kind"] in OWN_WORDS for x in t["sources"])]:
            # the script needs the person's own words for every topic, so a topic without them would only fail on Tuesday
            bad.append(f"{g['name']}: no speech, letter, book or interview behind the topic {', '.join(weak)}.")
    return bad


def fact_problems(facts: list[dict]) -> list[str]:
    bad = []
    if any(not is_link(x["link"]) for x in facts):
        bad.append("Every fact needs a full link.")
    for n in range(1, 6):
        if sum(x["topic"] == n and x["kind"] in OWN_WORDS for x in facts) < 2:
            bad.append(f"Topic {n} needs at least two facts from the person's own speeches, letters, books or interviews.")
    return bad


# -- the script -------------------------------------------------------------------------------------------
WORDS_A_SECOND, TURN = 2.0, .35                                     # measured on Nithya's voice: about 120 words a minute
SHORTEST, LONGEST = 300, 600
POLITICS = {"bjp", "congress", "tdp", "ysrcp", "brs", "trs", "janasena", "aap", "dmk", "aiadmk", "shivsena", "rss", "modi", "rahul", "jagan", "chandrababu", "kcr", "ktr", "revanth",
            "pawan", "minister", "ministers", "mla", "mlas", "mp", "mps", "election", "elections", "vote", "votes", "voting", "opposition", "politician", "politicians", "politics",
            "political", "caste", "castes", "religion", "religions", "hindu", "hindus", "muslim", "muslims", "christian", "christians", "sikh", "sikhs", "reservation", "reservations",
            "mantri", "ennika", "ennikalu", "votu", "otu", "kulam", "matam", "rajakeeyam", "rajakeeyalu", "nayakudu", "పార్టీ", "ఎన్నిక", "ఎన్నికలు", "ఓటు", "మంత్రి", "కులం", "మతం", "రాజకీయం", "రాజకీయాలు",
            "బీజేపీ", "కాంగ్రెస్", "మోదీ"}


def words(t: str) -> list[str]:
    # \w leaves out the vowel signs of Telugu, so the words are cut at spaces and punctuation
    return [w for w in re.split(r"[\s.,!?;:\"'“”‘’()\[\]…।/\-–—]+", (t or "").lower()) if w]


def silent(x: dict) -> bool:
    return not x["te"].strip() and not x["te_script"].strip()


def seconds(lines: list[dict]) -> float:
    return round(sum((x.get("seconds") or 0) if silent(x) else len(words(x["te_script"])) / WORDS_A_SECOND + TURN for x in lines), 1)


def _within(part: str, whole: str) -> bool:
    a, b = words(part), words(whole)
    return len(a) >= 3 and any(b[i:i + len(a)] == a for i in range(len(b) - len(a) + 1))


def mark(script: dict) -> dict:
    """What must be on the screen is set here, so it does not depend on the writer."""
    for x in script["lines"]:
        x["imagined"] = x["part"] == "final_answer" and x["speaker"] == "Guest"
        x["on_screen"] = "Imagined answer. AI recreation" if x["imagined"] else "AI recreation"
        if x["imagined"]:
            x.update(factual=False, sources=[])
        elif needs_source(x):
            x["factual"] = True
    first = next((x for x in script["lines"] if x["part"] == "hook" and not silent(x)), None)
    home = first and next((x for x in script["lines"] if x["part"] not in ("hook",) and _within(first["te_script"], x["te_script"])), None)
    if home:                                                        # the opening line is the same sentence again: same source, same label
        first.update({k: home[k] for k in ("factual", "sources", "imagined", "on_screen")})
    script.update(ai_label="AI recreation", place="LUXE STUDIOS, the interview stage", length_seconds=seconds(script["lines"]))
    return script


def needs_source(x: dict) -> bool:
    """An answer needs a source. Calling an answer a reaction does not help: more than eight words count as an answer."""
    return x["speaker"] == "Guest" and x["part"] == "topic" and not silent(x) and (x["kind"] in ("answer", "statement") or len(words(x["te_script"])) > 8)


def script_problems(script: dict, living: bool = False, edited: bool = False) -> list[str]:
    """edited: the owner changed words himself. Then the shape of his own lines is his choice, and only the firm rules are checked."""
    lines, bad = script["lines"], []
    kind = {s["number"]: s.get("kind") for s in script.get("sources", [])}
    for n, x in enumerate(lines, 1):
        if set(x["sources"]) - set(kind):
            bad.append(f"Line {n} names a source that does not exist.")
        if needs_source(x) and not any(kind.get(i) in OWN_WORDS for i in x["sources"]):
            bad.append(f"Line {n} is an answer without a real speech, letter, book or interview behind it.")
        if bool(x["te"].strip()) != bool(x["te_script"].strip()):
            bad.append(f"Line {n} is written in only one of the two scripts.")
    order = [PARTS.index(x["part"]) for x in lines]
    if order != sorted(order) or set(order) != set(range(len(PARTS))):
        bad.append("The order must be hook, entry, five topics, final question, final answer, closing.")
    topics = [x["topic"] for x in lines if x["part"] == "topic"]
    if topics != sorted(topics) or set(topics) != {1, 2, 3, 4, 5}:
        bad.append("The five topics must come one after the other, numbered 1 to 5.")
    ask = " ".join(x["en"].lower() for x in lines if x["part"] == "final_question" and x["speaker"] == "Nithya")
    if "what would you do" not in ask or (not living and "if you were alive today" not in ask) or "india" not in ask:
        bad.append("The final question must be: if you were alive today, what would you do in this Indian situation?" if not living else
                   "The final question must ask what the guest would do in this Indian situation.")
    if not any(x["part"] == "final_answer" and x["speaker"] == "Guest" and not silent(x) for x in lines):
        bad.append("The guest must answer the final question.")
    if found := {w for x in lines if x["part"] in ("final_question", "final_answer", "closing") for t in ("en", "te", "te_script") for w in words(x[t])} & POLITICS:
        bad.append(f"The final question, its answer and the closing must stay away from politics, religion and caste. Take out: {', '.join(sorted(found))}.")
    if not SHORTEST <= (t := seconds(lines)) <= LONGEST:
        bad.append(f"The episode would last about {t / 60:.1f} minutes. It must be 5 to 10.")
    if edited:
        return bad
    if not any(not silent(x) for x in lines if x["part"] == "closing"):
        bad.append("The closing needs one line to remember.")
    if {x["speaker"] for x in lines if x["part"] == "entry"} != {"Nithya", "Guest"}:
        bad.append("In the entry both must appear and greet.")
    for t in range(1, 6):
        here = [x for x in lines if x["part"] == "topic" and x["topic"] == t]
        have = {(x["speaker"], x["kind"]) for x in here}
        missing = [n for n, k in (("a question by Nithya", ("Nithya", "question")), ("an answer", ("Guest", "answer")), ("a reaction by Nithya", ("Nithya", "reaction")),
                                  ("a follow-up by Nithya", ("Nithya", "follow_up"))) if k not in have]
        if missing:
            bad.append(f"Topic {t} is not a real conversation yet. Missing: {', '.join(missing)}.")
    if sum(x["kind"] == "pause" for x in lines) < 3 or not any(x["kind"] == "interruption" for x in lines):
        bad.append("The conversation needs at least three pauses and one small interruption.")
    if any(silent(x) and not .3 <= (x.get("seconds") or 0) <= 6 for x in lines):
        bad.append("A silent line needs a length between 0.3 and 6 seconds.")
    if not all(x["action"].strip() for x in lines):
        bad.append("Every line needs an action: what both do with face, eyes and hands.")
    said = [x["te_script"] for x in lines if x["part"] != "hook"]
    if len(script["hooks"]) != 3 or not all(any(_within(h["te_script"], t) for t in said) for h in script["hooks"]):
        bad.append("Each of the three hooks must be a line that is really spoken later in the episode, word for word.")
    first = next((x for x in lines if not silent(x)), None)
    if not 0 <= script["best_hook"] <= 2 or not first or words(script["hooks"][min(2, max(0, script["best_hook"]))]["te_script"]) != words(first["te_script"]):
        bad.append("The episode must open with the best hook, word for word.")
    return bad


def change(old: dict, new: dict) -> tuple[float, float]:
    """How much of the script is different, from 0 to 1: all words, and only the words of the guest. A line given to the other speaker counts as changed."""
    def said(s: dict, who: str | None) -> list[str]:
        return [f"{x['speaker']}:{w}" for x in s["lines"] if who in (None, x["speaker"]) for w in words(x["te_script"])]
    return tuple(round(1 - SequenceMatcher(None, said(old, w), said(new, w), autojunk=False).ratio(), 4) for w in (None, "Guest"))
