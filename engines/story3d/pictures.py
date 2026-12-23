#!/usr/bin/env python3
"""Stills for a shot: reference pictures of the characters and the place, plus a description, become one picture.

    python pictures.py shots.json            make every picture listed (finished ones are reused)
    python pictures.py shots.json --sheet out.png   also lay them out in one contact sheet

shots.json: {"size": [576, 1024], "out": "data/looktest/house", "shots": [
    {"id": "dog_door", "who": ["dog"], "place": "yard", "text": "...", "seed": 7}, ...]}
"who" and "place" are names in cast.json. A place may also be another shot's id: that picture is then the reference.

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
    x, y, w, h = ref["crop"]
    tall = int(ref.get("height", 768))
    out = CACHE / "refs" / f"{digest(src.read_bytes(), ref['crop'], tall)}.png"
    if not whole(out):
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(f".{os.getpid()}.tmp.png")
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), "-frames:v", "1", "-vf",
                        f"crop={w}:{h}:{x}:{y},scale=-16:{tall}:flags=lanczos", str(tmp)], check=True)
        os.replace(tmp, out)
    return out


def picture(prompt, refs=(), seed=1, size=(576, 1024), run=None):
    """Path of the finished still. Makes it only when these exact inputs were never made before."""
    paths = [reference(r) for r in refs]
    w, h = (int(v) // 16 * 16 for v in size)
    key = digest([MODEL, STEPS, QUANT, RECIPE, prompt, int(seed), w, h], *[p.read_bytes() for p in paths])
    out = CACHE / f"{key}.png"
    if whole(out):
        return out
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE / f"{key}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)               # two callers asking for the same picture make it once
        if whole(out):
            return out
        with tempfile.TemporaryDirectory(dir=CACHE, prefix="making-") as d:
            tmp = Path(d) / "picture.png"
            t0 = time.time()
            took = (run or _flux)(prompt, paths, int(seed), w, h, tmp)
            if not whole(tmp):
                raise RuntimeError(f"no picture was made for seed {seed}: {prompt[:80]}")
            info = dict(prompt=prompt, refs=[str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p) for p in paths], seed=int(seed),
                        size=[w, h], model=MODEL, steps=STEPS, quantize=QUANT, seconds=round(took or time.time() - t0, 1), cost_usd=0)
            side = Path(d) / "picture.json"
            side.write_text(json.dumps(info, ensure_ascii=False, indent=1))
            os.replace(side, out.with_suffix(".json"))
            os.replace(tmp, out)
    (CACHE / f"{key}.lock").unlink(missing_ok=True)
    return out


def _flux(prompt, paths, seed, w, h, out):
    tool = "mflux-generate-flux2-edit" if paths else "mflux-generate-flux2"
    cmd = [str(ROOT / "scripts/heavy.sh"), "/usr/bin/time", "-l", str(VENV / tool), "--model", MODEL, "--quantize", str(QUANT), "--low-ram", "--steps", str(STEPS),
           "--seed", str(seed), "--width", str(w), "--height", str(h), "--prompt", prompt, "--output", str(out)]
    if paths:
        cmd += ["--image-paths", *map(str, paths)]
    env = {**os.environ, "HF_HOME": str(ROOT / "data/models/image/hf"), "HF_HUB_OFFLINE": "1"}
    r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"picture maker stopped with code {r.returncode}:\n{r.stderr[-1500:]}")
    used = {k: float(l.split()[0]) for l in r.stderr.splitlines() for k in (" real", "peak memory footprint") if k in l and l.split()}
    print(f"  {used.get(' real', 0):.0f} s, peak {used.get('peak memory footprint', 0) / 2**30:.1f} GB", flush=True)
    return used.get(" real")


def compose(shot, made=None):
    """Words and references for one shot. References keep a fixed order: characters first, then the place."""
    made = made or {}
    refs, words = [], []
    n = 0
    for name in shot.get("who", []):
        c = CAST["characters"][name]
        pics = c["refs"][: shot.get("views", 1)]
        refs += pics
        n += len(pics)
        tag = f"image {n}" if len(pics) == 1 else f"images {n - len(pics) + 1} to {n}"
        words.append(f"The {c['label']} from {tag}: {c['look']}.")
    if place := shot.get("place"):
        n += 1
        refs.append(str(made[place]) if place in made else CAST["places"][place]["ref"])
        words.append(f"The place is the same as in image {n}, {CAST['places'].get(place, {}).get('look', 'same buildings, same colours')}.")
    for r in shot.get("refs", []):
        refs.append(str(made[r]) if isinstance(r, str) and r in made else r)
    text = " ".join([shot["text"].strip(), *words, shot.get("style", CAST["style"])])
    return text, refs


def sheet(items, out, cols=4, tall=640):
    """One picture with everything on it, in order, for a quick look."""
    rows = [items[i:i + cols] for i in range(0, len(items), cols)]
    args, parts = [], []
    for i, p in enumerate(items):
        args += ["-i", str(p)]
        parts.append(f"[{i}]scale=-2:{tall},pad=iw+8:ih+8:4:4:white[p{i}]")
    k = 0
    for r, row in enumerate(rows):
        ins = "".join(f"[p{k + j}]" for j in range(len(row)))
        parts.append(f"{ins}hstack={len(row)}[r{r}]" if len(row) > 1 else f"{ins}null[r{r}]")
        k += len(row)
    if any(len(r) != len(rows[0]) for r in rows):
        raise ValueError("a contact sheet needs full rows: give a number of pictures that fits the columns")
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
    a.add_argument("--sheet")
    a.add_argument("--cols", type=int, default=4)
    a = a.parse_args(argv)
    job = json.loads(Path(a.shots).read_text())
    folder = ROOT / job["out"]
    folder.mkdir(parents=True, exist_ok=True)
    made = {}
    for s in job["shots"]:
        needed = not a.only or s["id"] in a.only
        if not needed and not (folder / f"{s['id']}.png").exists():
            continue
        if not needed:
            made[s["id"]] = folder / f"{s['id']}.png"
            continue
        text, refs = compose(s, made)
        print(s["id"], flush=True)
        p = picture(text, refs, s.get("seed", 1), s.get("size", job.get("size", (576, 1024))))
        tmp = folder / f".{s['id']}.tmp"
        shutil.copyfile(p, tmp)
        os.replace(tmp, folder / f"{s['id']}.png")
        made[s["id"]] = folder / f"{s['id']}.png"
    if a.sheet:
        sheet([made[s["id"]] for s in job["shots"] if s["id"] in made], ROOT / a.sheet, a.cols)


if __name__ == "__main__":
    sys.exit(main())
