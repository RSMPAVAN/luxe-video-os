"""Voice lines for a film. Needs only the standard library and PyYAML; the models run in their own environment.

One voice:      speak([{"id": "l1", "text": "..."}], "te_story_tiny", out_dir)
Many people:    speak([{"id": "l1", "who": "narrator", "text": "..."},
                       {"id": "l2", "who": "king", "text": "...", "delivery": "angry"}],
                      {"narrator": "te_story_original", "king": {"voice": "te_char_king", "size": 0.95}}, out_dir)
Gives back:     [{"id", "who", "voice", "file", "seconds", "words": [{"text", "start", "end"}], "match", "made", "notes"}]

- Voices are locked: out_dir/cast.json remembers who has which voice, and a different one is refused. Delete that
  person from cast.json to recast. Two people in one film cannot sound the same.
- `match` is 0 to 1: how well the sound fits the text. A line below 0.6 should be listened to first.
- Gemini voices (gem_*) act: a line may carry "feeling", the words of the script, and they go to Google with the style. A line is
  asked for whole, once, and kept in `raw`. When the free plan has no room, gemini.Busy says how long to wait; lines already
  made stay. The same voice speaks English with {"voice": "gem_dog", "lang": "en"}.
- ElevenLabs voices (el_*) cost money. `book` is called with the number of letters before each request, and it refuses by raising.
  Without it nothing is asked. The delivery becomes a tag such as [whispers].
- `delivery` is one of DELIVERY, or its own numbers {"pace", "size", "lively", "gain"}. The free models do not act. They can
  be faster, slower, higher, deeper, louder, softer, and on some engines more or less lively. They cannot cry, laugh,
  whisper or shout. `notes` says when a voice could not follow a part of the delivery.
- Each file is named by a hash of everything that shapes it, so nothing is made twice.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import yaml

import elevenlabs
import gemini

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PYTHON = ROOT / "data" / "models" / "venv-voice" / "bin" / "python"
MAKER = 1            # raise this when models.py or align.py change the sound, so old files are not reused
DELIVERY = {
    "normal": {}, "calm": {"pace": .94, "lively": .85}, "excited": {"pace": 1.1, "size": 1.03, "lively": 1.4, "gain": 1},
    "sad": {"pace": .86, "size": .98, "lively": .6, "gain": -2}, "angry": {"pace": 1.07, "size": .98, "lively": 1.35, "gain": 2},
    "urgent": {"pace": 1.16, "lively": 1.15, "gain": 1}, "proud": {"pace": .92, "size": .97, "lively": 1.2, "gain": 1},
    "secret": {"pace": .92, "lively": .6, "gain": -4}, "funny": {"pace": 1.05, "lively": 1.5}}
LOUDNESS = -18.0     # of each dry voice line; mix() sets the loudness of the film


class Broken(RuntimeError):
    """The voice job stopped. passing: it was killed from outside, so the same job can work later."""
    technical = True

    def __init__(self, text: str, code: int):
        super().__init__(text)
        self.passing = code < 0 or code in (137, 143)


def voices() -> dict:
    return yaml.safe_load((HERE / "voices.yaml").read_text(encoding="utf-8"))


def pronunciation(lang: str) -> list[dict]:
    f = ROOT / "config" / "pronunciation.yaml"
    return (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get(lang) or [] if f.exists() else []


def say(word: str, rules: list[dict]) -> str:
    """The spoken form of one written word. A rule also covers the word with an ending, as Telugu joins endings to names."""
    lead, core = re.match(r"^([\"'(\[“‘]*)(.*)$", word, re.S).groups()
    for r in sorted(rules, key=lambda r: -len(r["write"])):
        w = r["write"]
        if core.lower().startswith(w.lower()):
            rest = core[len(w):]
            if not r.get("endings", True) and re.match(r"[^\W_]", rest):
                continue
            return lead + r["say"] + rest
    return word


def person(choice: str | dict, all_: dict) -> tuple[str, dict]:
    """A voice from voices.yaml, or that voice made a little bigger, smaller, faster or slower."""
    c = {"voice": choice} if isinstance(choice, str) else dict(choice)
    name = c.pop("voice")
    if name not in all_:
        raise ValueError(f"no voice called {name}; choose from {', '.join(all_)}")
    v = dict(all_[name])
    if v["engine"] in ("gemini", "elevenlabs"):            # the owner chose these voices as they are: never bent, only the language may change
        if set(c) - {"size", "lang"} or c.get("lang", "te") not in (gemini.WAY if v["engine"] == "gemini" else elevenlabs.LANGS):
            raise ValueError("this voice can only change its language")
        return name, {**v, "lang": c.get("lang", v["lang"])}
    for k, x in c.items():
        if k not in ("size", "pitch", "pace", "lively"):
            raise ValueError(f"a voice can change size, pitch, pace and lively, not {k}")
        v[k] = round(v.get(k, 1) * x, 4)
    return name, v


def act(v: dict, delivery: str | dict | None, feeling: str = "") -> tuple[dict, float, list[str]]:
    d = delivery or "normal"
    tag = elevenlabs.TAGS.get(d, "") if isinstance(d, str) else ""
    if isinstance(d, str):
        if d not in DELIVERY:
            raise ValueError(f"no delivery called {d}; choose from {', '.join(DELIVERY)}")
        d = DELIVERY[d]
    if set(d) - {"pace", "size", "lively", "gain"}:
        raise ValueError("a delivery can set pace, size, lively and gain")
    v, notes = dict(v), []
    if v["engine"] == "gemini":                            # it acts from words, so numbers would only spoil it
        v["style"] = gemini.WAY[v["lang"]] + v["style"] + (f" In this line: {feeling.strip().rstrip('.')}." if feeling.strip() else "")
        return v, d.get("gain", 0), notes
    if v["engine"] == "elevenlabs":
        return {**v, "tag": tag}, d.get("gain", 0), notes
    for k in ("pace", "size", "lively"):
        if d.get(k, 1) != 1:
            v[k] = round(v.get(k, 1) * d[k], 4)
    if d.get("lively", 1) != 1 and v["engine"] not in ("bhava", "kokoro"):
        notes.append("this voice cannot change how much its tune moves")
    if d.get("pace", 1) != 1 and v["engine"] == "spanda":
        notes.append("this voice has one pace")
    return v, d.get("gain", 0), notes


def shape(v: dict) -> dict:
    return {k: v[k] for k in sorted(v) if k not in ("role", "licence", "credit")}


def lock(cast: dict, out: Path, all_: dict) -> dict:
    f = out / "cast.json"
    known = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    people = {who: person(c, all_) for who, c in cast.items()}
    for who, (name, v) in people.items():
        now = {"voice": name, "shape": shape(v)}
        if known.setdefault(who, now) != now:
            raise ValueError(f"{who} already has a locked voice in this film ({known[who]['voice']})")
    seen = {}
    for who, k in known.items():
        same = seen.setdefault(json.dumps(k["shape"], sort_keys=True), who)
        if same != who:
            raise ValueError(f"{who} and {same} would have the same voice")
    f.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
    return people


def _key(spoken: str, said: list[str], v: dict, lufs: float) -> str:
    return hashlib.sha256(json.dumps([MAKER, lufs, spoken, said, shape(v)], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:20]


def ask(spoken: str, v: dict, raw: Path, book=None) -> Path:
    """The sound of one line from the network. Asked once: the same words with the same style are never asked, or paid, again."""
    if paid := v["engine"] == "elevenlabs":
        text = v["tag"] + spoken
        f = raw / f"{hashlib.sha256(json.dumps([elevenlabs.MODEL, v['voice'], text], ensure_ascii=False).encode()).hexdigest()[:24]}.mp3"
    else:
        f = raw / f"{hashlib.sha256(json.dumps([gemini.MODEL, v['voice'], v['style'], spoken], ensure_ascii=False).encode()).hexdigest()[:24]}.wav"
    if not f.exists():
        if paid:
            key = elevenlabs.key()
            if book is None:
                raise elevenlabs.Refused("ElevenLabs costs money, and nobody books this line")
            raw.mkdir(parents=True, exist_ok=True)
            paid_for = f.with_suffix(".booked")              # booked, but the sound did not arrive: the next try does not book it again
            if not paid_for.exists():
                book(len(text))
                paid_for.touch()
            wav = elevenlabs.speak(key, text, v["voice"])
        else:
            wav = gemini.speak(gemini.key(), spoken, v["voice"], v["style"], tries=1)
        raw.mkdir(parents=True, exist_ok=True)
        t = f.with_suffix(f".{os.getpid()}.part")
        t.write_bytes(wav)
        os.replace(t, f)
        f.with_suffix(".booked").unlink(missing_ok=True)
    return f


def speak(lines: list, voice: str | dict, out_dir: Path | str, raw: Path | str | None = None, book=None) -> list[dict]:
    out, all_ = Path(out_dir).resolve(), voices()
    out.mkdir(parents=True, exist_ok=True)
    one = isinstance(voice, str)
    people = {None: person(voice, all_)} if one else lock(voice, out, all_)
    raw = Path(raw or Path(os.environ.get("LUXE_DATA", ROOT / "data")) / "cache" / "gemini").resolve()
    rules, plan, todo = {}, [], {}
    for i, ln in enumerate(lines):
        ln = {"text": ln} if isinstance(ln, str) else ln
        id_, words, who = ln.get("id", i + 1), ln["text"].split(), None if one else ln.get("who")
        if not words:
            raise ValueError(f"line {id_} has no words")
        if who not in people:
            raise ValueError(f"line {id_}: {who or 'nobody'} has no voice in this film")
        name, v = people[who]
        v, gain, notes = act(v, ln.get("delivery"), ln.get("feeling") or "")
        said = [say(w, rules.setdefault(v["lang"], pronunciation(v["lang"]))) for w in words]
        lufs, spoken = LOUDNESS + gain, " ".join(said)
        f = out / f"{_key(spoken, said, v, lufs)}.wav"
        made = not (f.exists() and Path(f"{f}.json").exists())
        if made:
            todo[f] = {"file": str(f), "voice": v, "lufs": lufs, "spoken": spoken, "said": said, "words": words}
        plan.append(({"id": id_, "who": ln.get("who"), "voice": name, "file": str(f), "made": made, "notes": notes}, words))
    if todo:
        if not PYTHON.exists():
            raise RuntimeError("the voice models are not installed: run engines/voice/setup.sh")
        for t in todo.values():                            # before the heavy job, so waiting for the network never blocks the Mac
            if t["voice"]["engine"] in ("gemini", "elevenlabs"):
                t["raw"] = str(ask(t["spoken"], t["voice"], raw, book))
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as job:
            json.dump({"lines": list(todo.values())}, job, ensure_ascii=False); job.flush()
            p = subprocess.run([ROOT / "scripts" / "heavy.sh", PYTHON, HERE / "worker.py", job.name], capture_output=True, text=True)
        if p.returncode:
            raise Broken("voice: " + " ".join(p.stderr.splitlines()[-4:]), p.returncode)
    res = []
    for r, words in plan:
        d = json.loads(Path(f"{r['file']}.json").read_text(encoding="utf-8"))
        for w, t in zip(words, d["words"]):
            t["text"] = w
        res.append({**r, **d})
    return res
