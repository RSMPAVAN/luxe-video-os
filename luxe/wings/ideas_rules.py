"""What code can see in an idea before a film starts, said in plain words.

Blocks: rules about safety, rights or the order of work in the owner's bible. Warnings: matters of taste, where he decides.
Code finds words, not meaning. The crew and the owner's yes to the script look at the meaning."""
from __future__ import annotations

import re
from hashlib import sha256

from luxe.wings import movies_rules

NO = re.compile(r"\b(?:no|not|never|without|avoid|don't|dont|do not|nothing about)\b(?:[^\w.!?\n]+\w+){0,4}[^\w.!?\n]*$", re.I)
ANIMALS = ("Dog", "Cat", "Cow", "Buffalo")

EVERYWHERE = [
    (r"\b(?:prophets?|paigambar|pravakta)\b|ప్రవక్త", "Prophets are never pictured. Tell the story without one."),
    (r"\b(?:use|play|put|add|show|insert)\b[^.\n]{0,40}\b(?:movie|film|cinema)\b[^.\n]{0,15}\b(?:songs?|clips?|scenes?|footage)\b",
     "Songs and clips from movies are not ours to use. Take that part out, or describe the feeling you want."),
    (r"\b(?:copy|remake|recreate|clone)\b[^.\n]{0,40}\b(?:video|reel|short|channel|script|episode|ad)\b",
     "We learn from others and never copy them. Say what you like about it, and the crew makes our own version."),
]
SHOW = {
    "animals": [
        (r"\b(?:kill(?:s|ed|ing)?|murder\w*|slaughter\w*|tortur\w+|blood|butcher\w*|(?:beat|kick|hit|hurt)(?:s|en|ed|ing)? (?:the|a) (?:dog|cat|cow|buffalo|calf|puppy|kitten|hen|chick)s? with)\b|చంప|రక్తం",
         "Animal stories have no cruelty. Change that part."),
        (r"\b(?:sex\w*|nude|naked|vulgar|porn\w*|mating)\b", "Animal stories stay clean. Change that part."),
    ],
    "potta_man": [
        (r"\b(?:quotas?|castes?|casteist|religions?|religious|hindus?|muslims?|christians?|bjp|congress|brs|tdp|ysrcp|janasena|aimim)\b|కులం|కులాల|మతం|మతాల|కోటా",
         "Potta Man never talks about quota, caste, religion or parties. Change that part."),
        (r"\b(?:sex\w*|nude|naked|vulgar|porn\w*)\b", "Potta Man uses no vulgar jokes. Change that part."),
    ],
    "news": [(r"\b(?:bigg? ?boss|reality shows?)\b|బిగ్ ?బాస్|రియాలిటీ షో", "The News Desk never covers reality shows.")],
}
ON_HOLD = re.compile(r"\bmahatma\b|^\s*(?:m\.? ?k\.? ?)?gandhi(?:ji)?\b|గాంధీ", re.I)      # as the guest. "Indira Gandhi" and "his quarrel with Gandhi" are free
SERIOUS = re.compile(r"\b(?:rap(?:e|es|ed|ist)|harass\w*|molest\w*|sexual assault|acid attack|victims?|what was she wearing|eve[ -]teas\w+|domestic violence)\b|వేధింపు|అత్యాచార", re.I)
SOFT = {
    "animals": [
        (r"\b(?:laugh(?:s|ing)? at the cow|cow (?:is|as|becomes) (?:the|a) (?:joke|fool)|(?:fool|mock|tease)s? the cow)\b", "The cow is never the joke in this show. The crew will let her win."),
        (r"\b(?:gods?|goddess\w*|prayers?|praying|puja|pooja)\b|దేవుడ|పూజ", "The fun comes from food, decorations and chaos, never from gods or prayers. The crew keeps to that."),
    ],
    "explainers": [(r"\bkohinoor\b|కోహినూర్", "Kohinoor is an overused topic. An unusual one works better.")],
}


def _hit(rx, text: str) -> bool:
    """The words are there, and not only as "no movie songs"."""
    return any(not NO.search(text[max(0, m.start() - 60):m.start()]) and not re.search(r"\b(?:no|not|never|without)\b", m.group(), re.I) for m in re.finditer(rx, text, re.I))


def warning(kind: str, text: str) -> dict:
    return {"id": f"{kind}-{sha256(text.encode()).hexdigest()[:8]}", "kind": kind, "text": text}


def blocks(show: str, text: str) -> list[str]:
    return [say for rx, say in (*EVERYWHERE, *SHOW.get(show, ())) if _hit(rx, text)]


def serious(text: str) -> bool:
    return bool(SERIOUS.search(text))


def soft(show: str, text: str) -> list[dict]:
    out = [warning("look", say) for rx, say in SOFT.get(show, ()) if _hit(rx, text)]
    if show == "movie_reviews":
        out += [warning("look", f"Movie films never use {name}. The crew leaves it out.") for name, rx in movies_rules.FORBIDDEN if _hit(rx, text)]
    return out


def lead(text: str) -> str:
    """The animal it is about, if only one is named."""
    got = [a for a in ANIMALS if re.search(rf"\b{a}s?\b", text, re.I)]
    return got[0] if len(got) == 1 else ""
