"""Puts reports of one event together, in Telugu and English, and scores how important it is. Plain code, no AI."""
from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache

import yaml

from luxe.db import DB, event
from news.db import HERE, config, feeds
from news.telugu import sound, stem

TE = re.compile(r"[\u0c00-\u0c7f]")
WORD = re.compile(r"[A-Za-z][A-Za-z.'’]*[A-Za-z]|[A-Za-z]|[\u0c00-\u0c7f\u200c]+|\d[\d,]*(?:\.\d+)?")
STOP = set("""a an the of in on at to for from by with and or is are was were be been has have had will would can could may might as it its this that these those
he she his her they their them who whom which what when where why how not no after before over under into out up down off about against amid during between more most
new news says said say tells told today yesterday day days week month year years first two three one all also only just than then now here there per via vs mr ms mrs dr
sri smt shri live updates update watch video photos read full story check know top big latest breaking exclusive following however while within
మరియు కానీ అని అంటూ అన్న అన్నారు చేసిన చేశారు చేస్తున్న చెప్పారు తెలిపారు ఉంది ఉన్న ఉన్నాయి ఉన్నారు ఈ ఆ ఒక ఇది అది ఏమి ఎలా ఎందుకు ఎప్పుడు ఎక్కడ మీ మా వారి తన వారు ఆయన ఆమె
నేడు రేపు నిన్న ఇక ఇలా అలా కూడా మాత్రమే తర్వాత ముందు వరకు మధ్య గురించి ద్వారా కొత్త పెద్ద భారీ వచ్చే గత మరో మరోసారి ఇదే అదే వీడియో లైవ్ అయితే జరిగిన జరిగింది వల్ల కారణంగా
good bad shocking sensational comments key hits slams గుడ్ న్యూస్ గుడ్‌న్యూస్ గుడ్‌ న్యూస్.. బిగ్ అలర్ట్ షాక్ కీలక సంచలన వ్యాఖ్యలు వ్యాఖ్యలను కామెంట్స్ కౌంటర్ మాస్ ప్రకటన రిలీజ్ విడుదల ఇవే ఇలా ఏకంగా పైగా""".split())
DUTY = {"minister", "chiefminister", "government", "police", "court", "case", "india", "congress", "bjp", "election", "crore", "lakh", "dead", "road",
        "highcourt", "supremecourt", "assembly", "woman", "arrest", "accident", "president", "primeminister", "parliament", "price", "gold", "farmer", "student", "child", "rain", "meeting", "opposition", "return", "approve",
        "company", "investment", "inquiry", "house", "cancel", "delay", "interest", "bank", "water", "job", "holiday", "congress", "america"}


@lru_cache(1)
def _words() -> tuple[dict, list]:
    exact, starts = {}, []
    for k, forms in yaml.safe_load((HERE / "tables" / "words.yaml").read_text()).items():
        exact[str(k)] = str(k)
        for f in map(str, forms):
            if TE.search(f):
                starts.append((f, k))
            else:
                exact[f] = str(k)
    return exact, sorted(starts, key=lambda x: -len(x[0]))


@lru_cache(1)
def places() -> dict[str, dict]:
    out = {}
    for name, (area, lat, lon, te, *more) in yaml.safe_load((HERE / "tables" / "places.yaml").read_text()).items():
        names = [name, te, *more]
        en = [re.escape(n) for n in names if not TE.search(n)]
        tel = [re.escape(n) for n in names if TE.search(n)]
        out[name] = {"area": area, "lat": lat, "lon": lon, "te": te,
                     "re": re.compile(rf"\b(?:{'|'.join(en)})\b" + "|" + rf"(?<![\u0c00-\u0c7f])(?:{'|'.join(tel)})")}
    return out


def places_in(text: str) -> list[str]:
    return [n for n, p in places().items() if p["re"].search(text)]


@lru_cache(50_000)
def key(word: str) -> str | None:
    """One word, in either language, to one key. Known words by meaning, the rest by sound."""
    exact, starts = _words()
    if word[0].isdigit():
        n = word.replace(",", "").rstrip(".")
        return None if len(n) < 2 or re.fullmatch(r"20[12]\d", n) else "#" + n
    w = word.lower().replace("’", "'").removesuffix("'s").replace(".", "")
    if w in STOP or word in STOP:
        return None
    if w in exact:
        return "=" + exact[w]
    if TE.search(word):
        for f, k in starts:
            if word.startswith(f):
                return "=" + k
        word = stem(word.strip("\u200c"))
        if word in STOP:
            return None
    s = sound(word)
    return s if len(s) >= 2 else None


def keys(title: str, summary: str = "") -> dict[str, float]:
    """A headline word counts twice as much as a summary word."""
    out: dict[str, float] = {}
    for text, w in ((title, 1.0), (summary[:260], .5)):
        for m in WORD.finditer(text):
            if k := key(m[0]):
                # a small number (a date, an age, a count) says little about which event it is
                out[k] = max(out.get(k, 0), w * (.45 if k[0] == "#" and float(k[1:]) < 100 else 1))
    return out


class Weights:
    """A word that is in few reports says more than a word that is in many."""

    def __init__(self, bags: list[dict]):
        self.n = max(len(bags) + 1, 300)                      # on the first morning every word looks common
        self.df = Counter(k for b in bags for k in b)

    def __call__(self, k: str) -> float:
        return math.log((self.n + 1) / (self.df.get(k, 0) + 1)) + .2


def alike(a: dict, b: dict, w: Weights) -> tuple[float, int]:
    """(0 to 1, number of shared words that are specific to an event)"""
    both = set(a["keys"]) & set(b["keys"])
    if not both:
        return 0.0, 0
    top = sum(a["keys"][k] * b["keys"][k] * w(k) ** 2 for k in both)
    size = lambda x: math.sqrt(sum((v * w(k)) ** 2 for k, v in x["keys"].items()))
    rare = sum(1 for k in both if k.lstrip("=") not in DUTY and w.df.get(k, 0) <= max(6, w.n * .03))
    s = top / (size(a) * size(b))
    if a["places"] and b["places"] and not set(a["places"]) & set(b["places"]):
        s *= .55                                              # same kind of event in two different towns
    return s, rare


def prepare(x: dict) -> dict:
    text = f"{x['title']} {x['summary']}"
    return {**x, "keys": keys(x["title"], x["summary"]), "places": places_in(text), "te": bool(TE.search(x["title"]))}


def best(item: dict, stories: dict[int, list[dict]], w: Weights, conf: dict) -> int | None:
    """The story this item belongs to, or None. It must be like the closest report and not unlike the others."""
    top, found = 0.0, None
    for sid, members in stories.items():
        scores = []
        for m in members[-12:]:
            if abs(m["at"] - item["at"]) > conf["window_hours"] * 3600:
                continue
            s, rare = alike(item, m, w)
            need = conf["cross_language"] if m["te"] != item["te"] else conf["same_language"]
            scores.append((s / need if rare >= 2 else 0, s / need))
        if not scores:
            continue
        near, mean = max(x[0] for x in scores), sum(x[1] for x in scores) / len(scores)
        if near >= 1 and mean >= .55 and near > top:
            top, found = near, sid
    return found


# -- what a story is ----------------------------------------------------------------------------------------
HARM = "dead|accident|flood|cyclone|fire|blast|murder|attack|earthquake|war".split("|")
PUBLIC = "chiefminister|primeminister|government|election|voter|supremecourt|highcourt|parliament|assembly|farmer|exam|job|tax|power|water|holiday|pension|price|bank|loan|metro|train|irrigation|project".split("|")
SOFT = re.compile(r"(?i)\b(horoscope|movie|film|trailer|teaser|box office|recipe|actor|actress|bigg boss|web series|lottery|quiz|opinion|(?:holl|boll|toll|koll)ywood|singer|songs?|box-office|theatres?|oscar|editorial|astrology|"
                  r"auction result|auction of|t-bills?|treasury bills?|notice of attachment|in the matter of|vastu|skin|weight loss|smartphone|shares? jump|stock)\b|"
                  r"రాశి|రాశిఫలాలు|జ్యోతిష|సినిమా|ట్రైలర్|టీజర్|బాక్సాఫీస్|హీరో|హీరోయిన్|వాస్తు|వంటకం|చిట్కా|బిగ్ బాస్|బిగ్‌బాస్|ఓటీటీ|పాట|సాంగ్|మూవీ|హాలీవుడ్|టాలీవుడ్|బాలీవుడ్|డైరెక్టర్|టికెట్ ధర")
PARTY = re.compile(r"(?i)\b(bjp|congress|tdp|ysrcp|ysrc|brs|jana ?sena|aap|aimim|mim|dmk|tmc|cpi|cpm|cpi\(m\)|nda|opposition|bypoll|by-?election|party|rahul|naidu|revanth|jagan|kcr|ktr|"
                   r"lokesh|pawan kalyan)\b|బీజేపీ|భాజపా|కాంగ్రెస్|టీడీపీ|తెదేపా|వైసీపీ|వైకాపా|బీఆర్ఎస్|జనసేన|ఎంఐఎం|సీపీఐ|సీపీఎం|ప్రతిపక్ష|ఉప ?ఎన్నిక|కేటీఆర్|కేసీఆర్|రేవంత్|జగన్|లోకేశ్|లోకేష్|చంద్రబాబు|పవన్|రాహుల్")
CAREFUL = [
    ("accusation against a person", r"accus|alleg|\bFIR\b|bribe|scam|fraud|cheating|corrupt|\bED\b|\bCBI\b|\bACB\b|arrest|ఆరోప|అవినీతి|లంచ|మోసం|మోసా|మోసగ|మోసపో|కుంభకోణ|నిందిత|అరెస్ట|ఏసీబీ|సీబీఐ|(?<![\u0c00-\u0c7f])ఈడీ"),
    ("religion, caste or communal tension", r"communal|caste|dalit|hindu|muslim|christian|church|mosque|temple|blasphem|convers(?:ion|ions)\b|(?<![\u0c00-\u0c7f])(?:మత|కుల|ఆలయ|మందిర)|దళిత|హిందూ|ముస్లిం|క్రైస్తవ|చర్చి|మసీదు|దేవాలయ"),
    ("sexual crime", r"\brape|sexual|molest|pocso|harass(?:ed|ment) (?:of )?(?:a )?wom|అత్యాచార|లైంగిక|పోక్సో"),
    ("minor", r"\bminor(?:s| girl| boy)?\b|\bchild(?:ren)?\b|\binfant|school ?(?:girl|boy)|\b(?:[1-9]|1[0-7]|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)-year-old|బాలిక|బాలుడు|చిన్నారి|మైనర్|శిశువు|(?<!\d)(?:[1-9]|1[0-7]) ?ఏళ్ల (?:బా|చి|పి|వి)"),
    ("suicide", r"suicide|ends? (?:his|her) life|self-?immolat|ఆత్మహత్య|బలవన్మరణ"),
    ("deaths, must be confirmed", r"\bkill|\bdead\b|\bdies?\b|\bdied\b|\bdeaths?\b|dead body|మృతి|మరణ|చనిపో|దుర్మరణ|మృతదేహ|ప్రాణాలు"),
    ("court matter", r"\bcourt|\bbail\b|\bverdict|\btrial\b|petition|కోర్టు|బెయిల్|పిటిషన్|న్యాయస్థాన"),
    ("election claim", r"opinion poll|exit poll|\brigg(?:ed|ing)|\bbogus vot|vote theft|vote chori|\bevms?\b|\btamper|voters?'? (?:list|roll|name)|electoral roll|vote bank|cash for vote|ఓటర్ల జాబితా|ఓటరు జాబితా|దొంగ ఓట్ల|ఓట్ల చోరీ|రిగ్గింగ్|ఎగ్జిట్ పోల్|ఈవీఎం"),
]
CAREFUL = [(n, re.compile(p, re.I)) for n, p in CAREFUL]


def careful(text: str) -> str:
    """The list that is always marked "read carefully". Wide on purpose: a wrong mark costs a minute, a missed one costs trust."""
    return ", ".join(n for n, p in CAREFUL if p.search(text))


ABROAD = re.compile(r"\b(US|U\.S\.|USA|America|Trump|China|Chinese|Russia|Ukrain\w+|Israel\w*|Iran\w*|Iraq|Gaza|Afghan\w*|Pakistan\w*|Bangladesh|Nepal|Sri Lanka|UK|Britain|France|Germany|"
                    r"Japan|Korea\w*|Sudan|Africa|Saudi|UAE|Sharjah|Dubai|Europe\w*|EU|UN|NATO|Hasina|Syria|Turkey|Canada|Australia|Brazil|Venezuela|Los Angeles)\b|"
                    r"అమెరికా|ట్రంప్|చైనా|రష్యా|ఉక్రెయిన్|ఇజ్రాయెల్|ఇరాన్|ఇరాక్|గాజా|పాకిస్థాన్|పాకిస్తాన్|పాక్|బంగ్లాదేశ్|నేపాల్|శ్రీలంక|ఆఫ్ఘ|అఫ్గా|యూఏఈ")
STATES = re.compile(r"\b(Kerala|Karnataka|Tamil Nadu|Maharashtra|Gujarat|Rajasthan|Punjab|Haryana|Bihar|Bengal|Odisha|Assam|Uttar Pradesh|Madhya Pradesh|Chhattisgarh|Jharkhand|"
                    r"Kashmir|Himachal|Uttarakhand|Goa|Ladakh|Manipur|Lakshadweep|Rajya Sabha|Lok Sabha|Parliament|Rahul)\b|కేరళ|కర్ణాటక|తమిళనాడు|మహారాష్ట్ర|గుజరాత్|బెంగాల్|ఒడిశా|బిహార్|శబరిమల|పార్లమెంట్|రాహుల్")


def area_of(items: list[dict], by_id: dict[str, dict]) -> str:
    """andhra, telangana, central, india or world. The place in the text counts more than the paper's own section."""
    votes: Counter = Counter()
    for x in items:
        text = f"{x['title']} {x['summary']}"
        for p in places_in(x["title"]):
            votes[places()[p]["area"]] += 3
        votes["world"] += 2 * len(set(ABROAD.findall(x["title"]))) + bool(ABROAD.search(text))
        votes["india"] += 3 * bool(STATES.search(text))
        if re.search(r"Andhra|\bAP\b|ఆంధ్ర|ఏపీ", text):
            votes["andhra"] += 3
        if re.search(r"Telangana|తెలంగాణ", text):
            votes["telangana"] += 3
        f = by_id.get(x["feed"], {})
        if f.get("area"):
            votes[f["area"]] += 4 if f["area"] == "central" else 1
        if re.search(r"\bUnion (?:Minister|Cabinet|Government|Home)|\bCentre\b|కేంద్ర", text):
            votes["central"] += 2
    return votes.most_common(1)[0][0] if votes else "india"


def importance(items: list[dict], by_id: dict[str, dict], area: str) -> int:
    text = " ".join(f"{x['title']} {x['summary']}" for x in items)
    bag = {k.lstrip("=") for x in items for k in keys(x["title"], x["summary"])}
    outlets = {by_id.get(x["feed"], {}).get("group", x["feed"]) for x in items}
    s = 10 + 16 * min(len(outlets), 5)
    s += 12 * any(by_id.get(x["feed"], {}).get("official") for x in items)
    s += 14 * bool(bag & set(HARM)) + min(18, 6 * len(bag & set(PUBLIC)))
    s += 6 * (area in ("andhra", "telangana"))
    dead = [int(n) for n in re.findall(r"\b(\d{1,4}) (?:\w+ ){0,3}(?:killed|dead|die|deaths)", text) if int(n) < 5000]
    s += 12 * bool(dead and max(dead) >= 5)
    from news.safe import SAFE, USEFUL
    title = " ".join(x["title"] for x in items)
    s += 10 * any(p.search(title) for n, p in SAFE if n in USEFUL) + 6 * any(p.search(title) for n, p in SAFE if n not in USEFUL)
    s -= 14 * (area not in ("andhra", "telangana") and all(by_id.get(x["feed"], {}).get("outlet", "").startswith("NDMA") for x in items))
    s -= 45 * bool(SOFT.search(" ".join(x["title"] for x in items)))
    return max(0, min(100, s))


def near_copy(a: str, b: str) -> bool:
    """Two reports with nearly the same words come from one pen, usually an agency."""
    grams = lambda t: {tuple(x[i:i + 3]) for x in [re.findall(r"\w+", t.lower())] for i in range(len(x) - 2)}
    ga, gb = grams(a), grams(b)
    return len(ga) >= 8 and len(gb) >= 8 and len(ga & gb) / min(len(ga), len(gb)) > .5


def sources(items: list[dict], by_id: dict[str, dict]) -> dict:
    """Counts pens, not papers: one owner is one source, one agency report is one source, two near copies are one source."""
    boxes: list[dict] = []
    for x in items:
        f = by_id.get(x["feed"], {})
        ids = {"group:" + f.get("group", x["feed"])}
        if x["agency"]:
            ids.add("wire:" + x["agency"])
        if f.get("outlet") == "UNI":
            ids.add("wire:UNI")
        text = f"{x['title']} {x['summary']}"
        hit = [b for b in boxes if b["ids"] & ids or any(near_copy(text, t) for t in b["texts"])]
        new = {"ids": set(ids), "texts": [text], "official": bool(f.get("official"))}
        for b in hit:
            new = {"ids": new["ids"] | b["ids"], "texts": new["texts"] + b["texts"], "official": new["official"] or b["official"]}
            boxes.remove(b)
        boxes.append(new)
    media = [b for b in boxes if not b["official"]]
    return {"independent": len(boxes), "official": any(b["official"] for b in boxes), "media_groups": len(media)}


def allowed(items: list[dict], political: bool, by_id: dict[str, dict] | None = None) -> tuple[bool, str]:
    """The desk's first rule. No agent can overrule it."""
    s = sources(items, by_id or {f["id"]: f for f in feeds()})
    if political and s["media_groups"] < 2:
        return False, "A political story needs reports from two different media groups"
    if s["official"] or s["independent"] >= 2:
        return True, ""
    return False, "Only one independent source so far"


def safe_subject(items: list[dict], by_id: dict[str, dict]) -> tuple[str, str]:
    from news import safe
    return safe.subject([x["title"] for x in items], [x["summary"] for x in items], sources(items, by_id)["official"])


def describe(db_c, sid: int, by_id: dict[str, dict], now: float) -> None:
    items = [dict(r) for r in db_c.execute("SELECT * FROM news_items WHERE story_id=? ORDER BY at", (sid,))]
    if not items:
        return
    text = " ".join(f"{x['title']} {x['summary']}" for x in items)
    area = area_of(items, by_id)
    political = bool(PARTY.search(text))
    ok, why = allowed(items, political, by_id)
    # the title shown on the desk: the newest Telugu one, else the newest
    title = next((x["title"] for x in reversed(items) if TE.search(x["title"])), items[-1]["title"])
    old = db_c.execute("SELECT * FROM news_stories WHERE id=?", (sid,)).fetchone()
    if old["title"] and old["title"] != title:
        db_c.execute("INSERT INTO news_story_log(story_id,at,title,what) VALUES(?,?,?,?)", (sid, now, old["title"], "New report added: " + items[-1]["title"]))
    # a story the Verifier held is looked at again only when a new independent source arrives
    held = old["status"] == "blocked" and len({x["feed"] for x in items}) <= old["held_with"]
    if old["held_with"] and old["status"] == "blocked" and not held:
        db_c.execute("UPDATE news_stories SET film_id=NULL WHERE id=?", (sid,))
    elif old["film_id"] and items[-1]["got"] >= now:
        event(db_c, old["film_id"], f"A new report arrived for this story: {items[-1]['title'][:120]}")
    subject, unsafe = safe_subject(items, by_id)
    status = "blocked" if held or not subject else "verified" if ok else "watching"
    why = old["why"] if held else unsafe or why
    db_c.execute("UPDATE news_stories SET title=?, area=?, score=?, political=?, careful=?, status=?, why=?, updated=? WHERE id=?",
                 (title, area, importance(items, by_id, area), int(political), careful(text), status, why, max(x["at"] for x in items), sid))


def cluster(new: list[dict], stories: dict[int, list[dict]], conf: dict, make) -> dict[int, int]:
    """Gives every new item a story. make() returns the number of a fresh story. Returns {item id: story id}."""
    w = Weights([x["keys"] for m in stories.values() for x in m] + [x["keys"] for x in new])
    out = {}
    for x in sorted(new, key=lambda x: x["at"]):
        sid = best(x, stories, w, conf) if x["keys"] else None
        if sid is None:
            sid = make(x)
        stories.setdefault(sid, []).append(x)
        out[x["id"]] = sid
    return out


def group(db: DB, now: float) -> int:
    conf, by_id = config(), {f["id"]: f for f in feeds()}
    with db.tx() as c:
        new = [prepare(dict(r)) for r in c.execute("SELECT * FROM news_items WHERE story_id IS NULL")]
        stories: dict[int, list[dict]] = {}
        for r in c.execute("SELECT * FROM news_items WHERE story_id IS NOT NULL AND at>? ORDER BY at", (now - conf["window_hours"] * 3600,)):
            stories.setdefault(r["story_id"], []).append(prepare(dict(r)))
        make = lambda x: c.execute("INSERT INTO news_stories(title,first_at,updated) VALUES(?,?,?)", (x["title"], x["at"], x["at"])).lastrowid
        found = cluster(new, stories, conf, make)
        for i, sid in found.items():
            c.execute("UPDATE news_items SET story_id=? WHERE id=?", (sid, i))
        for sid in set(found.values()):
            describe(c, sid, by_id, now)
    return len(found)
