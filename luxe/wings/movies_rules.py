"""The owner's rules for movie reviews that code can check: the four levels, forbidden words, invented quotes, copied posts, opinions he never gave."""
from __future__ import annotations

import re

# key: (name, name as it is said in Telugu, meaning). The names and meanings are the bible's. There is no fifth level.
LEVELS = {"full": ("Full theatre whistles", "ఫుల్ థియేటర్ విజిల్స్", "Go with your whole gang"),
          "good": ("Good whistles", "గుడ్ విజిల్స్", "Worth a watch"),
          "one_uncle": ("One uncle whistled", "ఒక అంకుల్ విజిల్ వేశాడు", "Only for some people"),
          "not_found": ("Whistle not found", "విజిల్ నాట్ ఫౌండ్", "Wait for OTT")}
METER = "ఈల మీటర్"
I_WATCHED = "I watched it, and here's what I felt"
NUMBER = r"(?:\d+(?:\.\d+)?|half|one|two|three|four|five)"
FORBIDDEN = [("a star rating", rf"\b\d(?:\.\d+)?[\s-]*stars?\b|\bstar ratings?\b|\bratings?\b|\b(?:give|gives|gave|get|gets|got)\s+(?:it\s+)?{NUMBER}\s+stars?\b|\b{NUMBER}\s*(?:/|out of)\s*(?:5|10|five|ten)\b|రేటింగ్"),
             ("box office talk", r"\bbox[\s-]*office\b|\bcollections?\b|\bgross(?:ed|es)?\b|బాక్సాఫీస్|బాక్స్\s*ఆఫీస్|కలెక్షన్|వసూళ్"),
             ("a fan war", r"\bfan[\s-]*wars?\b|ఫ్యాన్\s*వార్")]
QUOTE = re.compile(r"[\"“”«»]([^\"“”«»]+)[\"“”«»]")
SOMEBODY = re.compile(r"\b(?:a|an|one|another|some|my)\s+(?:young\s+|old\s+)?(?:fan|viewer|uncle|aunty|guy|man|woman|girl|boy|person|student|audience member)s?\s+(?:said|says|told|tells|shouted|shouts|wrote|commented|asked)\b", re.I)

# lines that were true only in the week of the release
SHOW_EN, SHOW_TE = r"release\w*|theat(?:re|er)s?|cinemas?|tickets?|shows?", "రిలీజ్|విడుదల|థియేటర్|టికెట్|షో"      # "today" alone may belong to the story
STALE = [r"\b(?:releas(?:ing|es?)|coming|arriv(?:ing|es)|hits?|hitting|out)\s+(?:in\s+(?:theatres|theaters|cinemas)\s+)?(?:on\s+)?(?:this|next|coming|today|tomorrow|tonight)(?:\s+(?:week|weekend|month|monday|tuesday|wednesday|thursday|friday|saturday|sunday))?\b",
         r"\b(?:this|next|coming)\s+(?:friday|weekend|week)\b", r"\breleas(?:ed|es|ing)\s+(?:today|yesterday|tomorrow|tonight)\b",
         rf"\b(?:today|tomorrow|tonight)\b(?=[^.!?\n]{{0,25}}\b(?:{SHOW_EN})\b)|\b(?:{SHOW_EN})\b[^.!?\n]{{0,25}}\b(?:today|tomorrow|tonight)\b",
         r"\bcoming soon\b", r"\bnow (?:showing|playing|running|in (?:theatres|theaters|cinemas))\b", r"\bin (?:theatres|theaters|cinemas) (?:now|today)\b", r"\bjust released\b", r"\bnew release\b",
         r"\bbook (?:your |the )?tickets?\b", r"\bfirst day first show\b",
         r"\b(?:ee|i|vacche|vache|next)\s+(?:shukravaaram|shukravaram|sukravaram|friday|vaaram|varam|week|weekend)\b", rf"\b(?:repu|ellundi|ninna|ivala|ivaala|ee\s*roju)\b(?=[^.!?\n]{{0,25}}\b(?:{SHOW_EN}|vidudala))",
         r"\b(?:release|vidudala)\s+(?:avut\w+|avuth\w+|avtu\w+|kaan\w+|kan\w+|kaab\w+|kab\w+)\b",
         r"(?:ఈ|వచ్చే|నెక్స్ట్)\s*(?:శుక్రవారం|ఫ్రైడే|వారం|వీకెండ్|వీక్)", rf"(?:రేపు|ఎల్లుండి|నిన్న|ఇవాళ|ఇవ్వాళ|ఈ\s*రోజు|ఈరోజు)(?=[^.!?\n]{{0,25}}(?:{SHOW_TE}))",
         r"(?:రిలీజ్|విడుదల)\s*(?:అవుతోం\S*|అవుతుం\S*|అవ్వ\S*|కానుం\S*|కాబోతోం\S*|కాబోతుం\S*|కాబోయే)", r"ఇప్పుడు\s*థియేటర్\S*", r"టికెట్\S*\s*బుక్\s*చేసు\S*", r"త్వరలో\S*"]


def stale(text: str) -> list[str]:
    """Phrases that must go before a re-release, such as "releasing this Friday". The longest one wins when two overlap."""
    spans = sorted({m.span() for p in STALE for m in re.finditer(p, text, re.I)}, key=lambda s: (s[0], -s[1]))
    out, end = [], -1
    for a, b in spans:
        if a >= end:
            out.append(text[a:b].strip())
            end = b
    return out


def words(s: str) -> list[str]:
    """Telugu vowel signs are not letters for \\w, so words are cut at spaces and only their edges are cleaned."""
    s = s.replace("’", "'").replace("‘", "'").casefold()
    return [w for x in re.split(r"[\s,.;:!?।…\"“”()\[\]/|—–-]+", s) if (w := x.strip("'*#"))]


def flat(s: str) -> str:
    return " ".join(words(s))


def has(text: str, part: str) -> bool:
    return bool(flat(part)) and f" {flat(part)} " in f" {flat(text)} "


def copied(text: str, posts: list[str], names: str = "", run: int = 6) -> str:
    """The first run of six words that also stands in a post, or "". A row of names is not copying."""
    known = set(words(names))
    seen = {tuple(p[i:i + run]) for x in posts for p in [words(x)] for i in range(len(p) - run + 1)}
    w = words(text)
    return next((" ".join(k) for i in range(len(w) - run + 1) if (k := tuple(w[i:i + run])) in seen and not set(k) <= known), "")


def _texts(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    return [t for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []) for t in _texts(v)]


def said(script: dict) -> list[tuple[str, dict]]:
    """Everything the viewer hears or reads, with a name for it: lines, hooks and the post text."""
    out = [(f"Line {i}", x) for i, x in enumerate(script.get("lines", []), 1)] + [(f"Hook {i}", x) for i, x in enumerate(script.get("hooks") or [], 1)]
    out = [(n, x) for n, x in out if any(str(x.get(k) or "").strip() for k in ("te", "te_script", "en"))]      # a silent line says nothing
    return out + ([("The post text", {"en": " ".join(_texts(script["post"]))})] if script.get("post") else [])


def levels_in(x: dict) -> set[str]:
    t = " \n ".join(str(x.get(k) or "") for k in ("te", "te_script", "en"))
    return {k for k, (en, te, _) in LEVELS.items() if has(t, en) or has(t, te)}


def problems(script: dict, mode: str, level: str | None = None, posts: list[str] = (), title: str = "", names: str = "") -> list[str]:
    """What code can see is against the owner's rules. mode: public, mine or sunday."""
    bad, lines = [], script.get("lines", [])
    for name, x in said(script):
        t = " \n ".join(str(x.get(k) or "") for k in ("te", "te_script", "en"))
        bad += [f"{name} has {what}. That is never in our reviews." for what, p in FORBIDDEN if re.search(p, t, re.I)]
        if hit := next((h for k in ("te", "te_script", "en") if (h := copied(str(x.get(k) or ""), list(posts), f"{title} {names}"))), ""):
            bad.append(f"{name} copies a post word for word: {hit}.")
        if mode != "sunday":
            if SOMEBODY.search(t) or any(len(words(q)) > 3 and not has(title, q) for q in QUOTE.findall(t)):
                bad.append(f"{name} quotes somebody. An audience quote is never invented.")
            if other := levels_in(x) - {level}:
                bad.append(f"{name} names another Eela Meter level: {', '.join(LEVELS[o][0] for o in sorted(other))}.")
    if mode == "sunday":
        return bad
    en, te = " \n ".join(x.get("en") or "" for x in lines), " \n ".join(x.get("te_script") or "" for x in lines)
    if level and not any(has(x.get("te_script") or "", LEVELS[level][1]) and has(x.get("en") or "", LEVELS[level][0]) for x in lines):
        bad.append(f"No line gives the Eela Meter level {LEVELS[level][0]}, in Telugu {LEVELS[level][1]}.")
    if not has(te, METER):
        bad.append(f"No line says {METER}.")
    if mode == "mine" and not has(en, I_WATCHED):
        bad.append(f'No line says "{I_WATCHED}".')
    if mode == "public":
        if not has(en, "the talk is") or "టాక్" not in te:
            bad.append('No line says "The talk is...", in Telugu with the word టాక్.')
        if re.search(r"\bI(?:'ve| have)? (?:watched|saw|seen)\b", en.replace("’", "'"), re.I):
            bad.append("The presenter says he watched it. This video tells the public talk only.")
    return bad


# -- My Review: every opinion points to his own words ----------------------------------------------------------
TAPS = {"story": "Story", "acting": "Acting", "music": "Music", "visuals": "Visuals", "first_half": "First half", "second_half": "Second half",
        "best_moment": "Best moment", "weak_point": "Weak point", "who": "Who should watch"}
MARKS = {"good": "good", "ok": "okay", "weak": "weak"}
TYPED = ("best_moment", "weak_point", "who")


def sentences(text: str, taps: dict | None = None, more: list[str] = ()) -> list[str]:
    """His review as numbered sentences. Quick taps, his comments and lines he wrote himself are his words too."""
    out = [s.strip() for t in (text, *more) for s in re.split(r"(?<=[.!?।])\s+|\n+", t or "") if words(s)]
    return out + [f"{TAPS[k]}: {MARKS.get(v, v)}" for k, v in (taps or {}).items() if k in TAPS and v]


def untraced(items: list[tuple[str, dict]], trace: list[dict], his: list[str]) -> dict[str, str]:
    """Names of lines that must go, with the reason. An opinion needs a sentence of his review and words that really stand in it."""
    got, out = {t["id"]: t for t in trace}, {}
    for name, _ in items:
        t = got.get(name)
        if not t:
            out[name] = "nobody checked where it comes from"
        elif t["kind"] == "opinion" and not (1 <= t["sentence"] <= len(his) and has(his[t["sentence"] - 1], t["words"])):
            out[name] = "you did not say this in your review"
        elif t["kind"] == "other":
            out[name] = "it adds something that is neither yours nor a basic fact"
    return out
