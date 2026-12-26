#!/usr/bin/env python3
"""Stills for a shot: reference pictures of the characters and the place, plus a description, become one picture.

    python pictures.py shots.json            make every picture listed (finished ones are reused)
    python pictures.py shots.json --sheet out.png   also lay them out in one contact sheet

shots.json: {"size": [576, 1024], "out": "data/looktest/house", "shots": [
    {"id": "dog_door", "who": ["dog"], "place": "yard", "text": "...", "seed": 7}, ...]}
"who" and "place" are names in cast.json; "cast": {"dog": {"pose": "run", "face": "happy"}} picks the crops of the sheet.
Shots with characters get three seeds, each compared with the sheet; if none is right the answer is "none good" (exit code 2). A place may also be another shot's id: that picture is then the reference.

FLUX.2 klein 4B (Apache 2.0) through mflux, on the Mac, $0. The same words, references, seed and size give the same
file, so a stopped run continues and one changed shot never touches the others. Python 3.11, no extra packages.
"""
import argparse
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data/cache/pictures"
VENV = ROOT / "data/models/image/venv/bin"
MODEL, STEPS, QUANT, RECIPE = "flux2-klein-4b", 4, 4, 1
GATE = 3                                  # raise it when the questions of the gate change
CAST = json.loads((Path(__file__).parent / "cast.json").read_text())


def digest(*parts):
    h = hashlib.sha256()
    for p in parts:
        b = p if isinstance(p, bytes) else json.dumps(p, sort_keys=True, ensure_ascii=False).encode()
        h.update(len(b).to_bytes(8, "big") + b)
    return h.hexdigest()[:24]


def whole(path):
    """A finished PNG, not one cut off by a crash."""
    try:
        with open(path, "rb") as f:
            head = f.read(8)
            f.seek(-12, 2)
            return head == b"\x89PNG\r\n\x1a\n" and b"IEND" in f.read()
    except OSError:
        return False


def reference(ref):
    """A path, or {"image": path, "crop": [x, y, w, h]}: cut out and enlarged once, then reused."""
    if isinstance(ref, (str, Path)):
        return ROOT / ref
    src = ROOT / ref["image"]
    x, y, w, h = ref.get("crop") or (0, 0, "iw", "ih")
    tall = int(ref.get("height", 768))
    out = CACHE / "refs" / f"{digest(src.read_bytes(), [x, y, w, h], tall)}.png"
    if not whole(out):
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(f".{os.getpid()}.tmp.png")
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), "-frames:v", "1", "-vf",
                        f"crop={w}:{h}:{x}:{y},scale=-16:{tall}:flags=lanczos", str(tmp)], check=True)
        os.replace(tmp, out)
    return out


def key_of(prompt, paths, seed, w, h):
    return digest([MODEL, STEPS, QUANT, RECIPE, prompt, int(seed), w, h], *[p.read_bytes() for p in paths])


def pictures(prompt, refs=(), seeds=(1,), size=(576, 1024), run=None):
    """Finished stills, one per seed. Only the ones never made before from these exact inputs are made, in one go."""
    paths = [reference(r) for r in refs]
    w, h = (int(v) // 16 * 16 for v in size)
    out = {s: CACHE / f"{key_of(prompt, paths, s, w, h)}.png" for s in seeds}
    if all(whole(p) for p in out.values()):
        return list(out.values())
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE / f"{digest([str(p) for p in out.values()])}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)               # two callers asking for the same pictures make them once
        todo = [s for s, p in out.items() if not whole(p)]
        if todo:
            with tempfile.TemporaryDirectory(dir=CACHE, prefix="making-") as d:
                t0 = time.time()
                took = (run or _flux)(prompt, paths, todo, w, h, Path(d))
                each = round((took or time.time() - t0) / len(todo), 1)
                for s in todo:                         # every good one is kept, even if a later one is missing
                    tmp = Path(d) / f"{s}.png"
                    if not whole(tmp):
                        raise RuntimeError(f"no picture was made for seed {s}: {prompt[:80]}")
                    info = dict(prompt=prompt, refs=[str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p) for p in paths], seed=int(s),
                                size=[w, h], model=MODEL, steps=STEPS, quantize=QUANT, seconds=each, cost_usd=0)
                    side = Path(d) / f"{s}.json"
                    side.write_text(json.dumps(info, ensure_ascii=False, indent=1))
                    os.replace(side, out[s].with_suffix(".json"))
                    os.replace(tmp, out[s])
    return list(out.values())


def picture(prompt, refs=(), seed=1, size=(576, 1024), run=None):
    return pictures(prompt, refs, (seed,), size, run)[0]


class Broken(RuntimeError):
    """The picture maker stopped. passing: it was killed from outside, mostly because the memory was full, so it can work later."""
    technical = True

    def __init__(self, text, code):
        super().__init__(text)
        self.passing = code < 0 or code in (137, 143)


def _flux(prompt, paths, seeds, w, h, folder):
    tool = "mflux-generate-flux2-edit" if paths else "mflux-generate-flux2"
    cmd = [str(ROOT / "scripts/heavy.sh"), "/usr/bin/time", "-l", str(VENV / tool), "--model", MODEL, "--quantize", str(QUANT), "--low-ram", "--steps", str(STEPS),
           "--seed", *map(str, seeds), "--width", str(w), "--height", str(h), "--prompt", prompt, "--output", str(folder / "p.png")]
    if paths:
        cmd += ["--image-paths", *map(str, paths)]
    env = {**os.environ, "HF_HOME": str(ROOT / "data/models/image/hf"), "HF_HUB_OFFLINE": "1"}
    r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if r.returncode:
        raise Broken(f"picture maker stopped with code {r.returncode}:\n{r.stderr[-1500:]}", r.returncode)
    for s in seeds:
        made = folder / (f"p_seed_{s}.png" if len(seeds) > 1 else "p.png")
        if made.exists():
            os.replace(made, folder / f"{s}.png")
    used = {k: float(l.split()[0]) for l in r.stderr.splitlines() for k in (" real", "peak memory footprint") if k in l and l.split()}
    print(f"  {len(seeds)} pictures in {used.get(' real', 0):.0f} s, peak {used.get('peak memory footprint', 0) / 2**30:.1f} GB", flush=True)
    return used.get(" real")


# ---------- the gate: a picture passes only when it was compared with the sheet and is right ----------
def _verdict_shape(n, who):
    parts = sorted({q for w in who for q in CAST["characters"][w]["counts"]})
    return {"type": "object", "additionalProperties": False, "required": ["pictures"], "properties": {"pictures": {
        "type": "array", "minItems": n, "maxItems": n, "items": {"type": "object", "additionalProperties": False,
            "required": ["number", "characters", "only_these", "bodies_right", "same_cartoon_style", "shows_the_shot", "score", "faults", "fix"],
            "properties": {
                "number": {"type": "integer"},
                "characters": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["name", "counts", "checks"], "properties": {
                    "counts": {"type": "object", "additionalProperties": False, "required": parts, "properties": {q: {"type": "integer", "minimum": 0} for q in parts}},
                    "name": {"type": "string", "enum": who},
                    "checks": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["what", "result"], "properties": {
                        "what": {"type": "string"}, "result": {"type": "string", "enum": ["yes", "no", "not visible"]}}}}}}},
                "only_these": {"type": "boolean"}, "bodies_right": {"type": "boolean"}, "same_cartoon_style": {"type": "boolean"},
                "shows_the_shot": {"type": "boolean"}, "score": {"type": "integer", "minimum": 0, "maximum": 10}, "faults": {"type": "string"}, "fix": {"type": "string"}}}}}}


def judge(files, shot, ask=None):
    """Compare candidates with the owner's sheet. Returns one verdict per file, with 'passed' worked out here, not by the judge."""
    who = shot["who"]
    seen = [(name, reference(r)) for name in who for r in CAST["characters"][name].get("judge") or sheet_refs(name, shot)]
    seen += [("the drawing for this very shot", reference(r)) for r in shot.get("refs", []) if not isinstance(r, str) or (ROOT / r).exists()]
    key = digest(["gate", GATE, shot["text"], who, {n: CAST["characters"][n]["must"] for n in who}, {n: CAST["characters"][n]["counts"] for n in who}], *[Path(f).read_bytes() for f in files], *[p.read_bytes() for _, p in seen])
    saved = CACHE / "gate" / f"{key}.json"
    if saved.exists():
        return json.loads(saved.read_text())
    lists = "\n".join(f"{n}:\n" + "\n".join(f"  {i + 1}. {m}" for i, m in enumerate(CAST["characters"][n]["must"])) for n in who)
    prompt = ("You check pictures for an animated film. First open every file below with the Read tool. Look closely; do not guess and do not be kind.\n\n"
              "The approved design (from the owner's sheet):\n" + "\n".join(f"- {n}: {p}" for n, p in seen)
              + "\n\nCandidates:\n" + "\n".join(f"- picture {i + 1}: {f}" for i, f in enumerate(files))
              + f"\n\nWhat the shot should show: {shot['text']}\n\nFor every candidate and every character, answer each of these points, in this order, with yes, no or not visible:\n{lists}\n\n"
              "counts: before anything else, for each character go over the picture and count every tail, leg, ear, horn, eye and hand you can really see that belongs to it. "
              "Follow every tail and leg to where it joins the body. Two tail ends that do not join in one line are two tails. Count what is there, not what should be there.\n"
              "only_these: exactly the named characters are there, each once, and no other animal or person.\n"
              "bodies_right: count the legs, tails, ears, horns and paws you can see; nothing extra, missing, melted or joined wrongly.\n"
              "same_cartoon_style: eyes, face and muzzle have the same cartoon design as the sheet; false if it became a realistic animal or a different design.\n"
              "shows_the_shot: the action, feeling and place are right.\nscore: 10 is a perfect match with the sheet. faults: one short plain sentence, or 'none'.\n"
              "fix: one or two short instructions to a painter that would correct this picture: say what must be seen and where in the picture, "
              "for example 'the ear on the right side of the picture is folded over in the middle and its tip hangs down'. Empty if nothing is wrong.")
    if ask is None:
        sys.path.insert(0, str(ROOT))
        from luxe import claude
        r = claude.run(prompt, schema=_verdict_shape(len(files), who), tools="Read", cwd=str(ROOT), timeout=900)
        if not r.ok:
            raise NotChecked(f"the pictures could not be checked{' (Claude limit reached)' if r.limited else ''}: {r.error[:200]}")
        data, tokens = r.data, r.tokens
    else:
        data, tokens = ask(prompt), 0
    by = {v["number"]: v for v in data["pictures"]}
    out = []
    for i, f in enumerate(files):
        v = by.get(i + 1)
        if v is None:
            raise NotChecked(f"picture {i + 1} got no verdict")
        out.append({**v, "file": str(f), "passed": passed(v, who), "tokens": tokens})
    saved.parent.mkdir(parents=True, exist_ok=True)
    tmp = saved.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    os.replace(tmp, saved)
    return out


class NotChecked(RuntimeError):
    """No verdict is never a pass."""


def passed(v, who):
    found = {c["name"]: c["checks"] for c in v["characters"]}
    counts = {c["name"]: c.get("counts") or {} for c in v["characters"]}
    full = all(n in found and len(found[n]) >= len(CAST["characters"][n]["must"]) and any(c["result"] == "yes" for c in found[n])
               and all(c["result"] != "no" for c in found[n]) for n in who)
    # the numbers decide here: one part too many fails, whatever the judge says about the rest
    whole_body = all(n in found and all(counts[n].get(q, 99) <= most for q, most in CAST["characters"][n]["counts"].items()) for n in who)
    return bool(full and whole_body and v["only_these"] and v["bodies_right"] and v["same_cartoon_style"] and v["shows_the_shot"] and v["score"] >= 7)


def sheet_refs(name, shot):
    """The crops for this shot: the body in the nearest pose and the face with the nearest feeling."""
    c = CAST["characters"][name]
    if name in shot.get("stand_in", {}):               # another view of the character fits this shot better
        return list(shot["stand_in"][name])
    if "sheet" not in c:
        return list(c["refs"])
    pose, feeling = {**{"pose": "quarter"}, **shot.get("cast", {}).get(name, {})}.get("pose"), shot.get("cast", {}).get(name, {}).get("face")
    out = [{"image": c["sheet"], "crop": c["body"][pose], "height": 512}]
    if feeling:
        out.append({"image": c["sheet"], "crop": c["face"][feeling], "height": 384})
    return out


def look(name, shot):
    return shot.get("look", {}).get(name) or CAST["characters"][name]["look"]


def best(shot, made=None, run=None, ask=None):
    """Make the seeds, check them, return (file or None, verdicts). None means: none good."""
    if shot.get("stand_in"):                           # a shot of this job may stand in for the character
        known = made or {}
        shot = {**shot, "stand_in": {n: [str(known[r]) if isinstance(r, str) and r in known else r for r in rs] for n, rs in shot["stand_in"].items()}}
    text, refs = compose(shot, made)
    first = shot.get("seed", 1)
    files = pictures(text, refs, shot.get("seeds") or [first, first + 100, first + 200], shot.get("size", (576, 1024)), run)
    v = judge(files, shot, ask)
    if not any(x["passed"] for x in v) and shot.get("repair", True):
        # nearly right is worth one correction: the best picture is painted over with the fault named
        near = max(v, key=lambda x: x["score"])
        if near["score"] >= 5 and near.get("fix"):
            words, crops = [], []
            if shot.get("refs_first"):             # a repair must keep the view of the drawing too
                crops = [r for r in shot.get("refs", []) if not isinstance(r, str)][:1]
                words = ["Image 2 is the drawing that sets the view and the pose."] if crops else []
            for name in shot["who"]:
                pics = sheet_refs(name, shot)[-1:]
                crops += pics
                words.append(f"Image {1 + len(crops)} shows the right design of the {CAST['characters'][name]['label']}: {look(name, shot)}.")
            fix = f"Correct image 1. {near['fix'].strip().rstrip('.')}. Everything else in image 1 stays exactly the same: same place, same pose, same light, same camera. " + " ".join(words)
            again = pictures(fix, [near["file"], *crops], [first, first + 100], shot.get("size", (576, 1024)), run)
            v = v + [{**x, "number": len(v) + i + 1, "repaired": True} for i, x in enumerate(judge(again, shot, ask))]
    good = [x for x in v if x["passed"]]
    return (max(good, key=lambda x: x["score"])["file"] if good else None), v


def compose(shot, made=None):
    """Words and references for one shot. References keep a fixed order: characters first, then the place."""
    made = made or {}
    refs, words = [], []
    drawn = [made[r] if isinstance(r, str) and r in made else r for r in shot.get("refs", [])]
    if shot.get("refs_first"):                         # the drawing leads when it sets the view
        refs += drawn
    n = len(refs)
    for name in shot.get("who", []):
        c = CAST["characters"][name]
        pics = sheet_refs(name, shot)
        refs += pics
        n += len(pics)
        tag = f"image {n}" if len(pics) == 1 else f"images {n - len(pics) + 1} to {n}"
        words.append(f"The {c['label']} from {tag}: {look(name, shot)}.")
    if place := shot.get("place"):
        n += 1
        # smaller references are much faster and need less memory; the picture itself stays full size
        refs.append({"image": str(made[place]) if place in made else CAST["places"][place]["ref"], "height": 768})
        words.append(f"The place is the same as in image {n}, {CAST['places'].get(place, {}).get('look', 'same buildings, same colours')}.")
    if not shot.get("refs_first"):
        refs += [str(d) if isinstance(d, Path) else d for d in drawn]
    text = " ".join([shot["text"].strip(), *words, shot.get("style", CAST["style"])])
    return text, refs


def sheet(items, out, cols=4, tall=640):
    """One picture with everything on it, in order, for a quick look."""
    items = list(items) + [None] * (-len(items) % cols if len(items) > cols else 0)
    rows = [items[i:i + cols] for i in range(0, len(items), cols)]
    args, parts = [], []
    for i, p in enumerate(items):
        args += ["-i", str(p)] if p else ["-f", "lavfi", "-i", "color=white:s=576x1024:d=1"]
        parts.append(f"[{i}]scale=-2:{tall},pad=iw+8:ih+8:4:4:white[p{i}]")
    k = 0
    for r, row in enumerate(rows):
        ins = "".join(f"[p{k + j}]" for j in range(len(row)))
        parts.append(f"{ins}hstack={len(row)}[r{r}]" if len(row) > 1 else f"{ins}null[r{r}]")
        k += len(row)
    if len(rows) > 1:
        parts.append("".join(f"[r{r}]" for r in range(len(rows))) + f"vstack={len(rows)}[out]")
    else:
        parts.append("[r0]null[out]")
    tmp = Path(out).with_suffix(".tmp.png")
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *args, "-filter_complex", ";".join(parts), "-map", "[out]", "-frames:v", "1", str(tmp)], check=True)
    os.replace(tmp, out)


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("shots")
    a.add_argument("--only", nargs="*")
    a.add_argument("--no-gate", action="store_true", help="one seed, not checked: for places and tries only")
    a.add_argument("--sheet")
    a.add_argument("--cols", type=int, default=4)
    a = a.parse_args(argv)
    job = json.loads(Path(a.shots).read_text())
    folder = ROOT / job["out"]
    folder.mkdir(parents=True, exist_ok=True)
    made, none_good = {}, []
    for s in job["shots"]:
        needed = not a.only or s["id"] in a.only
        if not needed and not (folder / f"{s['id']}.png").exists():
            continue
        if not needed:
            made[s["id"]] = folder / f"{s['id']}.png"
            continue
        s.setdefault("size", job.get("size", (576, 1024)))
        print(s["id"], flush=True)
        if s.get("who") and not a.no_gate:
            p, verdicts = best(s, made)
            for v in verdicts:
                print(f"  seed picture {v['number']}: {'pass' if v['passed'] else 'no'} {v['score']}/10  {v['faults']}", flush=True)
            (folder / f"{s['id']}.gate.json").write_text(json.dumps(verdicts, ensure_ascii=False, indent=1))
            if p is None:
                none_good.append(s["id"])
                (folder / f"{s['id']}.png").unlink(missing_ok=True)      # an older picture must not look like the answer
                print("  NONE GOOD", flush=True)
                continue
        else:
            text, refs = compose(s, made)
            p = picture(text, refs, s.get("seed", 1), s["size"])
        tmp = folder / f".{s['id']}.tmp"
        shutil.copyfile(p, tmp)
        os.replace(tmp, folder / f"{s['id']}.png")
        made[s["id"]] = folder / f"{s['id']}.png"
    if a.sheet:
        sheet([made[s["id"]] for s in job["shots"] if s["id"] in made], ROOT / a.sheet, a.cols)
    if none_good:
        print("none good:", ", ".join(none_good))
    return 2 if none_good else 0


if __name__ == "__main__":
    sys.exit(main())
