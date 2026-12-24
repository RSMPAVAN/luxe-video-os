"""From an approved script to a finished film, for every story show. What differs between shows is in packs/<format>/look.yaml.

plan (agent) -> voice -> looks -> pictures -> motion -> edit -> checks. Every piece is named by what is in it, so a film that was
stopped continues, and after the owner's comments only the changed shots are made again."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import yaml

from luxe import checks, claude, core, ff
from luxe.config import DATA, LIMITS, ROOT
from luxe.greybox import comments, prev, script_of

STEPS = [["plan", "agent", "Animation Director"], ["voice", "work", "Dubbing Artist"], ["looks", "work", "Production Designer"],
         ["pictures", "work", "Animation Director"], ["motion", "work", "Animation Director"], ["edit", "work", "Editor"], ["checks", "work", "Script Supervisor"]]
FPS, LEAD, GAP, TAIL, FASTEST = 30, .35, .22, .7, 1.15
SHARP = 4                                                     # the camera works on a picture this many times larger, so it does not shake
CAMERA = ["push_in", "pull_back", "left", "right", "up", "down"]
SOUNDS = ["bark_dog", "meow_cat", "moo_cow", "moo_buffalo", "grunt_buffalo", "bell_cow", "chewing", "rain", "wind"]
PERSON = {"legs": 2, "hands": 2, "ears": 2, "eyes": 2}
X264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(FPS)]


class Limited(Exception):
    """Claude's limit was reached inside a work step."""
    def __init__(self, reply: claude.Reply):
        super().__init__("Claude limit reached")
        self.reply = reply


class Later(Exception):
    """Not possible now, and nobody's fault. The step waits and does not lose a try."""
    def __init__(self, seconds: float, why: str):
        super().__init__(why)
        self.seconds = seconds


def _tools():
    """The engines are plain scripts, not a package."""
    for d in ("engines/voice", "engines/music", "engines/story3d", "engines/motion"):
        if str(ROOT / d) not in sys.path:
            sys.path.append(str(ROOT / d))


def look(f: dict) -> dict:
    return yaml.safe_load((ROOT / "packs" / f["format"] / "look.yaml").read_text())


def _key(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]


def _made(kind: str, name: str) -> Path:
    p = DATA / "cache" / "story" / kind
    p.mkdir(parents=True, exist_ok=True)
    return p / name


def _rel(p) -> str:
    p = Path(p)
    return str(p.relative_to(DATA) if p.is_relative_to(DATA) else p.resolve().relative_to(DATA.resolve()))


def _album(f: dict) -> Path:
    """People and places of a series. They look and sound the same in every episode."""
    p = DATA / "characters" / "series" / f["show"]
    p.mkdir(parents=True, exist_ok=True)
    return p / "album.json"


def _close(seen: list[dict], who: list[str]) -> dict | None:
    """Two or three characters in one wide shot are small on the screen. There the closest picture will do when bodies, number and style are
    right and at most two small marks of each are off. The owner is told. One character alone is never let through like this."""
    ok = [v for v in seen if len(who) > 1 and v["score"] >= 5 and all(sum(q["result"] == "no" for q in c["checks"]) <= 2 for c in v["characters"])
          and _right({**v, "characters": [{**c, "checks": [{**q, "result": "yes"} for q in c["checks"]]} for c in v["characters"]]}, who)]
    return {**max(ok, key=lambda v: v["score"]), "passed": False} if ok else None


def album(f: dict) -> dict:
    p = _album(f)
    return json.loads(p.read_text()) if p.exists() else {"people": {}, "places": {}}


# ---------------------------------------------------------------------------------------------- the plan
def _shape(k: dict, lines: int) -> dict:
    S, I, N = {"type": "string"}, {"type": "integer"}, {"type": "number"}
    o = lambda **p: {"type": "object", "additionalProperties": False, "required": list(p), "properties": p}
    a = lambda x, lo=0, hi=30: {"type": "array", "items": x, "minItems": lo, "maxItems": hi}
    return o(people=a(o(id=S, label=S, look=S, must=a(S, 2, 5), real_name=S)), voices=a(o(speaker=S, voice={"type": "string", "enum": k["voices"]}, size=N), 1),
             places=a(o(id=S, look=S), 0, 6), energy=a(N, lines, lines),
             shots=a(o(line=I, share=N, who=a(S, 0, 3), poses=a(o(who=S, pose=S, face=S)), place=S, picture=S, movement=S, camera={"type": "string", "enum": CAMERA},
                       sounds=a(o(name={"type": "string", "enum": SOUNDS}, at=N), 0, 2), take=I), lines, 28), changed=S)


def problems(plan: dict, script: dict, k: dict, known: dict, old: dict) -> list[str]:
    """What code can see is wrong in a plan. An empty list means it can be made."""
    ids = [x["id"] for x in script["lines"]]
    people, places = {*known["characters"], *old["people"], *(p["id"] for p in plan["people"])}, {*known["places"], *old["places"], *(p["id"] for p in plan["places"])}
    speakers, cast = {x["speaker"] for x in script["lines"]}, {v["speaker"]: v for v in plan["voices"]}
    bad = [f"Speaker {s} has no voice." for s in speakers - set(cast)]
    order = [s["line"] for s in plan["shots"]]
    if order != sorted(order, key=ids.index if set(order) <= set(ids) else str) or set(order) != set(ids):
        bad.append("Every script line needs its shots, in the order of the script.")
    for i in ids:
        t = sum(s["share"] for s in plan["shots"] if s["line"] == i)
        if abs(t - 1) > .02:
            bad.append(f"The shares of line {i} add up to {t:g}, not 1.")
    for n, s in enumerate(plan["shots"], 1):
        bad += [f"Shot {n}: nobody is called {w}." for w in s["who"] if w not in people]
        if s["place"] not in places:
            bad.append(f"Shot {n}: there is no place called {s['place']}.")
        for p in s["poses"]:
            c = known["characters"].get(p["who"])
            if c and (p["pose"] not in c.get("body", {}) or p["pose"] in k.get("no_poses", []) or p["face"] not in c.get("face", {})) and "sheet" in c:
                bad.append(f"Shot {n}: {p['who']} has no pose {p['pose']} or face {p['face']}.")
    same = {}
    for s, v in cast.items():
        if s in speakers and same.setdefault((v["voice"], round(v["size"], 2)), s) != s:
            bad.append(f"{s} and {same[(v['voice'], round(v['size'], 2))]} have the same voice.")
        if not .85 <= v["size"] <= 1.15:
            bad.append(f"The size of {s}'s voice must be between 0.85 and 1.15.")
    return bad


def _known(k: dict) -> dict:
    _tools()
    import pictures
    pictures.CAST["characters"].update(k.get("people") or {})
    return {"characters": {n: pictures.CAST["characters"][n] for n in [*k.get("characters", []), *(k.get("people") or {})]},
            "places": {n: pictures.CAST["places"][n] for n in k.get("places", [])}}


def plan(db, f: dict, s: dict) -> claude.Reply:
    from luxe.runner import output
    if f["parent_id"]:                                        # the English version shows the same pictures
        return claude.Reply(ok=True, data=output(db, f["parent_id"], "plan"))
    k, script, al = look(f), script_of(db, f), album(f)
    known, last, final = _known(k), output(db, f["id"], "plan"), prev(db, f, "final")
    j = lambda x: json.dumps(x, ensure_ascii=False)
    line = lambda n, c: f"- {n}: {c['look']}" + (f" | poses: {', '.join(b for b in c['body'] if b not in k.get('no_poses', []))} | faces: {', '.join(c['face'])}" if "sheet" in c else "")
    timeline = json.loads(final["meta"]).get("timeline", []) if final else []
    notes = []
    for c in comments(db, f):
        shot = next((t["shot"] for t in timeline if c["t"] is not None and t["t0"] <= c["t"] < t["t1"]), None)
        notes.append({"comment": c["text"], **({"shot": shot} if shot else {})})
    text = f"""You are the Animation Director of LUXE STUDIOS. Turn this approved script into shots for a vertical film that feels like a small feature film: faces that feel something, bodies that do something, a camera with a reason.
The script is approved. Never change its words.

Script: {j([{x: l[x] for x in ('id', 'speaker', 'te', 'en', 'picture', 'feeling')} for l in script['lines']])}

The look: {k['style']}
{k.get('rules', '')}
People and animals that already exist, use their ids:
{chr(10).join([line(n, c) for n, c in known['characters'].items()] + [f"- {n}: {c['look']}" for n, c in al['people'].items()]) or '- none yet'}
Places that already exist, use their ids:
{chr(10).join(f"- {n}: {c['look']}" for n, c in {**known['places'], **al['places']}.items()) or '- none yet'}
Voices: {j(k['voices'])}. Fixed: {j({**k.get('cast', {}), **{c['speaker']: c['voice'] for c in al['people'].values() if c.get('voice')}})}

How the pictures are made: a picture model gets the character sheet, the place and your words, and makes one still. A video model then moves it for up to 5 seconds. So:
- people: only new ones who are seen. id: small letters and _. look: age, build, face, hair, every piece of clothing with its colour, the same words that would fit every shot. must: what has to be right each time. real_name: the name of a real historical person who died more than 100 years ago, otherwise an empty string. Never show God, a prophet or a living person.
- places: only new ones, at most 3. look: what is there, colours, light, time of day. No people in it.
- voices: one for every speaker. size: 1 is the voice as it is, below 1 is deeper. Two speakers never share both voice and size.
- shots: one or two for each line, in order, 14 to 22 in all. A line of more than 9 words needs two. share: the part of the line's time, the shares of one line add up to 1. At most two characters in a shot if the story allows it, three at the very most, and nobody who is not in `who`: no crowds, no hands of others.
- picture: in English, one single moment, frozen: shot size, angle, who is where, what the hands or paws do, the face, the light. It must be possible to draw. Never write text in the picture. Say what is there, not what is not there.
- What the picture model cannot do, so never ask for it: a character from behind or half hidden, a shadow, reflection or mirror that shows a shape, a view through something, an exact gesture of single fingers, more than one action at once, a face that shows two feelings. Show faces from the front, three-quarter or side. If the story needs a shadow or something hidden, show the face of the one who sees it.
- movement: what moves in the next seconds: the body, the eyes, hair, cloth, rain, dust. One action. If the character speaks in this shot, write that the mouth moves as it talks.
- poses: for characters with a sheet the nearest pose and face from their lists, otherwise leave them out.
- Never two shots after each other with the same size and angle. The first shot stops a thumb. The last one stays with a feeling.
- sounds: only when we see their cause. at: 0 to 1 inside the shot. energy: for each line the strength of the music, 0 to 1.
- take: 1. changed: an empty string."""
    if last and notes:
        text += (f"\n\nThis film exists already. Its plan: {j(last)}\nThe owner watched it and says: {j(notes)}\nChange only what they ask for and copy every other shot letter for letter. "
                 "If a shot only came out badly, keep its words or make them simpler and raise its take by 1. changed: in simple words, which shots you make again and why.")
    r = None
    for _ in range(2):                                        # code reads the plan, and the planner gets one chance to repair it
        r = claude.run(text, schema=_shape(k, len(script["lines"])), model="opus")
        if not r.ok:
            return r
        fixed = {**k.get("cast", {}), **{c["speaker"]: c["voice"] for c in al["people"].values() if c.get("voice")}}
        for v in r.data["voices"]:
            if v["speaker"] in fixed:
                c = fixed[v["speaker"]]
                v.update({"voice": c, "size": 1.0} if isinstance(c, str) else c)
        r.data["people"] = [p for p in r.data["people"] if p["id"] not in known["characters"] and p["id"] not in al["people"]]
        r.data["places"] = [p for p in r.data["places"] if p["id"] not in known["places"] and p["id"] not in al["places"]]
        if not (bad := problems(r.data, script, k, known, al)):
            return r
        text += f"\n\nYour last plan: {j(r.data)}\nIt cannot be made: {' '.join(bad)} Return the whole plan, repaired."
    return claude.Reply(error="The plan cannot be made: " + " ".join(bad), usd=r.usd, tokens=r.tokens, windows=r.windows)


# ---------------------------------------------------------------------------------------------- voices and times
def deliver(feeling: str) -> str:
    """The free voices know a few ways to speak. The first word of the script's feeling that fits decides."""
    ways = {"urgent": "sharp urgent tense dread screaming desperate breathless panic fear scared", "angry": "angry scolding loud furious greedy shouting annoyed",
            "sad": "sad hurt wounded tired helpless lonely ashamed", "secret": "hushed whisper whispered secret mystery ominous quiet soft", "proud": "proud brave royal triumphant",
            "excited": "excited happy joy wonder thrilled", "funny": "funny mocking playful silly cheeky", "calm": "calm gentle warm tender relaxed lazy simple"}
    for w in re.findall(r"[a-z]+", feeling.lower()):
        for way, words in ways.items():
            if w in words.split():
                return way
    return "normal"


def times(spoken: list[dict], shots: list[dict]) -> tuple[list[dict], list[dict], float]:
    """When each line starts, and when each shot starts and ends."""
    t, starts = LEAD, []
    for x in spoken:
        starts.append(t)
        t += x["seconds"] + GAP
    end = t - GAP + TAIL
    edges = {x["id"]: (0 if i == 0 else starts[i], starts[i + 1] if i + 1 < len(spoken) else end) for i, x in enumerate(spoken)}
    line, done = [{**x, "start": s} for x, s in zip(spoken, starts)], {}
    out = []
    for n, s in enumerate(shots, 1):
        a, b = edges[s["line"]]
        p = done.get(s["line"], 0)
        done[s["line"]] = p + s["share"]
        t0, t1 = a + (b - a) * p, a + (b - a) * min(1, p + s["share"])
        out.append({"shot": n, "t0": round(t0 * FPS) / FPS, "t1": round(t1 * FPS) / FPS})
    out[-1]["t1"] = round(end * FPS) / FPS
    return line, out, out[-1]["t1"]


def voice(db, f: dict, s: dict) -> dict:
    from luxe.runner import output
    _tools()
    import speak
    from spelling import roman
    p, script, te = output(db, f["id"], "plan", s["round"]), script_of(db, f), f["language"] == "te"
    k = look(f)
    cast = {v["speaker"]: {"voice": v["voice"], "size": v["size"]} for v in p["voices"]}
    if not te:
        cast = {w: k["english"].get(w) or k["english"]["others"] for w in cast}
    lines = [{"id": x["id"], "who": x["speaker"], "text": x["te_script"] if te else x["en"], "delivery": deliver(x["feeling"])} for x in script["lines"]]
    spoken = speak.speak(lines, cast, core.folder(f["id"]) / f"voice_{_key(cast)}")
    most = LIMITS["film_seconds"][1] - ff.info(checks.OUTRO)["seconds"] - .2
    rest = LEAD + GAP * (len(spoken) - 1) + TAIL
    fast = max(1.0, sum(x["seconds"] for x in spoken) / (most - rest))
    if fast > FASTEST:
        raise RuntimeError(f"The script is too long. Spoken, it takes {sum(x['seconds'] for x in spoken) + rest:.0f} seconds")
    out = []
    for x, l in zip(spoken, script["lines"]):
        w = Path(x["file"])
        if fast > 1.001:
            w = _made("voice", f"{_key(core.sha(Path(x['file'])), round(fast, 3))}.wav")
            if not w.exists():
                t = w.with_suffix(f".{os.getpid()}.wav")
                ff.run("-i", x["file"], "-af", f"atempo={fast:.4f}", "-c:a", "pcm_s16le", t)
                t.replace(w)
        shown = l["te"].split() if te else []
        words = [{"text": a["text"], "start": a["start"] / fast, "end": a["end"] / fast,
                  "show": shown[i] if len(shown) == len(x["words"]) else roman(a["text"]) if te else a["text"]} for i, a in enumerate(x["words"])]
        out.append({"id": x["id"], "file": _rel(w), "seconds": x["seconds"] / fast, "words": words, "match": x["match"]})
    return {"lines": out, "faster": round(fast, 3), "listen": [x["id"] for x in out if x["match"] < .6]}


# ---------------------------------------------------------------------------------------------- pictures
def _ask(n: int, who: list[str]):
    import pictures

    def ask(prompt: str) -> dict:
        r = claude.run(prompt, schema=pictures._verdict_shape(n, who), tools="Read", cwd=str(ROOT), timeout=900)
        if r.limited:
            raise Limited(r)
        if not r.ok:
            raise RuntimeError(f"The pictures could not be checked: {r.error[:200]}")
        return r.data
    return ask


def _try(shot: dict, made: dict, seeds: range) -> tuple[dict | None, list[dict]]:
    """One picture after the other, until one is right. The second one with the right characters is enough: a smile that is
    a little too big is no reason to paint all night. A wrong body, a wrong face or a stranger never gets through."""
    import pictures
    seen = []
    for n in seeds:
        words, refs = pictures.compose(shot, made)
        p = pictures.picture(words, refs, n, shot["size"])
        if not shot["who"]:
            return {"file": str(p), "score": 10, "faults": "none"}, []
        v = pictures.judge([p], shot, _ask(1, shot["who"]))[0]
        seen.append(v)
        if v["passed"]:
            return v, seen
        if len(ok := [x for x in seen if _right(x, shot["who"])]) == 2:
            break
    ok = [x for x in seen if _right(x, shot["who"])]
    return (max(ok, key=lambda x: x["score"]) if ok else None), seen


def _repair(shot: dict, seen: list[dict], first: int) -> tuple[dict | None, list[dict]]:
    """Nearly right is worth one correction: the best picture is painted over with its fault named."""
    import pictures
    near = max(seen, key=lambda v: v["score"])
    if near["score"] < 5 or not near.get("fix"):
        return None, []
    refs, words, more = [near["file"]], [], []
    for n in shot["who"]:
        refs += pictures.sheet_refs(n, shot)[-1:]
        words.append(f"Image {len(refs)} shows the right design of the {pictures.CAST['characters'][n]['label']}: {pictures.look(n, shot)}.")
    text = (f"Correct image 1. {near['fix'].strip().rstrip('.')}. Everything else in image 1 stays exactly the same: same place, same pose, same light, same camera. " + " ".join(words))
    for seed in (first, first + 1):
        v = pictures.judge([pictures.picture(text, refs, seed, shot["size"])], shot, _ask(1, shot["who"]))[0]
        more.append(v)
        if _right(v, shot["who"]):
            return v, more
    return None, more


def _right(v: dict, who: list[str]) -> bool:
    """The right characters with the right bodies in the right style. Only the acting or the framing differs a little."""
    import pictures
    return v["score"] >= 5 and pictures.passed({**v, "shows_the_shot": True, "score": 10}, who)


def _cast(f: dict, p: dict) -> dict:
    """Tells the picture engine about this film's people and places. Gives the pictures of the places."""
    import pictures
    al, made = album(f), {}
    pictures.CAST["characters"].update(look(f).get("people") or {})
    for n, c in al["people"].items():
        pictures.CAST["characters"][n] = {"label": c["label"], "look": c["look"], "must": c["must"], "counts": PERSON, "refs": [str(DATA / c["file"])] if c.get("file") else []}
    for n, c in al["places"].items():
        made[n] = DATA / c["file"]
    return made


def looks(db, f: dict, s: dict) -> dict:
    """A picture of every new person and place, before any shot. It goes into the album of the show."""
    from luxe.runner import output
    _tools()
    import pictures
    p, k, new = output(db, f["id"], "plan", s["round"]), look(f), []
    voices = {v["speaker"].lower(): v for v in p["voices"]}
    for x in p["people"]:
        al = album(f)
        if x["id"] in al["people"]:
            continue
        refs = []
        if x["real_name"]:
            from engines.reference import portraits
            d = DATA / "reference" / re.sub(r"[^a-z0-9]+", "_", x["real_name"].lower()).strip("_")
            if not (d / "references.json").exists():
                portraits.collect(x["real_name"], d)          # refuses anyone who died less than 100 years ago
            refs = [str(q) for q in sorted(d.glob("0*.jpg"))[:2]]
        pictures.CAST["characters"][x["id"]] = {"label": x["label"], "look": x["look"], "must": x["must"], "counts": PERSON, "refs": []}
        like = "The face, beard and dress follow the old portraits in the reference images, but as a 3D film character, not a painting. " if refs else ""
        shot = {"who": [x["id"]], "size": (576, 1024), "style": k["style"], "refs": refs,
                "text": f"Full body, standing, from the front, whole body in the picture with space around it, relaxed arms, plain light grey studio background, soft even light. {like}{x['label']}: {x['look']}."}
        good, seen = _try(shot, {}, range(1, 6))
        if not good:
            raise RuntimeError(f"No good picture of {x['label']}: {seen[-1]['faults']}")
        to = _album(f).parent / f"{x['id']}.png"
        to.write_bytes(Path(good["file"]).read_bytes())
        v = next((v for w, v in voices.items() if w in (x["id"].replace("_", " "), x["label"].lower())), None)
        al["people"][x["id"]] = {**x, "file": _rel(to), **({"speaker": v["speaker"], "voice": {"voice": v["voice"], "size": v["size"]}} if v else {})}
        _album(f).write_text(json.dumps(al, ensure_ascii=False, indent=1))
        new.append(x["label"])
    for x in p["places"]:
        al = album(f)
        if x["id"] in al["places"]:
            continue
        q = pictures.picture(f"Wide view of an empty place, nobody there. {x['look']}. {k['style']}", (), 1, (576, 1024))
        to = _album(f).parent / f"place_{x['id']}.png"
        to.write_bytes(Path(q).read_bytes())
        al["places"][x["id"]] = {**x, "file": _rel(to)}
        _album(f).write_text(json.dumps(al, ensure_ascii=False, indent=1))
        new.append(x["id"])
    return {"new": new, "people": [x["file"] for x in album(f)["people"].values()]}


def stills(db, f: dict, s: dict) -> dict:
    from luxe.runner import output
    _tools()
    p, k = output(db, f["id"], "plan", s["round"]), look(f)
    made, out, note = _cast(f, p), [], core.folder(f["id"]) / "simpler.json"
    simpler = json.loads(note.read_text()) if note.exists() else {}
    for n, x in enumerate(p["shots"], 1):
        base = {"who": x["who"], "place": x["place"], "size": (576, 1024), "style": k["style"], "cast": {q["who"]: {"pose": q["pose"], "face": q["face"]} for q in x["poses"]}}
        first = 1 + 100 * (x["take"] - 1)
        good, seen = _try({**base, "text": x["picture"]}, made, range(first, first + 3))
        if not good:
            good, more = _repair({**base, "text": x["picture"]}, seen, first)
            seen += more
            good = good or _close(seen, x["who"])
        if not good:                                          # the words ask for too much: say it more simply, once
            key = _key(x["picture"], first)
            if key not in simpler:
                r = claude.run(f"A picture model failed three times on this shot of an animated film. Write it again in simpler words: same moment, same feeling, same characters ({', '.join(x['who'])}), "
                               f"easier pose and angle, fewer things, faces seen from the front or in three-quarter view turned to the right side of the picture. English, at most 45 words.\nShot: {x['picture']}\nWhat went wrong: {[v['faults'] for v in seen]}",
                               schema={"type": "object", "required": ["picture"], "properties": {"picture": {"type": "string"}}}, model="sonnet")
                if r.limited:
                    raise Limited(r)
                if not r.ok:
                    raise RuntimeError(r.error)
                simpler[key] = r.data["picture"]
                note.write_text(json.dumps(simpler, ensure_ascii=False))
            again = first + 10 * max(0, (s.get("tries") or 1) - 1)          # a second try of this step paints new pictures
            safe = {w: {**q, "pose": "quarter"} for w, q in base["cast"].items()}
            good, more = _try({**base, "text": simpler[key], "cast": safe}, made, range(again, again + 3))
            seen += more
            good = good or _close(more, x["who"])
        if not good:
            raise RuntimeError(f"Shot {n} has no usable picture: {seen[-1]['faults']}")
        weak = "" if good.get("passed", True) else good["faults"]     # a small fault is told to the owner
        out.append({"shot": n, "file": _rel(good["file"]), "score": good["score"], "weak": weak, "tries": len(seen)})
    return {"shots": out}


# ---------------------------------------------------------------------------------------------- movement
def camera(still: Path, seconds: float, move: str, to: Path) -> None:
    """A slow, smooth camera over a still. Worked on at four times the size, so it does not shake."""
    n = max(2, round(seconds * FPS))
    e = f"(0.5-0.5*cos(PI*on/{n - 1}))"
    z = {"push_in": f"1.02+0.10*{e}", "pull_back": f"1.12-0.10*{e}"}.get(move, "1.10")
    x = {"left": f"(iw-iw/zoom)*(1-{e})", "right": f"(iw-iw/zoom)*{e}"}.get(move, "(iw-iw/zoom)/2")
    y = {"up": f"(ih-ih/zoom)*(1-{e})", "down": f"(ih-ih/zoom)*{e}"}.get(move, "(ih-ih/zoom)*0.45")
    t = to.with_suffix(f".{os.getpid()}.mp4")
    ff.run("-i", still, "-vf", f"scale={1080 * SHARP}:{1920 * SHARP}:force_original_aspect_ratio=increase:flags=lanczos,crop={1080 * SHARP}:{1920 * SHARP},zoompan=z='{z}':x='{x}':y='{y}':d={n}:s=1080x1920:fps={FPS},setsar=1",
           "-frames:v", n, "-an", *X264, t)
    t.replace(to)


def fit(clip: Path, seconds: float, to: Path) -> None:
    """A clip from the video model, 16 pictures a second and small, becomes 1080x1920 at 30 with exactly the length of the shot."""
    n, have = round(seconds * FPS), ff.info(clip)["seconds"]
    slow = max(1.0, seconds / max(.1, have - .1))
    t = to.with_suffix(f".{os.getpid()}.mp4")
    ff.run("-i", clip, "-vf", f"setpts={slow:.4f}*PTS,minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:vsbmc=1:scd=none,scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
           f"crop=1080:1920,unsharp=5:5:0.4,tpad=stop_mode=clone:stop_duration=1,setsar=1", "-frames:v", n, "-an", *X264, t)
    t.replace(to)


def motion(db, f: dict, s: dict) -> dict:
    from luxe.runner import output
    _tools()
    p, k = output(db, f["id"], "plan", s["round"]), look(f)
    pics = output(db, f["id"], "pictures", s["round"])["shots"]
    _, tl, _ = times(output(db, f["id"], "voice", s["round"])["lines"], p["shots"])
    jobs, still_only = [], []
    for x, q, t in zip(p["shots"], pics, tl):
        sec = t["t1"] - t["t0"]
        frames = min(81, max(33, 4 * round((sec + .15) * 16 / 4) + 1))
        jobs.append({"id": _key(core.sha(DATA / q["file"]), x["movement"], frames, x["take"], k["style"]), "still": DATA / q["file"], "seconds": sec, "camera": x["camera"],
                     "prompt": f"{x['movement']} Smooth, natural, lifelike movement. The character keeps exactly the same face, body and clothes. 3D animated film.", "frames": frames, "seed": x["take"]})
    clips = _made("clips", "x").parent
    if LIMITS.get("motion") == "colab":
        todo = {j["id"]: j for j in jobs if not (clips / f"{j['id']}.mp4").exists()}
        if todo:
            import colab
            d = DATA / "motion" / f"film{f['id']}"
            (d / "in").mkdir(parents=True, exist_ok=True)
            for j in todo.values():
                (d / "in" / f"{j['id']}.png").write_bytes(j["still"].read_bytes())
            w, h = LIMITS["motion_size"]
            (d / "job.json").write_text(json.dumps({"items": [{"id": j["id"], "prompt": j["prompt"], "w": w, "h": h, "frames": j["frames"], "seed": j["seed"]} for j in todo.values()]}))
            used = sum(json.loads(r)["units_at_most"] for r in (d.parent / "units.jsonl").read_text().splitlines() if json.loads(r)["job"] == d.name) if (d.parent / "units.jsonl").exists() else 0
            left = LIMITS["motion_units_per_film"] - used
            r = colab.run(d, left) if left >= 4 else {"left": list(todo), "ended": "the units for this film are used"}
            for i in todo:
                if colab.home(d / "out", i):
                    (clips / f"{i}.part").write_bytes((d / "out" / f"{i}.mp4").read_bytes())
                    (clips / f"{i}.part").replace(clips / f"{i}.mp4")
            if r["left"] and left >= 4 and (f["due"] or "9999") > date.today().isoformat():
                raise Later(900, f"Waiting for a free graphics card on Colab, {len(r['left'])} shots left")
    out = []
    for x, j, t in zip(p["shots"], jobs, tl):
        clip = clips / f"{j['id']}.mp4"
        real = clip.exists()
        to = _made("shots", f"{_key('real' if real else 'camera', j['id'], round(j['seconds'] * FPS), '' if real else j['camera'])}.mp4")
        if not to.exists():
            fit(clip, j["seconds"], to) if real else camera(j["still"], j["seconds"], j["camera"], to)
        if not real:
            still_only.append(t["shot"])
        out.append({**t, "line": x["line"], "file": _rel(to), "sha256": core.sha(to)})
    return {"timeline": out, "camera_only": still_only}


# ---------------------------------------------------------------------------------------------- edit and checks
def _sound(name: str) -> Path:
    if name in ("rain", "wind"):
        p = _made("sounds", f"{name}.wav")
        if not p.exists():
            src = {"rain": "anoisesrc=c=pink:d=8:r=48000:a=0.5:seed=3,highpass=f=500,lowpass=f=9000,afade=t=in:d=0.6,afade=t=out:st=6.5:d=1.5",
                   "wind": "anoisesrc=c=brown:d=8:r=48000:a=0.8:seed=5,bandpass=f=420:w=300,tremolo=f=0.25:d=0.7,afade=t=in:d=1,afade=t=out:st=6:d=2"}[name]
            ff.run("-f", "lavfi", "-i", src, "-ac", 2, p)
        return p
    d = _made("sounds", "x").parent
    if not (p := d / f"{name}_1.wav").exists():
        import subprocess
        import speak
        subprocess.run([str(speak.PYTHON), str(ROOT / "engines/music/animals.py"), str(d)], check=True, capture_output=True)
    return p


def edit(db, f: dict, s: dict) -> dict:
    from luxe.runner import output
    _tools()
    import mix
    import subtitles
    from compose import compose
    r, d = s["round"], core.folder(f["id"])
    p, tl, k = output(db, f["id"], "plan", r), output(db, f["id"], "motion", r)["timeline"], look(f)
    lines, _, end = times(output(db, f["id"], "voice", r)["lines"], p["shots"])
    energy = [[0, p["energy"][0]]] + [[x["start"], max(.1, min(1, e))] for x, e in zip(lines, p["energy"])] + [[end, .2]]
    music = compose(end, _made("music", "x").parent, energy, seed=f["id"], tempo=k.get("tempo", 84))
    effects = [(_sound(q["name"]), t["t0"] + (t["t1"] - t["t0"]) * max(0, min(.95, q["at"])), -13 if q["name"] in ("rain", "wind") else -9)
               for x, t in zip(p["shots"], tl) for q in x["sounds"]]
    track, sound, level = d / "track.wav", d / "sound.wav", d / "level.wav"
    mix.mix(track, end, [(DATA / x["file"], x["start"]) for x in lines], music, effects)
    ff.run("-i", track, "-i", checks.OUTRO, "-filter_complex", "[0:a]aresample=48000,aformat=channel_layouts=stereo[a];[1:a]aresample=48000,aformat=channel_layouts=stereo[b];[a][b]concat=n=2:v=0:a=1[s]",
           "-map", "[s]", "-c:a", "pcm_s24le", sound)
    ff.level(sound, level)
    words = [{**w, "start": x["start"] + w["start"], "end": x["start"] + w["end"]} for x in lines for w in x["words"]]
    subs = subtitles.overlay(words, end, d / "subtitles")
    n, clean, final = len(tl), d / f"clean_r{r}.mp4", d / f"film_r{r}_{f['language']}.mp4"
    a, b = d / "part1.mp4", d / "part2.mp4"
    ff.run(*[q for x in tl for q in ("-i", DATA / x["file"])], "-i", checks.OUTRO, "-i", checks.MARK, "-i", level, "-i", subs, "-filter_complex",
           "".join(f"[{i}:v]settb=1/{FPS},setpts=N[c{i}];" for i in range(n)) + "".join(f"[c{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0,fps={FPS}[v];"
           f"[v][{n + 3}:v]overlay=eof_action=pass,format=yuv420p,setsar=1[s];[{n}:v]format=yuv420p,setsar=1,fps={FPS}[o];[s][o]concat=n=2:v=1:a=0,split[v1][x];"
           f"[x][{n + 1}:v]overlay=enable='lt(t,{end})',format=yuv420p[v2]",
           "-map", "[v1]", *X264, a, "-map", "[v2]", "-map", f"{n + 2}:a", *X264, "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", b)
    a.replace(clean)
    b.replace(final)
    for q in (track, sound, level):
        q.unlink(missing_ok=True)
    return {"file": _rel(final), "clean": _rel(clean)}


def agent(db, f: dict, s: dict) -> claude.Reply:
    return plan(db, f, s)


def work(db, f: dict, s: dict) -> dict:
    from luxe.runner import output
    if s["name"] == "checks":
        e, v = output(db, f["id"], "edit", s["round"]), output(db, f["id"], "voice", s["round"])
        return {"checks": [*checks.film(DATA / e["file"], clean=DATA / e["clean"]),
                           {"check": "voice says the script", "ok": len(v["listen"]) <= 1, "value": "every line" if not v["listen"] else f"listen to line {', '.join(map(str, v['listen']))}"}]}
    return {"voice": voice, "looks": looks, "pictures": stills, "motion": motion, "edit": edit}[s["name"]](db, f, s)


def finish(c, f: dict, rows: dict) -> None:
    was = core.latest(c, f["id"], "final")
    before = {x["file"] for x in json.loads(was["meta"]).get("timeline", [])} if was else set()
    tl, say = rows["motion"]["timeline"], []
    if was:
        new = [str(x["shot"]) for x in tl if x["file"] not in before]
        say.append(f"{rows['plan']['changed']} Made again: {'shot ' + ', '.join(new) if new else 'no shot'}.")
    say += [f"Look at shot {x['shot']}: {x['weak']}" for x in rows["pictures"]["shots"] if x["weak"]]
    if n := len(rows["motion"]["camera_only"]):
        say.append(f"In {n} of {len(tl)} shots only the camera moves, not the character.")
    core.final_ready(c, f["id"], DATA / rows["edit"]["file"], rows["checks"]["checks"], {"timeline": tl}, " ".join(x.strip() for x in say))
