"""What must be true before the owner sees a film. Every value is measured from the finished file."""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageChops

from luxe import ff
from luxe.config import BRAND, LIMITS

OUTRO = BRAND / "LUXE_shorts_ending.mp4"
MARK = BRAND / "LUXE_watermark_vertical.png"


def _img(b: bytes, size=(270, 480)) -> Image.Image:
    return Image.frombytes("RGB", size, b)


def difference(a: bytes, b: bytes) -> float:
    h = ImageChops.difference(_img(a), _img(b)).convert("L").histogram()
    return sum(i * n for i, n in enumerate(h)) / sum(h)


def film(path: Path, *, clean: Path, size=(1080, 1920), fps=30) -> list[dict]:
    """clean: the same film before the corner mark was laid on, used to prove the mark is really there."""
    v, (lo, hi) = ff.info(path), LIMITS["film_seconds"]
    out = [{"check": n, "ok": bool(ok), "value": val} for n, ok, val in [
        ("length", lo <= v["seconds"] <= hi, f"{v['seconds']:.1f} s"),
        ("size and frame rate", (v["w"], v["h"], v["fps"]) == (*size, fps), f"{v['w']}x{v['h']} at {v['fps']:g}"),
        ("no missing frames", abs(v["frames"] - v["seconds"] * fps) <= 2, f"{v['frames']} frames")]]
    s = ff.run("-i", path, "-vf", "blackdetect=d=0.2:pix_th=0.03,freezedetect=n=0.0003:d=2.5", "-an", "-f", "null", "-")
    end = v["seconds"] - ff.info(OUTRO)["seconds"]
    black = [float(x) for x in re.findall(r"black_start:([\d.]+)", s)]
    freeze = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", s)]
    out += [{"check": "no black frames", "ok": not [x for x in black if x < end - .1], "value": len(black)},
            {"check": "no frozen picture", "ok": not [x for x in freeze if x < end - .1], "value": len(freeze)}]
    lufs, peak = ff.loudness(path) if v["sound"] else (-99, -99)
    out.append({"check": "loudness", "ok": abs(lufs - LIMITS["loudness_lufs"]) <= 1 and peak <= -.9, "value": f"{lufs:.1f} LUFS, peak {peak:.1f} dB"})
    d = max(difference(ff.frame(path, end + t), ff.frame(OUTRO, t)) for t in (.5, 1.0, 1.5))
    out.append({"check": "outro", "ok": d < 6, "value": f"difference {d:.1f}"})
    alpha = Image.open(MARK).convert("RGBA").resize((270, 480)).split()[3]
    seen = []
    for k in (.2, .5, .8):
        diff = ImageChops.difference(_img(ff.frame(path, end * k)), _img(ff.frame(clean, end * k))).convert("L")
        px, al = diff.tobytes(), alpha.tobytes()
        on = [p for p, q in zip(px, al) if q > 60]
        off = [p for p, q in zip(px, al) if q == 0]
        seen.append(sum(on) / max(1, len(on)) - sum(off) / max(1, len(off)))
    out.append({"check": "studio mark", "ok": min(seen) > 3, "value": f"visible by {min(seen):.0f}"})
    return out
