"""From an approved script to a finished film, for every story show. What differs between shows is in packs/<format>/look.yaml.

plan (agent) -> voice -> looks -> pictures -> motion -> edit -> checks. Every piece is named by what is in it, so a film that was
stopped continues, and after the owner's comments only the changed shots are made again."""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import yaml

from luxe import checks, claude, core, editions, ff, pace
from luxe.config import DATA, LIMITS, ROOT
from luxe.greybox import comments, prev, script_of
from luxe.trouble import Ask, Fixable, Later

STEPS = [["plan", "agent", "Animation Director"], ["voice", "work", "Dubbing Artist"], ["looks", "work", "Production Designer"],
         ["pictures", "work", "Animation Director"], ["motion", "work", "Animation Director"], ["edit", "work", "Editor"], ["checks", "work", "Script Supervisor"]]
SHORTER = [["shorten", "agent", "Dialogue Writer"]]           # the voice cannot say the script in time: a shorter one goes to the owner
FPS, LEAD, GAP, TAIL, FASTEST = 30, pace.LEAD, pace.GAP, pace.TAIL, pace.FASTEST
SHARP = 4                                                     # the camera works on a picture this many times larger, so it does not shake
CAMERA = ["push_in", "pull_back", "left", "right", "up", "down"]
SOUNDS = ["bark_dog", "meow_cat", "moo_cow", "moo_buffalo", "grunt_buffalo", "bell_cow", "chewing", "rain", "wind"]
TIGHT = .17                                                   # the shortest breath between two lines, in seconds
ACTS = ("gem_", "el_")                                        # voices that act from words: used as the owner chose them, never bent
PERSON = {"legs": 2, "hands": 2, "ears": 2, "eyes": 2}
X264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(FPS)]


class Limited(Exception):
    """Claude's limit was reached inside a work step."""
    def __init__(self, reply: claude.Reply):
        super().__init__("Claude limit reached")
        self.reply = reply


def _tools():
    """The engines are plain scripts, not a package."""
    for d in ("engines/voice", "engines/music", "engines/story3d", "engines/motion"):
        if str(ROOT / d) not in sys.path:
            sys.path.append(str(ROOT / d))


def _variant(s: dict) -> int:
    """How many different tries were used before this one. New pictures, words and machines depend on it."""
    return s.get("variant") or 0


def look(f: dict) -> dict:
    return yaml.safe_load((ROOT / "packs" / f["format"] / "look.yaml").read_text())


def silent(x: dict) -> bool:
    """A line without words: a shot that is told only by what we see."""
    return not (x.get("te") or "").strip()


def scenes(script: dict) -> list[dict]:
    """The lines of the film as it is made. The best hook always comes first: if the script does not open with it, it is spoken before line 1.
    The hooks are a part of the script the owner approved, so nothing is said that he did not read."""
    lines, hooks, n = script["lines"], script.get("hooks") or [], script.get("best_hook") or 0
    for x in lines:
        if silent(x) and not (isinstance(x.get("seconds"), (int, float)) and .5 <= x["seconds"] <= 20):
            raise RuntimeError(f"Line {x['id']} has no words and no length. A silent line needs between 0.5 and 20 seconds")
    h = hooks[n] if 0 <= n < len(hooks) else None
    if not h or silent(h) or silent(lines[0]):                # a mute story opens with a picture, not with a sentence
        return lines
    plain = lambda t: re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()
    hook, start = plain(h["te"]), plain(" ".join(x.get("te") or "" for x in lines[:3]))
    if start.startswith(hook) or difflib.SequenceMatcher(None, hook, plain(lines[0]["te"])).ratio() >= .75:
        return lines
    return [{**{k: v for k, v in lines[0].items() if k in ("place", "time", "scene")}, "id": 0, "speaker": h.get("speaker") or lines[0]["speaker"], "te": h["te"], "te_script": h["te_script"], "en": h.get("en", ""),
             "picture": h.get("picture") or f"The strongest moment of the film, for the words: {h.get('en') or h['te']}", "feeling": h.get("feeling") or lines[0].get("feeling", "")}, *lines]


def length(db, f: dict) -> list:
    """Shortest and longest length of this film in seconds. Only a kind of film named under `long` in the look may be longer than the others."""
    k = look(f).get("long")
    if k and f["format"] == "movie_reviews":
        from luxe.wings import movies
        return k.get((movies.link(db, f["parent_id"] or f["id"]) or {}).get("mode"), LIMITS["film_seconds"])
    return LIMITS["film_seconds"]


def posters(db, f: dict) -> list[dict]:
    """Official posters and stills the owner saved for this movie, with their credit. They are shown as they came, never painted again."""
    if f["format"] != "movie_reviews":
        return []
    from luxe.wings import movies
    return movies.pictures(db, f["parent_id"] or f["id"])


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
def _shape(k: dict, lines: int, most: int = 28, posters: int = 0) -> dict:
    S, I, N = {"type": "string"}, {"type": "integer"}, {"type": "number"}
    o = lambda **p: {"type": "object", "additionalProperties": False, "required": list(p), "properties": p}
    a = lambda x, lo=0, hi=30: {"type": "array", "items": x, "minItems": lo, "maxItems": hi}
    return o(people=a(o(id=S, label=S, look=S, must=a(S, 2, 5), real_name=S)), voices=a(o(speaker=S, voice={"type": "string", "enum": k["voices"]}, size=N)),
             places=a(o(id=S, look=S), 0, 6), energy=a(N, lines, lines),
             shots=a(o(line=I, share=N, who=a(S, 0, 3), poses=a(o(who=S, pose=S, face=S)), place=S, picture=S, movement=S, camera={"type": "string", "enum": CAMERA},
                       sounds=a(o(name={"type": "string", "enum": SOUNDS}, at=N), 0, 2), take=I, **({"poster": {"type": "integer", "minimum": 0, "maximum": posters}} if posters else {})), lines, max(most, lines)), changed=S)


def problems(plan: dict, script: dict, k: dict, known: dict, old: dict, posters: int = 0) -> list[str]:
    """What code can see is wrong in a plan. An empty list means it can be made."""
    ids = [x["id"] for x in scenes(script)]
    people, places = {*known["characters"], *old["people"], *(p["id"] for p in plan["people"])}, {*known["places"], *old["places"], *(p["id"] for p in plan["places"])}
    speakers, cast = {x["speaker"] for x in scenes(script) if not silent(x)}, {v["speaker"]: v for v in plan["voices"]}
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
    shown, by_id = [s for s in plan["shots"] if s.get("poster")], {x["id"]: x for x in scenes(script)}
    for s in shown:                                           # the owner's rule: official pictures for a few seconds only
        x = by_id.get(s["line"], {})
        sec = (float(x.get("seconds") or 0) if silent(x) else pace.speaking(x, k) if x else 0) * s["share"]
        if s["poster"] > posters or s["who"] or sec > 3.5:
            bad.append(f"The shot of line {s['line']} with a poster must use a number from the list, have nobody in who, and last at most 3.5 seconds, not {sec:.1f}.")
    if len(shown) > 3:
        bad.append("At most three shots may show a poster or still.")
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
    from luxe.wings import requests
    if f["parent_id"]:                                        # the English version shows the same pictures
        return claude.Reply(ok=True, data=output(db, f["parent_id"], "plan"))
    k, script, al = look(f), script_of(db, f), album(f)
    known, last, final = _known(k), output(db, f["id"], "plan"), prev(db, f, "final")
    if last and not final and script.get("shorter") and not problems(last, script, k, known, al, len(posters(db, f))):
        return claude.Reply(ok=True, data={**last, "changed": "Only words were made shorter, so the pictures stay."})
    j = lambda x: json.dumps(x, ensure_ascii=False)
    todo, own, most = scenes(script), posters(db, f), length(db, f)[1]
    line = lambda n, c: f"- {n}: {c['look']}" + (f" | poses: {', '.join(b for b in c['body'] if b not in k.get('no_poses', []))} | faces: {', '.join(c['face'])}" if "sheet" in c else "")
    timeline = json.loads(final["meta"]).get("timeline", []) if final else []
    # a voice of an earlier episode counts only while the show still uses it: the owner refused the first ones
    fixed = {**k.get("cast", {}), **{c["speaker"]: c["voice"] for c in al["people"].values() if c.get("voice") and c["voice"]["voice"] in k["voices"]}}
    by_name, notes = {n.lower(): c for n, c in fixed.items()}, []
    for c in comments(db, f):
        shot = next((t["shot"] for t in timeline if c["t"] is not None and t["t0"] <= c["t"] < t["t1"]), None)
        notes.append({"comment": c["text"], **({"shot": shot} if shot else {})})
    text = f"""You are the Animation Director of LUXE STUDIOS. Turn this approved script into shots for a film that feels like a small feature film: faces that feel something, bodies that do something, a camera with a reason.
The script is approved. Never change its words.

Script: {j([{x: l[x] for x in ('id', 'speaker', 'te', 'en', 'seconds', 'place', 'scene', 'picture', 'action', 'camera', 'sound', 'feeling') if l.get(x) not in (None, '')} for l in todo])}
A line without te is silent: nobody speaks in it, it lasts its seconds, and the picture alone must tell what happens. Give it a sound if it names one of the list.
The film is made twice, tall for phones and wide for television, from the same shots.

The look: {k['style']}
{k.get('rules', '')}
People and animals that already exist, use their ids:
{chr(10).join([line(n, c) for n, c in known['characters'].items()] + [f"- {n}: {c['look']}" for n, c in al['people'].items()]) or '- none yet'}
Places that already exist, use their ids:
{chr(10).join(f"- {n}: {c['look']}" for n, c in {**known['places'], **al['places']}.items()) or '- none yet'}
Voices: {j(k['voices'])}. Fixed: {j(fixed)}
{requests.brief(db, f['id'], 'pictures')}

How the pictures are made: a picture model gets the character sheet, the place and your words, and makes one still. A video model then moves it for up to 5 seconds. So:
- people: only new ones who are seen. id: small letters and _. look: age, build, face, hair, every piece of clothing with its colour, the same words that would fit every shot. must: what has to be right each time, only things as big as clothes, hair, age and build. Never a scar, mole or other tiny mark, in look or in must, unless a line speaks of it: the picture model cannot keep it in its place. real_name: the name of a real historical person who died more than 100 years ago, otherwise an empty string. Never show God, a prophet or a living person.
- places: only new ones, at most 3. look: what is there, colours, light, time of day. No people in it.
- voices: one for everyone who has words, none for a silent film. size: always 1. Two speakers never share a voice.
- shots: one or two for each line, in order, {round(14 * most / 60)} to {round(22 * most / 60)} in all. A line of more than 9 words needs two. share: the part of the line's time, the shares of one line add up to 1. At most two characters in a shot if the story allows it, three at the very most, and nobody who is not in `who`: no crowds, no hands of others.
- picture: in English, one single moment, frozen: shot size, angle, who is where, what the hands or paws do, the face, the light. It must be possible to draw. Never write text in the picture. Say what is there, not what is not there.
- What the picture model cannot do, so never ask for it: a character from behind or half hidden, a shadow, reflection or mirror that shows a shape, a view through something, an exact gesture of single fingers, more than one action at once, a face that shows two feelings. Show faces from the front, three-quarter or side. If the story needs a shadow or something hidden, show the face of the one who sees it.
- movement: what moves in the next seconds: the body, the eyes, hair, cloth, rain, dust. One action. If the character speaks in this shot, write that the mouth moves as it talks.
- poses: for characters with a sheet the nearest pose and face from their lists, otherwise leave them out.
- Never two shots after each other with the same size and angle. Whole heads are inside the picture with some room around them, and in a close shot the face is in the upper two thirds.
- The first shot is the hook: in the middle of the action, it stops a thumb. Never a logo, a title or an empty place. The last one stays with a feeling.
- sounds: only when we see their cause. at: 0 to 1 inside the shot. energy: for each line the strength of the music, 0 to 1.
- take: 1. changed: an empty string."""
    if own:
        text += ("\n- poster: 0, or the number of an official picture of the movie. It is shown whole with its credit for 2 to 3 seconds, in one to three shots, only where the line speaks of the movie itself. "
                 f"Such a shot has nobody in who. The pictures: {j([{'number': n, 'kind': x['kind'], 'credit': x['credit']} for n, x in enumerate(own, 1)])}")
    if last and notes:
        text += (f"\n\nThis film exists already. Its plan: {j(last)}\nThe owner watched it and says: {j(notes)}\nChange only what they ask for and copy every other shot letter for letter. "
                 "If a shot only came out badly, keep its words or make them simpler and raise its take by 1. changed: in simple words, which shots you make again and why.")
    r = None
    for _ in range(2):                                        # code reads the plan, and the planner gets one chance to repair it
        r = claude.run(text, schema=_shape(k, len(todo), round(28 * most / 60), len(own)), model="opus")
        if not r.ok:
            return r
        for v in r.data["voices"]:
            if c := by_name.get(v["speaker"].lower()):
                v.update({"voice": c, "size": 1.0} if isinstance(c, str) else c)
            if v["voice"].startswith(ACTS):                 # chosen by the owner as they are
                v["size"] = 1.0
        r.data["people"] = [p for p in r.data["people"] if p["id"] not in known["characters"] and p["id"] not in al["people"]]
        r.data["places"] = [p for p in r.data["places"] if p["id"] not in known["places"] and p["id"] not in al["places"]]
        if not (bad := problems(r.data, script, k, known, al, len(own))):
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
    """When each line starts, and when each shot starts and ends. A silent line has its own length and needs no breath after it."""
    t, starts, gap = LEAD, [], 0
    for x in spoken:
        starts.append(t)
        gap = 0 if x.get("silent") else x.get("gap", GAP)
        t += x["seconds"] + gap
    end = t - gap + TAIL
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


def _voices(p: dict, k: dict) -> list[dict]:
    """The voices of a plan. A plan that was made before the owner changed a voice gets the new one."""
    return [{**v, "voice": k.get("swap", {}).get(v["voice"], v["voice"])} for v in p["voices"]]


def voice(db, f: dict, s: dict) -> dict:
    from luxe.runner import output
    _tools()
    import elevenlabs
    import gemini
    import speak
    from spelling import roman
    p, script, te = output(db, f["id"], "plan", s["round"]), scenes(script_of(db, f)), f["language"] == "te"
    k = look(f)
    cast = {v["speaker"]: {"voice": v["voice"], "size": v["size"]} for v in _voices(p, k)}
    if not te:
        # these voices speak English too, so everyone keeps the voice he has
        cast = {w: {"voice": v["voice"], "lang": "en"} if v["voice"].startswith(ACTS) else k["english"].get(w) or k["english"]["others"] for w, v in cast.items()}
    lines = [{"id": x["id"], "who": x["speaker"], "text": x["te_script"] if te else x["en"], "delivery": deliver(x["feeling"]), "feeling": x["feeling"]} for x in script if not silent(x)]
    paid = []
    book = lambda letters: paid.append(core.spend(db, f["id"], "Dubbing Artist", "elevenlabs_letter", letters))
    try:
        spoken = {x["id"]: x for x in speak.speak(lines, cast, core.folder(f["id"]) / f"voice_{_key(cast)}", raw=_made("gemini", "x").parent, book=book)} if lines else {}
    except elevenlabs.Busy as e:
        raise Later(e.seconds, f"Waiting for ElevenLabs, the lines already spoken are kept. {e}", what="elevenlabs") from None
    except (elevenlabs.Refused, core.Refused) as e:
        raise Ask(str(e), "Look at the key, the credits or the money limit for the voices. Then press Try again. The lines already spoken are kept.") from None
    except gemini.Busy as e:
        raise Later(e.seconds, f"Waiting for the free voices of Google, the lines already spoken are kept. {e}", what="google") from None
    except gemini.Refused as e:
        raise Ask(str(e)) from None
    talk, still = sum(x["seconds"] for x in spoken.values()), sum(x["seconds"] for x in script if silent(x))
    most = length(db, f)[1] - ff.info(checks.OUTRO)["seconds"] - .2
    rest = LEAD + GAP * len(spoken) + TAIL + still
    fast = max(1.0, talk / (most - rest)) if most > rest else 99
    top, gap = k.get("fastest", FASTEST), GAP
    if fast > top and spoken:                                 # a moment too long: a slightly shorter breath between the lines, never less than TIGHT
        gap = GAP - (talk / top - (most - rest)) / len(spoken) - 1e-6
        fast = top if gap >= TIGHT else fast
    if fast > top:
        core.folder(f["id"]).joinpath("too_long.json").write_text(json.dumps({"seconds": {str(i): x["seconds"] for i, x in spoken.items()}, "room": most - LEAD - TAIL - GAP * len(spoken), "top": top,
                                                                              "says": f"{talk / top + rest:.0f} seconds at the fastest, and {most:.0f} is the most"}))
        raise Ask(f"The script is too long for its voices. It takes {talk / top + rest:.0f} seconds at the fastest, and {most:.0f} is the most.",
                  "Make the Telugu script a little shorter." if f["parent_id"] else "A shorter script is being written for you to approve.", again=False, propose="shorter")
    out = []
    for l in script:
        if silent(l):
            out.append({"id": l["id"], "file": None, "seconds": float(l["seconds"]), "words": [], "match": 1, "silent": True})
            continue
        x = spoken[l["id"]]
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
        out.append({"id": x["id"], "file": _rel(w), "seconds": x["seconds"] / fast, "gap": gap, "words": words, "match": x["match"]})
    return {"lines": out, "cost_usd": round(sum(paid), 4), "faster": round(fast, 3), "listen": [x["id"] for x in out if x["match"] < .6]}


# ---------------------------------------------------------------------------------------------- pictures
def _ask(n: int, who: list[str]):
    import pictures

    def ask(prompt: str) -> dict:
        r = claude.run(prompt, schema=pictures._verdict_shape(n, who), tools="Read", cwd=str(ROOT), timeout=900)
        if r.limited:
            raise Limited(r)
        if not r.ok:
            raise Fixable(f"The pictures could not be checked: {r.error[:200]}")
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


# ---------------------------------------------------------------------------------------------- a script that is too long
def _flat(t: str) -> str:
    return "".join(ch for ch in (t or "").lower() if ch.isalnum())


def _fixed_lines(script: dict) -> set:
    """Lines whose words are used in another place too: the opening hook and the promise of the next episode."""
    lines, out = script["lines"], set()
    hooks, n = script.get("hooks") or [], script.get("best_hook") or 0
    hook = _flat(hooks[n]["te"]) if 0 <= n < len(hooks) else ""
    out |= {x["id"] for x in lines[:3] if hook and _flat(x["te"]) and (_flat(x["te"]) in hook or hook in _flat(x["te"]))}
    if script.get("next_hook"):
        out |= {x["id"] for x in [x for x in lines if not silent(x)][-1:]}
    return out


def _length_now(script: dict, note: dict, new: dict) -> float:
    """Seconds with the new words, from the real recording: a shorter line takes its share of the time it took."""
    t = 0.0
    for x in scenes(script):
        y = new.get(x["id"], x)
        if silent(x):
            t += float(y.get("seconds") or x["seconds"])
        else:
            t += note["seconds"][str(x["id"])] / note["top"] * (pace.letters(y) / max(1, pace.letters(x)))
    return t


def _shorter_faults(script: dict, note: dict, new: dict) -> list[str]:
    was, fixed, bad = {x["id"]: x for x in script["lines"]}, _fixed_lines(script), []
    for i, y in new.items():
        x = was.get(i)
        if not x or i in fixed:
            bad.append(f"Line {i} {'may not change' if x else 'does not exist'}.")
        elif silent(x):
            if y["te"].strip() or not 1 <= y["seconds"] <= x["seconds"]:
                bad.append(f"Silent line {i} stays silent and gets between 1 and {x['seconds']:g} seconds.")
        elif not (y["te"].strip() and y["te_script"].strip() and y["en"].strip()):
            bad.append(f"Line {i} needs te, te_script and en.")
        elif pace.letters(y) >= pace.letters(x):
            bad.append(f"Line {i} did not get shorter.")
        elif more := set(re.findall(r"\d+", y["en"])) - set(re.findall(r"\d+", x["en"])):
            bad.append(f"Line {i} has a new number: {', '.join(sorted(more))}.")
    if not bad and (t := _length_now(script, note, new)) > note["room"] * .97:
        bad.append(f"It still takes {t:.0f} seconds. {note['room'] * .97:.0f} are free.")
    return bad


def shorten(db, f: dict, s: dict) -> claude.Reply:
    """Proposes a shorter script, line by line. The approved script is not touched: this becomes a new version, and nothing goes on without his yes."""
    script, note = script_of(db, f), json.loads(core.folder(f["id"]).joinpath("too_long.json").read_text())
    fixed, j = _fixed_lines(script), lambda x: json.dumps(x, ensure_ascii=False)
    now, S = _length_now(script, note, {}), {"type": "string"}
    schema = {"type": "object", "required": ["lines"], "properties": {"lines": {"type": "array", "minItems": 1, "items": {
        "type": "object", "required": ["id", "te", "te_script", "en", "seconds"], "properties": {"id": {"type": "integer"}, "te": S, "te_script": S, "en": S, "seconds": {"type": "number"}}}}}}
    text = f"""You are the Dialogue Writer of LUXE STUDIOS. The owner approved this script, but its voices need {now:.0f} seconds and only {note['room'] * .97:.0f} are free. Propose shorter words. He reads and approves your proposal.
The lines, with the seconds each one takes now: {j([{**{q: x.get(q) for q in ('id', 'speaker', 'te', 'te_script', 'en', 'factual')}, 'seconds': round(note['seconds'][str(x['id'])] / note['top'], 1) if not silent(x) else x['seconds'], 'silent': silent(x)} for x in scenes(script)])}
The facts it rests on: {j([{q: x.get(q) for q in ('number', 'claim')} for x in script.get('sources', [])])}
Rules:
- Return only the lines you change, as few as possible. Never add, remove or join lines. The speaker stays.
- These lines may not change: {sorted(fixed | {0}) if fixed else 'none'}.
- The story, the jokes, every opinion and every feeling stay. A line of fact says the same or less, never more, never a new number, and no doubt that it carries may be lost.
- te: spoken Telugu in English letters. te_script: exactly the same words in Telugu script. en: the same in English. seconds: 0 for a spoken line.
- A silent line may get fewer seconds, at least 1. Its te, te_script and en stay empty."""
    usd = tokens = 0
    for _ in range(2):
        r = claude.run(text, schema=schema, model="opus")
        usd, tokens = usd + r.usd, tokens + r.tokens
        if not r.ok:
            break
        new = {x["id"]: x for x in r.data["lines"]}
        bad = _shorter_faults(script, note, new)
        facts = [{"id": x["id"], "before": x["en"], "after": new[x["id"]]["en"], "after_te": new[x["id"]]["te_script"], "facts": [q["claim"] for q in script["sources"] if q["number"] in x["sources"]]}
                 for x in script["lines"] if x["id"] in new and x.get("factual")]
        if not bad and facts:
            c = claude.run(f"Lines of a film were made shorter. For each: ok is true only if the new words, in English and in Telugu, still say what the facts say, claim nothing more, and lose no doubt. Lines: {j(facts)}",
                           schema={"type": "object", "required": ["lines"], "properties": {"lines": {"type": "array", "items": {"type": "object", "required": ["id", "ok", "why"], "properties": {"id": {"type": "integer"}, "ok": {"type": "boolean"}, "why": S}}}}}, model="sonnet")
            usd, tokens = usd + c.usd, tokens + c.tokens
            if not c.ok:
                c.usd, c.tokens = usd, tokens
                return c
            ok = {x["id"]: x for x in c.data["lines"]}
            bad = [f"Line {x['id']}: {ok.get(x['id'], {}).get('why') or 'its fact was not checked'}." for x in facts if not ok.get(x["id"], {}).get("ok")]
        if not bad:
            r.data = {"lines": list(new.values()), "was": round(now, 1), "now": round(_length_now(script, note, new), 1), "says": note["says"]}
            r.usd, r.tokens = usd, tokens
            return r
        text += f"\n\nYour last answer: {j(r.data)}\nIt cannot be used: {' '.join(bad)} Return all changed lines again, repaired."
    r.usd, r.tokens = usd, tokens
    if r.ok:
        r.ok, r.data, r.error = False, None, "No shorter script was good enough: " + " ".join(bad)
    return r


def shortened(c, f: dict) -> None:
    """The proposal becomes a new script version that waits for his yes."""
    d = json.loads(c.execute("SELECT output FROM steps WHERE film_id=? AND round=? AND name='shorten'", (f["id"], f["round"])).fetchone()[0])
    script, new = json.loads((DATA / core.latest(c, f["id"], "script")["path"]).read_text()), {x["id"]: x for x in d["lines"]}
    for x in script["lines"]:
        if y := new.get(x["id"]):
            x.update({"seconds": y["seconds"]} if silent(x) else {q: y[q] for q in ("te", "te_script", "en")})
    script["shorter"] = True                                  # the pictures were planned for the same lines, so the plan can stay
    core.script_ready(c, f["id"], script, f"The voices could not say it in time: {d['says']}. Shorter now: line {', '.join(str(i) for i in sorted(new))}. The words you approved before are kept as the older version. "
                      "Nothing more is made before you approve this one.")


MARK = re.compile(r"\b(scars?|moles?|birthmarks?|freckles?|dimples?|tattoos?|beauty spots?)\b", re.I)


def _plain(x: dict) -> tuple[dict, list[str]]:
    """A person without scars, moles and other tiny marks. The picture model puts them in a new place every time, so each shot would be
    refused, or the face would change from shot to shot. Clothes, hair, age and body stay in the check. Gives what was left out."""
    must, parts = [m for m in x["must"] if not MARK.search(m)], [q.strip() for q in x["look"].split(",")]
    if not must:                                              # nothing else to know this person by: leave it as it is
        return x, []
    return {**x, "must": must, "look": ", ".join(q for q in parts if not MARK.search(q))}, [q for q in parts if MARK.search(q)]


def looks(db, f: dict, s: dict) -> dict:
    """A picture of every new person and place, before any shot. It goes into the album of the show."""
    from luxe.runner import output
    _tools()
    import pictures
    p, k, new = output(db, f["id"], "plan", s["round"]), look(f), []
    voices = {v["speaker"].lower(): v for v in _voices(p, k)}
    spoken, left = json.dumps([x["en"] for x in scenes(script_of(db, f))]), {}
    for x in p["people"]:
        al = album(f)
        if x["id"] in al["people"]:
            continue
        if not MARK.search(spoken):                           # a mark the story talks about has to be seen
            x, gone = _plain(x)
            left.update({x["label"]: gone} if gone else {})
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
        first = 1 + 10 * _variant(s)                          # tries that failed before this one: a second try of this step paints new pictures, not the same five again
        good, seen = _try(shot, {}, range(first, first + 5))
        if not good:
            good, more = _repair(shot, seen, first)
            seen += more
        if not good:
            raise Fixable(f"No good picture of {x['label']}: {seen[-1]['faults']}")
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
    return {"new": new, "people": [x["file"] for x in album(f)["people"].values()], "left_out": left}


def stills(db, f: dict, s: dict) -> dict:
    from luxe.runner import output
    _tools()
    p, k = output(db, f["id"], "plan", s["round"]), look(f)
    import pictures
    painted, own = [], posters(db, f)
    made, out, note = _cast(f, p), [], core.folder(f["id"]) / "simpler.json"
    places = {**pictures.CAST["places"], **album(f)["places"]}
    simpler = json.loads(note.read_text()) if note.exists() else {}
    for n, x in enumerate(p["shots"], 1):
        if i := x.get("poster"):
            if i > len(own):
                raise RuntimeError(f"The movie picture for shot {n} is not there any more, or its file was changed")
            two = {s: editions.poster(DATA / own[i - 1]["path"], own[i - 1]["credit"], s, _made("posters", f"{_key(core.sha(DATA / own[i - 1]['path']), own[i - 1]['credit'], s)}.png")) for s in editions.SIZE}
            painted.append(two)
            out.append({"shot": n, "file": _rel(two[editions.TALL]), "score": 10, "weak": "", "tries": 0, "wide": _rel(two[editions.WIDE]), "wide_whole": False, "credit": own[i - 1]["credit"]})
            continue
        base = {"who": x["who"], "place": x["place"], "size": (576, 1024), "style": k["style"], "cast": {q["who"]: {"pose": q["pose"], "face": q["face"]} for q in x["poses"]}}
        first = 1 + 100 * (x["take"] - 1)
        good, seen = _try({**base, "text": x["picture"]}, made, range(first, first + 3))
        if not good:
            good, more = _repair({**base, "text": x["picture"]}, seen, first)
            seen += more
            good = good or _close(seen, x["who"])
        if not good:                                          # the words ask for too much: say it more simply, once
            key = _key(x["picture"], first, *([_variant(s)] if _variant(s) else []))      # new words for each try
            if key not in simpler:
                r = claude.run(f"A picture model failed three times on this shot of an animated film. Write it again in simpler words: same moment, same feeling, same characters ({', '.join(x['who'])}), "
                               f"easier pose and angle, fewer things, faces seen from the front or in three-quarter view turned to the right side of the picture. English, at most 45 words.\nShot: {x['picture']}\nWhat went wrong: {[v['faults'] for v in seen]}",
                               schema={"type": "object", "required": ["picture"], "properties": {"picture": {"type": "string"}}}, model="sonnet")
                if r.limited:
                    raise Limited(r)
                if not r.ok:
                    raise Fixable(r.error)
                simpler[key] = r.data["picture"]
                note.write_text(json.dumps(simpler, ensure_ascii=False))
            again = first + 10 * _variant(s)                                # a second try of this step paints new pictures
            safe = {w: {**q, "pose": "quarter"} for w, q in base["cast"].items()}
            good, more = _try({**base, "text": simpler[key], "cast": safe}, made, range(again, again + 3))
            seen += more
            good = good or _close(more, x["who"])
        if not good:
            raise Fixable(f"Shot {n} has no usable picture: {seen[-1]['faults']}")
        weak = "" if good.get("passed", True) else good["faults"]     # a small fault is told to the owner
        wide, whole = _wide(x["picture"], good["file"], first, places.get(x["place"], {}).get("look", ""), _variant(s))
        painted.append({editions.TALL: Path(good["file"]), editions.WIDE: wide})
        out.append({"shot": n, "file": _rel(good["file"]), "score": good["score"], "weak": weak, "tries": len(seen), "wide": _rel(wide), "wide_whole": whole})
    for shape, seen in _faces(f, painted).items():
        for x, face in zip(out, seen):
            x.setdefault("high", {})[shape] = editions.stands_high(shape, face)
    return {"shots": out}


LIGHT = re.compile(r"\b(light|lit|sun\w*|dust|colou?rs?|morning|evening|night|dark\w*|dim|blue|gold\w*|shadows?|sky|moon\w*|candle|flame|storm\w*)\b", re.I)
SIDES = {"type": "object", "additionalProperties": False, "required": ["seam", "same_light", "somebody_new", "same_place", "why"], "properties": {
    **{n: {"type": "boolean"} for n in ("seam", "same_light", "somebody_new", "same_place")}, "why": {"type": "string"}}}


def _sides(picture: Path) -> bool:
    """Looks only at what was added left and right. The middle is the tall picture itself, which was checked before."""
    r = claude.run(f"Open this picture with the Read tool: {picture}\nIt is a wide film picture. The middle third is finished and right. The left and the right part were painted on later. Look closely at both joins and both sides.\n"
                   "seam: a hard or clearly visible edge, a washed-out or blurred panel, or a sudden jump of brightness or colour where a side meets the middle. A soft change that a viewer would take for light or shadow is no seam.\n"
                   "same_light: both sides have the time of day and the light of the middle.\nsomebody_new: a person or animal in the left or right part who is not a natural part of someone in the middle.\n"
                   "same_place: the sides belong to the place of the middle, for example no trees growing inside a room.\nwhy: one short sentence.", schema=SIDES, model="sonnet", tools="Read", cwd=str(ROOT), timeout=600)
    if r.limited:
        raise Limited(r)
    if not r.ok or not isinstance(r.data, dict):
        raise Fixable(f"The sides of a wide picture could not be checked: {r.error[:200]}")
    return r.data["seam"] is False and r.data["same_light"] is True and r.data["somebody_new"] is False and r.data["same_place"] is True


def _wide(words: str, tall: str | Path, first: int, place: str, variant: int = 0) -> tuple[Path, bool]:
    """The tall picture grows to the left and to the right. Only the sides are painted: the middle is laid back over them, so the characters stay
    exactly the ones that were checked. True if no try was right and the tall picture is shown whole, with soft sides.
    variant: how many tries of the step went before. Sides that passed then are kept, sides that were refused are painted with new seeds."""
    import pictures
    key = _key(core.sha(Path(tall)))
    canvas = editions.room(Path(tall), _made("wide", f"room_{key}.png"))
    # The place says what is there, the shot says how it is lit: "morning light" in the place once turned a night shot into day.
    place = ", ".join(q.strip() for q in place.rstrip(" .").split(",") if not re.search(r"\b(light|sun|dust|colou?rs)\b", q, re.I))
    light = " ".join(q for q in re.split(r"(?<=[.])\s+", words) if LIGHT.search(q))[:260]
    text = ("Image 1 is a wide film picture that is only painted in the middle. The flat grey areas on the left and on the right are empty. Fill all grey with more of the very same place, a quiet background with nobody in it. "
            + (f"The place: {place}. " if place else "") +
            f"The light, the darkness, the time of day and the colour of the walls are exactly those of the painted middle{': ' + light if light else '.'} "
            "Everything runs on from the painted middle without a break, with the same softness. Only things that belong to this place, nothing from outside it. "
            "One single seamless wide picture, no grey left, no visible edge, no frame, no border. The middle stays exactly as it is.")
    old = [first + 10 * v + n for v in range(variant) for n in range(4)]
    for seed in [*old, *range(first + 10 * variant, first + 10 * variant + 4)]:
        raw = Path(pictures.picture(text, [str(canvas)], seed, editions.PAINT[editions.WIDE]))
        if editions.unfilled(raw):
            continue
        p = editions.join(raw, canvas, _made("wide", f"joined_{_key(core.sha(raw), key)}.png"))
        good = p.with_suffix(".good")                         # a picture that passed is not asked about again
        if good.exists() or (seed not in old and _sides(p)):
            good.touch()
            return p, False
    return editions.whole(Path(tall), _made("wide", f"{key}.png")), True


BOX = {"type": "object", "required": ["shot", "top", "bottom"], "properties": {"shot": {"type": "integer"}, "top": {"type": "number"}, "bottom": {"type": "number"}}}


def _faces(f: dict, painted: list[dict]) -> dict:
    """Where the faces are, so subtitles never cover a mouth. One look at all pictures together. If it fails, subtitles stand low as always."""
    note = core.folder(f["id"]) / f"faces_{_key([[core.sha(p) for p in x.values()] for x in painted])}.json"
    if note.exists():
        return json.loads(note.read_text())
    sheets = {s: editions.sheet([x[s] for x in painted], s, core.folder(f["id"]) / f"faces_{'tall' if s == editions.TALL else 'wide'}.png") for s in (editions.TALL, editions.WIDE)}
    r = claude.run("Subtitles must not cover faces. Open both files with the Read tool. Each shows the numbered pictures of a film. The thin red lines are at 0.25, 0.5 and 0.75 of the height of a picture.\n"
                   f"tall: {sheets[editions.TALL]}\nwide: {sheets[editions.WIDE]}\nFor every picture of both files: top and bottom of the part of its height that is filled by the face of the biggest person or animal, "
                   "from the eyes to the chin or the end of the muzzle. 0 is the top edge of that picture, 1 is its bottom edge. No face: top 0 and bottom 0.",
                   schema={"type": "object", "required": ["tall", "wide"], "properties": {"tall": {"type": "array", "items": BOX}, "wide": {"type": "array", "items": BOX}}},
                   model="sonnet", tools="Read", cwd=str(ROOT), timeout=600)
    if r.limited:
        raise Limited(r)
    if not r.ok or not {"tall", "wide"} <= set(r.data or {}):
        return {}
    out = {}
    for name, shape in (("tall", editions.TALL), ("wide", editions.WIDE)):
        by = {x["shot"]: x for x in r.data[name]}
        out[shape] = [by.get(n) for n in range(1, len(painted) + 1)]
    note.write_text(json.dumps(out))
    return out


# ---------------------------------------------------------------------------------------------- movement
def camera(still: Path, seconds: float, move: str, to: Path, size: tuple[int, int] = (1080, 1920)) -> None:
    """A slow, smooth camera over a still. Worked on at four times the size, so it does not shake."""
    n, (w, h) = max(2, round(seconds * FPS)), size
    e = f"(0.5-0.5*cos(PI*on/{n - 1}))"
    z = {"push_in": f"1.02+0.10*{e}", "pull_back": f"1.12-0.10*{e}"}.get(move, "1.10")
    x = {"left": f"(iw-iw/zoom)*(1-{e})", "right": f"(iw-iw/zoom)*{e}"}.get(move, "(iw-iw/zoom)/2")
    y = {"up": f"(ih-ih/zoom)*(1-{e})", "down": f"(ih-ih/zoom)*{e}"}.get(move, "(ih-ih/zoom)*0.45")
    t = to.with_suffix(f".{os.getpid()}.mp4")
    ff.run("-i", still, "-vf", f"scale={w * SHARP}:{h * SHARP}:force_original_aspect_ratio=increase:flags=lanczos,crop={w * SHARP}:{h * SHARP},zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={w}x{h}:fps={FPS},setsar=1",
           "-frames:v", n, "-an", *X264, t)
    t.replace(to)


def fit(clip: Path, seconds: float, to: Path, size: tuple[int, int] = (1080, 1920)) -> None:
    """A clip from the video model, 16 pictures a second and small, becomes full size at 30 with exactly the length of the shot."""
    n, have, (w, h) = round(seconds * FPS), ff.info(clip)["seconds"], size
    slow = max(1.0, seconds / max(.1, have - .1))
    t = to.with_suffix(f".{os.getpid()}.mp4")
    ff.run("-i", clip, "-vf", f"setpts={slow:.4f}*PTS,minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:vsbmc=1:scd=none,scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
           f"crop={w}:{h},unsharp=5:5:0.4,tpad=stop_mode=clone:stop_duration=1,setsar=1", "-frames:v", n, "-an", *X264, t)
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
        for shape, name in ((editions.TALL, "file"), (editions.WIDE, "wide")):      # each edition is animated from its own picture
            jobs.append({"id": _key(core.sha(DATA / q[name]), x["movement"], frames, x["take"], k["style"]), "still": DATA / q[name], "seconds": sec, "camera": x["camera"], "shape": shape, "credit": q.get("credit"),
                         "prompt": f"{x['movement']} Smooth, natural, lifelike movement. The character keeps exactly the same face, body and clothes. 3D animated film.", "frames": frames, "seed": x["take"]})
    clips = _made("clips", "x").parent
    if LIMITS.get("motion") == "colab":
        # the tall ones first: if the units end early, at least the film for phones moves in every shot
        todo = {j["id"]: j for j in sorted(jobs, key=lambda j: j["shape"] != editions.TALL) if not j["credit"] and not (clips / f"{j['id']}.mp4").exists()}
        if todo:
            import colab
            d = DATA / "motion" / f"film{f['id']}"
            (d / "in").mkdir(parents=True, exist_ok=True)
            for j in todo.values():
                (d / "in" / f"{j['id']}.png").write_bytes(j["still"].read_bytes())
            w, h = LIMITS["motion_size"]
            (d / "job.json").write_text(json.dumps({"items": [{"id": j["id"], "prompt": j["prompt"], "w": w if j["shape"] == editions.TALL else h, "h": h if j["shape"] == editions.TALL else w, "frames": j["frames"], "seed": j["seed"]} for j in todo.values()],
                                                      "skip": _variant(s)}))       # another kind of machine first, after one that made nothing
            used = sum(json.loads(r)["units_at_most"] for r in (d.parent / "units.jsonl").read_text().splitlines() if json.loads(r)["job"] == d.name) if (d.parent / "units.jsonl").exists() else 0
            left = LIMITS["motion_units_per_film"] - used
            if left < 4 and _variant(s):
                raise Ask(f"The {LIMITS['motion_units_per_film']} Colab units for this film are used, and {len(todo)} clips are still missing.",
                          "May this film use more units? Then the limit in config/limits.yaml has to be raised first.")
            r = colab.run(d, left) if left >= 4 else {"left": list(todo), "ended": "the units for this film are used"}
            for i in todo:
                if colab.home(d / "out", i):
                    (clips / f"{i}.part").write_bytes((d / "out" / f"{i}.mp4").read_bytes())
                    (clips / f"{i}.part").replace(clips / f"{i}.mp4")
            if r["left"] and left >= 4 and (f["due"] or "9999") > date.today().isoformat():
                if r.get("machine") and not r.get("made"):        # a machine that made nothing costs units each time, so the same one is not simply asked again
                    raise Fixable(f"The Colab machine {r['machine']} made no clip: {r['ended']}")
                raise Later(900, f"Waiting for a free graphics card on Colab, {len(r['left'])} shots left", what="colab")
    out = []
    for n, (x, t) in enumerate(zip(p["shots"], tl)):
        made, moving = {}, True
        for j in jobs[2 * n:2 * n + 2]:
            clip, size = clips / f"{j['id']}.mp4", editions.SIZE[j["shape"]]
            real = clip.exists()
            moving &= real or bool(j["credit"])               # an official poster is a still by nature
            to = _made("shots", f"{_key('real' if real else 'camera', j['id'], round(j['seconds'] * FPS), '' if real else j['camera'])}.mp4")
            if not to.exists():
                fit(clip, j["seconds"], to, size) if real else camera(j["still"], j["seconds"], j["camera"], to, size)
            made[j["shape"]] = to
        if not moving:
            still_only.append(t["shot"])
        out.append({**t, "line": x["line"], "file": _rel(made[editions.TALL]), "sha256": core.sha(made[editions.TALL]), "wide": _rel(made[editions.WIDE])})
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
    p, moved, k = output(db, f["id"], "plan", r), output(db, f["id"], "motion", r), look(f)
    tl, tags = moved["timeline"], [editions.AI] * bool(k.get("realistic")) + [editions.TRIAL] * bool(moved["camera_only"])
    lines, _, end = times(output(db, f["id"], "voice", r)["lines"], p["shots"])
    energy = [[0, p["energy"][0]]] + [[x["start"], max(.1, min(1, e))] for x, e in zip(lines, p["energy"])] + [[end, .2]]
    music = compose(end, _made("music", "x").parent, energy, seed=f["id"], tempo=k.get("tempo", 84))
    effects = [(_sound(q["name"]), t["t0"] + (t["t1"] - t["t0"]) * max(0, min(.95, q["at"])), -13 if q["name"] in ("rain", "wind") else -9)
               for x, t in zip(p["shots"], tl) for q in x["sounds"]]
    track, sound, level = d / "track.wav", d / "sound.wav", d / "level.wav"
    mix.mix(track, end, [(DATA / x["file"], x["start"]) for x in lines if x["file"]], music, effects)
    ff.run("-i", track, "-i", checks.OUTRO, "-filter_complex", "[0:a]aresample=48000,aformat=channel_layouts=stereo[a];[1:a]aresample=48000,aformat=channel_layouts=stereo[b];[a][b]concat=n=2:v=0:a=1[s]",
           "-map", "[s]", "-c:a", "pcm_s24le", sound)
    ff.level(sound, level)
    pics, out = output(db, f["id"], "pictures", r)["shots"], {}
    for shape, name, key in ((editions.TALL, "", "file"), (editions.WIDE, "_wide", "wide")):
        clean, final = d / f"clean_r{r}{name}.mp4", d / f"film_r{r}_{f['language']}{name}.mp4"
        subs = subtitles.overlay(_words(lines, tl, pics, shape), end, d / f"subtitles{name}", shape=shape)
        _join([DATA / x[key] for x in tl], shape, subs, level, end, clean, final, tags)
        out.update({key: _rel(final), "clean" if key == "file" else "wide_clean": _rel(clean)})
    for q in (track, sound, level):
        q.unlink(missing_ok=True)
    return out


def _words(lines: list[dict], tl: list[dict], pics: list[dict], shape: str) -> list[dict]:
    """The words with their times in the film. They leave when the pictures of their line end, and stand at the top while a face is at the bottom."""
    out = []
    for x in lines:
        until = max((t["t1"] for t in tl if t["line"] == x["id"]), default=None)
        for w in x["words"]:
            a, b = x["start"] + w["start"], x["start"] + w["end"]
            on = max(range(len(tl)), key=lambda i: min(b, tl[i]["t1"]) - max(a, tl[i]["t0"]))
            out.append({**w, "start": a, "end": b, "until": until, "high": bool((pics[on].get("high") or {}).get(shape))})
    return out


def _join(shots: list[Path], shape: str, subs: Path, level: Path, end: float, clean: Path, final: Path, tags: list[str] = ()) -> None:
    """One edition: its shots, subtitles and outro, once without and once with the studio mark. The first shot is the first picture: no logo before it."""
    n = len(shots)
    a, b = clean.with_suffix(".part.mp4"), final.with_suffix(".part.mp4")
    more = [q for t in tags for q in ("-i", editions.label(shape, _made("brand", f"label_{_key(t, shape)}.png"), t))]
    tag = "".join(f"[t{i}];[t{i}][{n + 4 + i}:v]overlay" for i in range(len(tags)))
    ff.run(*[q for x in shots for q in ("-i", x)], "-i", editions.outro(shape, _made("brand", "x").parent), "-i", editions.MARK[shape], "-i", level, "-i", subs, *more, "-filter_complex",
           "".join(f"[{i}:v]settb=1/{FPS},setpts=N[c{i}];" for i in range(n)) + "".join(f"[c{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0,fps={FPS}[v];"
           f"[v][{n + 3}:v]overlay=eof_action=pass{tag},format=yuv420p,setsar=1[s];[{n}:v]format=yuv420p,setsar=1,fps={FPS}[o];[s][o]concat=n=2:v=1:a=0,split[v1][x];"
           f"[x][{n + 1}:v]overlay=enable='lt(t,{end})',format=yuv420p[v2]",
           "-map", "[v1]", *X264, a, "-map", "[v2]", "-map", f"{n + 2}:a", *X264, "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", b)
    a.replace(clean)
    b.replace(final)


def agent(db, f: dict, s: dict) -> claude.Reply:
    return plan(db, f, s)


def work(db, f: dict, s: dict) -> dict:
    from luxe.runner import output
    if s["name"] == "checks":
        e, v = output(db, f["id"], "edit", s["round"]), output(db, f["id"], "voice", s["round"])
        p, first = output(db, f["id"], "plan", s["round"]), scenes(script_of(db, f))[0]
        cache, still, most = _made("brand", "x").parent, output(db, f["id"], "motion", s["round"])["camera_only"], length(db, f)
        soft = [x["shot"] for x in output(db, f["id"], "pictures", s["round"])["shots"] if x.get("wide_whole")]
        logo = min(checks.difference(ff.frame(DATA / e["file"], t), ff.frame(checks.OUTRO, 1.5)) for t in (0, 1))
        return {"checks": [*editions.check(DATA / e["file"], DATA / e["clean"], editions.TALL, cache, most),
                           *editions.check(DATA / e["wide"], DATA / e["wide_clean"], editions.WIDE, cache, most),
                           # the owner's rule: a camera that moves over a picture is a trial, never a finished film
                           {"check": "properly animated", "ok": not still, "value": "every shot" if not still else f"trial only: in shot {', '.join(map(str, still))} nothing moves but the camera"},
                           {"check": "wide film: every picture is wide", "ok": not soft, "value": "every shot" if not soft else f"shot {', '.join(map(str, soft))} is a tall picture with soft sides"},
                           {"check": "starts with the hook", "ok": p["shots"][0]["line"] == first["id"] and logo > 6, "value": f"line {first['id']}, no logo before it"},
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
    say += [f"{n} is shown without: {', '.join(q)}. The picture model cannot keep it in one place." for n, q in (rows["looks"].get("left_out") or {}).items()]
    if whole := [str(x["shot"]) for x in rows["pictures"]["shots"] if x.get("wide_whole")]:
        say.append(f"In the wide film, shot {', '.join(whole)} shows the tall picture with soft sides, because no wide picture came out right.")
    if n := len(rows["motion"]["camera_only"]):
        say.append(f"This is a trial, not a finished film: in {n} of {len(tl)} shots only the camera moves. It carries the word TRIAL and cannot be approved.")
    core.final_ready(c, f["id"], DATA / rows["edit"]["file"], rows["checks"]["checks"], {"timeline": tl, "editions": {editions.TALL: rows["edit"]["file"], editions.WIDE: rows["edit"]["wide"]}}, " ".join(x.strip() for x in say))
