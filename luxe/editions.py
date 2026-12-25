"""The two shapes of every film: 9:16 for phones, 16:9 for YouTube. Each has its own pictures, camera, subtitles, outro and mark.

Neither is cut out of the other: for the wide film the place is painted on to the left and right of the tall picture, and where that fails the
tall one is shown whole."""
from __future__ import annotations

import os
import types
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from luxe import checks, core, ff
from luxe.config import BRAND, LIMITS

TALL, WIDE = "9:16", "16:9"
SIZE = {TALL: (1080, 1920), WIDE: (1920, 1080)}
PAINT = {TALL: (576, 1024), WIDE: (1024, 576)}
MARK = {TALL: checks.MARK, WIDE: BRAND / "LUXE_watermark_widescreen.png"}
# where subtitles stand, as parts of the height, two rows (engines/voice/subtitles.py): low is the normal place, high is used when a face is there
LOW, HIGH = {TALL: (.68, .80), WIDE: (.78, .93)}, {TALL: (.12, .23), WIDE: (.07, .22)}
AI_AT, TRIAL_AT = {TALL: (60, 456), WIDE: (56, 52)}, {TALL: (60, 514), WIDE: (56, 250)}
AI, TRIAL = "AI generated", "TRIAL: not animated yet"
STUDIO = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")


def _swap(part: Path, to: Path) -> Path:
    part.replace(to)
    return to


def outro(shape: str, cache: Path) -> Path:
    """The brand kit has the two second ending only tall, and its wide end screen lasts 15 seconds. So the middle of the tall one, with the
    whole mark in it, stands on a wide sheet of its own background."""
    if shape == TALL:
        return checks.OUTRO
    to = cache / f"outro_wide_{core.sha(checks.OUTRO)[:12]}.mp4"
    if to.exists():
        return to
    t = to.with_suffix(f".{os.getpid()}.mp4")
    ff.run("-i", checks.OUTRO, "-filter_complex", "[0:v]split[a][b];[a]crop=8:1080:0:420,scale=1920:1080,setsar=1[bg];[b]crop=1080:1080:0:420,setsar=1[m];[bg][m]overlay=420:0,format=yuv420p[v]",
           "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "medium", "-crf", "14", "-r", "30", "-c:a", "copy", t)
    return _swap(t, to)


def room(still: Path, to: Path) -> Path:
    """The tall picture in the middle of an empty grey wide one, for the painter to fill. Tried on real shots: soft copies at the sides
    were left as they were in four of six, green stayed green in half of them, grey was filled."""
    if not to.exists():
        w, h = PAINT[WIDE]
        with Image.open(still) as i:
            pic = i.convert("RGB").resize((round(h * i.width / i.height), h), Image.Resampling.LANCZOS)
        im = Image.new("RGB", (w, h), (128, 128, 128))
        im.paste(pic, ((w - pic.width) // 2, 0))
        t = to.with_suffix(f".{os.getpid()}.png")
        im.save(t)
        _swap(t, to)
    return to


def join(sides: Path, canvas: Path, to: Path, soft: int = 36) -> Path:
    """The painted sides with the checked tall picture laid back over the middle, its two edges blended. So no character can change or vanish."""
    w, h = PAINT[WIDE]
    with Image.open(sides) as a, Image.open(canvas) as b:
        a, b = a.convert("RGB").resize((w, h)), b.convert("RGB").resize((w, h))
        mid = round(h * SIZE[TALL][0] / SIZE[TALL][1])
        row = Image.new("L", (w, 1))
        row.putdata([max(0, min(255, 255 * (x - (w - mid) // 2) // soft, 255 * ((w - mid) // 2 + mid - 1 - x) // soft)) for x in range(w)])
        t = to.with_suffix(f".{os.getpid()}.png")
        Image.composite(b, a, row.resize((w, h))).save(t)
    _swap(t, to)
    return to


def unfilled(p: Path) -> bool:
    """True when a side is still the empty grey."""
    with Image.open(p) as i:
        im = i.convert("RGB").resize((256, 144), Image.Resampling.NEAREST)     # single points: an average would make any fine pattern look flat
    for x in (0, 176):
        side = im.crop((x, 0, x + 80, 144)).tobytes()
        flat = sum(all(abs(v - 128) <= 7 for v in side[n:n + 3]) for n in range(0, len(side), 3))
        if flat > .12 * len(side) / 3:
            return True
    return False


def whole(still: Path, to: Path) -> Path:
    """The tall picture on a wide screen with nothing cut off, over a soft copy of itself. The film then
    does not pass its checks: it may be looked at, but it is not finished."""
    if not to.exists():
        t = to.with_suffix(f".{os.getpid()}.png")
        ff.run("-i", still, "-filter_complex", "[0]split[a][b];[a]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,gblur=sigma=40[bg];"
               "[b]scale=-2:972:flags=lanczos[m];[bg][m]overlay=(W-w)/2:(H-h)/2", "-frames:v", 1, t)
        _swap(t, to)
    return to


def poster(src: Path, credit: str, shape: str, to: Path) -> Path:
    """An official poster or still of a movie, whole, over a soft copy of itself, with its credit under it. Clear of the app buttons and the subtitles."""
    if to.exists():
        return to
    if not credit.strip() or not credit.isascii():
        raise RuntimeError("A movie picture needs its credit line in English letters")
    (w, h), (top, bottom) = SIZE[shape], (.15, .60) if shape == TALL else (.09, .70)
    with Image.open(src) as i:
        pic = i.convert("RGB")
    k = max(w / pic.width, h / pic.height)
    ground = ImageOps.fit(pic, (w, h)) if k < 40 else Image.new("RGB", (w, h))
    ground = ImageEnhance.Brightness(ground.filter(ImageFilter.GaussianBlur(40))).enhance(.55)
    k = min(w * .8 / pic.width, h * (bottom - top) / pic.height)
    pic = pic.resize((round(pic.width * k), round(pic.height * k)), Image.Resampling.LANCZOS)
    y = round(h * (top + bottom) / 2 - pic.height / 2)
    ground.paste(pic, ((w - pic.width) // 2, y))
    g, size = ImageDraw.Draw(ground), 34
    while (f := _font(size)) and size > 18 and g.textlength(credit, font=f) > w * .66:
        size -= 2
    g.text((w / 2, y + pic.height + 34), credit, font=f, anchor="mm", fill="white", stroke_width=2, stroke_fill="black")
    t = to.with_suffix(f".{os.getpid()}.png")
    ground.save(t)
    return _swap(t, to)


def _font(size: int):
    return ImageFont.truetype(str(STUDIO), size) if STUDIO.exists() else ImageFont.load_default(size)


def label(shape: str, to: Path, text: str = AI) -> Path:
    """A small label, a clear layer of the size of the film. AI: only for shows whose look says realistic: true. TRIAL: on every film in which
    a picture only has a moving camera, so it can never be taken for a finished one."""
    if not to.exists():
        im = Image.new("RGBA", SIZE[shape])
        g, f, (x, y) = ImageDraw.Draw(im), _font(28), (TRIAL_AT if text == TRIAL else AI_AT)[shape]
        w = g.textlength(text, font=f)
        g.rounded_rectangle([x, y, x + w + 32, y + 46], 10, fill=(10, 14, 16, 165))
        g.text((x + 16, y + 23), text, font=f, anchor="lm", fill=(255, 255, 255, 235))
        t = to.with_suffix(f".{os.getpid()}.png")
        im.save(t)
        _swap(t, to)
    return to


def stands_high(shape: str, face: dict | None) -> bool:
    """True when low subtitles would cover a face and high ones would cover less of it. The camera moves a little, so there is some room."""
    if not face or face["bottom"] <= face["top"]:
        return False
    a, b = face["top"] - .02, face["bottom"] + .03
    over = lambda band: max(0.0, min(b, band[1]) - max(a, band[0]))
    return over(LOW[shape]) > 0 and over(HIGH[shape]) < over(LOW[shape])


def sheet(files: list[Path], shape: str, to: Path) -> Path:
    """All pictures of a film with their numbers and lines at a quarter, a half and three quarters of the height, to read positions from."""
    w, h = (270, 480) if shape == TALL else (480, 270)
    cols = 6 if shape == TALL else 4
    im = Image.new("RGB", (cols * (w + 6), -(-len(files) // cols) * (h + 36)), "white")
    g, f = ImageDraw.Draw(im), ImageFont.load_default(24)
    for i, p in enumerate(files):
        x, y = i % cols * (w + 6), i // cols * (h + 36)
        g.text((x + 4, y + 3), f"shot {i + 1}", font=f, fill="black")
        im.paste(Image.open(p).convert("RGB").resize((w, h)), (x, y + 32))
        for q in (.25, .5, .75):
            g.line([x, y + 32 + h * q, x + w, y + 32 + h * q], fill=(255, 0, 0), width=1)
    im.save(to)
    return to


def check(path: Path, clean: Path, shape: str, cache: Path, seconds: list | None = None) -> list[dict]:
    """Every rule of checks.film, measured on this shape. checks.film knows only the tall outro and mark, so the same code runs with the wide ones.
    seconds: the shortest and longest length of this film, when it is not the usual one."""
    same = types.FunctionType(checks.film.__code__, {**vars(checks), "OUTRO": outro(shape, cache), "MARK": MARK[shape], "LIMITS": {**LIMITS, "film_seconds": seconds or LIMITS["film_seconds"]}})
    return [{**x, "check": x["check"] if shape == TALL else f"wide film: {x['check']}"} for x in same(path, clean=clean, size=SIZE[shape], fps=30)]
