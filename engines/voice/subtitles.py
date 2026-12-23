"""Moving subtitles: two to four words at a time, the spoken word highlighted, on a clear 1080x1920 layer.

    overlay(words, seconds, out, script="roman")   words as speak() gives them, with times of the whole film
Everything stays inside SAFE: the lower fifth belongs to the app buttons. `words` may carry "show" to force a spelling.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
W, H, FPS = 1080, 1920, 30
SAFE = (100, 260, 980, 1536)      # left, top, right, bottom
MIDDLE_Y = 1330
WHITE, GOLD, DARK = (255, 255, 255, 255), (255, 206, 84, 255), (14, 20, 20, 235)
FONT = HERE / "fonts" / "BalooTammudu2.ttf"


def groups(words: list[dict], most: int = 4, letters: int = 24) -> list[list[dict]]:
    """Breaks at a stop, a long pause, four words or a full line. A single left over word joins its neighbour if it can."""
    out: list[list[dict]] = []
    for w in words:
        g = out[-1] if out else None
        full = g and (len(g) >= most or sum(len(x["show"]) + 1 for x in g) + len(w["show"]) > letters)
        stop = g and (re.search(r"[.?!।]$", g[-1]["show"]) or w["start"] - g[-1]["end"] > .6
                      or (len(g) >= 2 and g[-1]["show"][-1:] in ",;:"))
        if not g or full or stop:
            out.append([w])
        else:
            g.append(w)
    for i in range(len(out) - 1, 0, -1):
        a, b = out[i - 1], out[i]
        if len(b) == 1 and len(a) >= 3 and not re.search(r"[.?!।]$", a[-1]["show"]) and b[0]["start"] - a[-1]["end"] <= .6:
            b.insert(0, a.pop())
    return out


def _font(size):
    from PIL import ImageFont, features
    engine = ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
    f = ImageFont.truetype(str(FONT), size, layout_engine=engine)
    f.set_variation_by_axes([800])
    return f


def draw(g: list[dict], on: int | None):
    """One picture of a group with word `on` highlighted. Gives the image and the box it fills."""
    from PIL import Image, ImageDraw, features
    if any("\u0c00" <= c <= "\u0c7f" for w in g for c in w["show"]) and not features.check("raqm"):
        raise RuntimeError("Telugu script needs FriBidi: run engines/voice/build_tools.sh")
    room, size = SAFE[2] - SAFE[0] - 40, 84
    while True:
        f = _font(size); space = f.getlength(" ") + size * .12
        rows = [list(range(len(g)))]
        wide = lambda r: sum(f.getlength(g[i]["show"]) for i in r) + space * (len(r) - 1)
        if wide(rows[0]) > room and len(g) > 1:
            cut = min(range(1, len(g)), key=lambda k: max(wide(range(k)), wide(range(k, len(g)))))
            rows = [list(range(cut)), list(range(cut, len(g)))]
        if max(map(wide, rows)) <= room or size <= 40:
            break
        size -= 4
    img = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(img); step = round(size * 1.22)
    for k, r in enumerate(rows):
        x, y = (W - wide(r)) / 2, MIDDLE_Y + (k - (len(rows) - 1) / 2) * step
        for i in r:
            d.text((x, y), g[i]["show"], font=f, anchor="lm", fill=GOLD if i == on else WHITE, stroke_width=round(size * .09), stroke_fill=DARK)
            x += f.getlength(g[i]["show"]) + space
    return img, img.getbbox()


def states(words: list[dict], seconds: float) -> list[tuple[float, list | None, int | None]]:
    """(from this time, group, highlighted word). A group stays until the next begins or for half a second."""
    out, gs = [(0.0, None, None)], groups(words)
    for n, g in enumerate(gs):
        for i, w in enumerate(g):
            out.append((w["start"], g, i))
        nxt = gs[n + 1][0]["start"] if n + 1 < len(gs) else seconds
        if nxt - g[-1]["end"] > .5:
            out.append((g[-1]["end"] + .5, None, None))
    return out


def _render(job: dict) -> None:
    from PIL import Image
    st, total = states(job["words"], job["seconds"]), round(job["seconds"] * FPS)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "qtrle", "-pix_fmt", "argb", job["out"]], stdin=subprocess.PIPE)
    now, data, empty = None, b"", Image.new("RGBA", (W, H)).tobytes()
    k = 0
    for n in range(total):
        t = (n + .5) / FPS
        while k + 1 < len(st) and st[k + 1][0] <= t:
            k += 1
        if k != now:
            now, (_, g, i) = k, st[k]
            data = empty
            if g:
                img, box = draw(g, i)
                if box[0] < SAFE[0] or box[1] < SAFE[1] or box[2] > SAFE[2] or box[3] > SAFE[3]:
                    raise RuntimeError(f"subtitle leaves the safe area: {' '.join(w['show'] for w in g)}")
                data = img.tobytes()
        ff.stdin.write(data)
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg could not write the subtitles")


def overlay(words: list[dict], seconds: float, out: Path | str, script: str = "roman") -> Path:
    from spelling import roman
    if script not in ("roman", "telugu"):
        raise ValueError("script is roman or telugu")
    out = Path(out).resolve().with_suffix(".mov")
    ws = [{**w, "show": w.get("show") or (roman(w["text"]) if script == "roman" else w["text"])} for w in words]
    env = {**os.environ, "DYLD_FALLBACK_LIBRARY_PATH": str(ROOT / "data" / "models" / "lib")}
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as j:
        json.dump({"words": ws, "seconds": seconds, "out": str(out)}, j); j.flush()
        p = subprocess.run([ROOT / "data/models/venv-voice/bin/python", HERE / "subtitles.py", j.name], env=env, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError("subtitles: " + " ".join(p.stderr.splitlines()[-2:]))
    return out


if __name__ == "__main__":
    _render(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
