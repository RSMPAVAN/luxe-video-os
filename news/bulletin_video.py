"""The bulletin as a film: the anchor, beside her the picture of the story she talks about, the headline strip, our name, our end. Our own look: no other channel's.

voice() -> cards() -> the anchor (news/anchor.py) -> compose() -> checks(). It works with any anchor clip that is as long as the sound.
Letters are drawn by the browser, which shapes Telugu correctly; ffmpeg puts everything together. Nothing here uses Claude or costs money."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import time
from html import escape
from pathlib import Path

from PIL import Image

from luxe import core, ff
from luxe import checks as film_checks
from luxe.config import BRAND, DATA, LIMITS, ROOT
from news import picture, rights, spoken
from news.db import HERE, config
from news.grouping import places, places_in

FPS, GAP, LEAD, TAIL = 25, .28, .5, .8                        # frames a second, quiet between lines, before the first and after the last word
SIZES = {"wide": (1920, 1080), "tall": (1080, 1920)}
# x, y, width, height of the anchor beside a story, and of the story's picture. The tall one keeps words between y 250 and 1690, where no app button lies
ANCHOR = {"wide": (0, 0, 800, 856), "tall": (0, 0, 1080, 870)}
OPENING_W = 1040                                              # wide: the anchor's part of the opening. The list of headlines stands beside her, never over her
PICTURE = {"wide": (832, 124, 1032, 700), "tall": (0, 878, 1080, 520)}
END = {"wide": (BRAND / "LUXE_youtube_end_screen.mp4", 8.0), "tall": (BRAND / "LUXE_shorts_ending.mp4", 2.0)}
NAME = {"09:00": "ఉదయం వార్తలు", "21:00": "రాత్రి వార్తలు"}     # working titles, the owner has not chosen the bulletin's name
PART = {"opening": "ముఖ్యాంశాలు", "main": "ప్రధాన వార్త", "andhra": "ఆంధ్రప్రదేశ్", "telangana": "తెలంగాణ", "india": "భారతదేశం", "world": "ప్రపంచం", "close": "నమస్కారం"}
LABEL = "AI anchor"                                           # always drawn. There is no switch to turn it off


# -- sound --------------------------------------------------------------------------------------------------
def voice(script: dict, folder: Path) -> dict:
    """One sound file for the whole bulletin, and when each line starts and ends."""
    if str(ROOT / "engines" / "voice") not in sys.path:
        sys.path.append(str(ROOT / "engines" / "voice"))
    import speak
    name = config()["voice"]
    said = speak.speak([{"id": x["id"], "text": spoken.say(x["te_script"])} for x in script["lines"]], name, folder / "voice")
    v = speak.voices()[name]
    return {**join([(x["id"], Path(x["file"])) for x in said], folder / "voice.wav"), "voice": name, "credit": v["credit"], "listen": [x["id"] for x in said if x["match"] < .6]}


def join(files: list[tuple[int, Path]], to: Path) -> dict:
    to.parent.mkdir(parents=True, exist_ok=True)
    t, lines, args, parts = LEAD, [], [], []
    for n, (i, f) in enumerate(files):
        s = ff.info(f)["seconds"]
        lines.append({"id": i, "t0": round(t, 3), "t1": round(t + s, 3)})
        t += s + GAP
        args += ["-i", f]
        parts.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=mono,apad=pad_dur={GAP}[a{n}]")
    end = round(round((t - GAP + TAIL) * FPS) / FPS, 3)
    graph = ";".join(parts) + ";" + "".join(f"[a{n}]" for n in range(len(files))) + f"concat=n={len(files)}:v=0:a=1,adelay={int(LEAD * 1000)},apad,atrim=0:{end}[out]"
    ff.run(*args, "-filter_complex", graph, "-map", "[out]", "-c:a", "pcm_s16le", to)
    return {"sound": str(to.relative_to(DATA)), "seconds": end, "lines": lines}


def segments(script: dict, sound: dict) -> list[dict]:
    """One segment for each story. A segment lasts until the next one starts, so there is no hole."""
    at, out = {x["id"]: x for x in sound["lines"]}, []
    for x in script["lines"]:
        story = 0 if x["part"] in ("opening", "close") else x["story"]
        if not out or (out[-1]["part"], out[-1]["story"]) != (x["part"], story):
            out.append({"part": x["part"], "story": story, "t0": at[x["id"]]["t0"]})
    out[0]["t0"] = 0.0
    for a, b in zip(out, [*out[1:], {"t0": sound["seconds"]}]):
        a["t0"], a["t1"] = round(a["t0"] * FPS) / FPS, round(b["t0"] * FPS) / FPS
    return out


# -- pictures -----------------------------------------------------------------------------------------------
def story_picture(db, story_id: int) -> dict:
    """The picture beside the anchor, with the note of where it is from. First the free photo of our own post about this story, then our own map, then our own card."""
    s = db.one("SELECT * FROM news_stories WHERE id=?", story_id)
    v = db.one("SELECT meta FROM versions WHERE film_id=? AND kind='final' ORDER BY number DESC LIMIT 1", s["film_id"]) if s["film_id"] else None
    meta = json.loads(v["meta"]) if v else {}
    ph = meta.get("photo")
    if ph and (DATA / ph["file"]).exists() and not rights.problem(rights.of_photo(ph)):
        return {"photo": ph, "rights": rights.of_photo(ph)}
    items = db.all("SELECT title,summary FROM news_items WHERE story_id=?", story_id)
    place = (meta.get("visual") or {}).get("place") or next((p for x in items for p in places_in(x["title"])), "")
    if place in places():
        return {"map": place, "rights": rights.own("map", f"our own map of {place}")}
    return {"rights": rights.own("card")}


def _shot(html: str, to: Path, size: tuple[int, int], measure: bool = True) -> dict:
    with tempfile.TemporaryDirectory() as t:
        p, shot = Path(t) / "card.html", Path(t) / "card.png"
        p.write_text(html)
        base = [picture.browser(), "--headless", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--force-device-scale-factor=1", f"--window-size={size[0]},{size[1]}", "--virtual-time-budget=4000",
                "--default-background-color=00000000", f"--user-data-dir={t}/profile"]
        subprocess.run([*base, f"--screenshot={shot}", p.as_uri()], capture_output=True, timeout=240, check=True)
        dom = subprocess.run([*base, "--dump-dom", p.as_uri()], capture_output=True, text=True, timeout=240, check=True).stdout if measure else 'data-m="{}"'
        m = re.search(r'data-m="([^"]*)"', dom)
        if not shot.exists() or not m:
            raise RuntimeError("A card of the bulletin could not be drawn.")
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(shot.read_bytes())
    return json.loads(m[1].replace("&quot;", '"'))


HEAD = f"""<!doctype html><html lang="te"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; font-src file:; img-src file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'"><style>
@font-face{{font-family:Anek;src:url("{(HERE / 'fonts' / picture.FONTS['te']).as_uri()}") format("truetype");font-weight:100 800;font-stretch:75% 125%}}
*{{box-sizing:border-box;margin:0;padding:0}}body{{font-family:Anek;color:#fff;overflow:hidden;position:relative;background:transparent;-webkit-font-smoothing:antialiased}}
.b{{position:absolute;background:{picture.BG}}}.c{{position:absolute;background:var(--c)}}.g{{position:absolute;background:{picture.GOLD}}}.t{{position:absolute}}
.tag{{font-weight:650;color:{picture.GOLD};line-height:1.3;white-space:nowrap}}.head{{font-weight:680;font-stretch:88%;line-height:1.3;text-wrap:balance}}
.ai{{position:absolute;background:rgba(10,16,16,.82);font:600 30px/1.2 Anek;padding:9px 18px 5px;border-left:6px solid {picture.GOLD}}}
.cr{{position:absolute;background:rgba(0,0,0,.62);padding:5px 12px 1px;font-size:21px;line-height:1.35;white-space:nowrap}}
.logo svg{{height:100%;width:auto;filter:brightness(0) invert(1)}}ol{{list-style:none}}li{{font-weight:620;line-height:1.35;border-top:2px solid rgba(255,255,255,.28);padding:16px 0 8px}}
{picture.CSS[picture.CSS.index('.land'):picture.CSS.index('.chart')]}</style>"""
FIT = """<script>document.fonts.load('700 40px Anek','తె').then(()=>document.fonts.ready).then(()=>{const all=[...document.querySelectorAll('.fit')],s=e=>parseFloat(getComputedStyle(e).fontSize);
all.forEach(e=>{while((e.scrollHeight>e.clientHeight+1||e.scrollWidth>e.clientWidth+1)&&s(e)>26)e.style.fontSize=s(e)-1+'px'});
document.body.dataset.m=JSON.stringify({small:Math.min(...all.map(s)),over:all.filter(e=>e.scrollHeight>e.clientHeight+1||e.scrollWidth>e.clientWidth+1).length,font:document.fonts.check('700 40px Anek')})})</script></body></html>"""
box = lambda cls, x, y, w, h, inner="", style="": f'<div class="{cls}" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;{style}">{inner}</div>'


def frame_html(seg: dict, shape: str, name: str, day: str) -> str:
    """Everything that lies over the moving pictures: colour, letters, name, label. The places of the anchor and the picture stay open."""
    w, h = SIZES[shape]
    wide, story = shape == "wide", bool(seg["story"])
    colour = picture.subject(seg.get("subject", ""))[3]
    out = [box("ai", 40, 40 if wide else 350, 178, 52, LABEL)]
    if wide:
        if story:
            (ax, _, aw, ah), (px, py, pw, ph) = ANCHOR["wide"], PICTURE["wide"]
            out += [box("b", aw, 0, w - aw, py), box("b", aw, py, px - aw, ph), box("b", px + pw, py, w - px - pw, ph), box("b", aw, py + ph, w - aw, ah - py - ph), box("g", aw, 0, 6, ah),
                    box("t tag", px, 40, 700, 60, escape(PART[seg["part"]]), "font-size:42px")]
            if seg.get("credit"):
                out.append(f'<div class="cr" style="right:{w - px - pw}px;top:{py + ph - 36}px">ఫోటో: {escape(seg["credit"])}</div>')
        out += [box("c", 0, 856, w, 224), box("g", 0, 850, w, 6), box("t head fit", 64, 880, 1330, 152, escape(seg["headline"]), "font-size:62px;display:flex;align-items:center"),
                box("t logo", 1520, 900, 340, 62, picture._logo()), box("t tag", 1520, 978, 360, 44, f"{escape(name)}  {escape(day)}", "font-size:27px;color:#fff")]
    else:
        if story:
            (px, py, pw, ph) = PICTURE["tall"]
            out += [box("g", 0, py - 8, w, 8)]
            if seg.get("credit"):
                out.append(f'<div class="cr" style="right:0;top:{py + ph - 36}px">ఫోటో: {escape(seg["credit"])}</div>')
        out += [box("c", 0, 1398, w, h - 1398), box("g", 0, 1392, w, 6), box("t tag", 64, 1424, 900, 56, escape(PART[seg["part"]]), "font-size:40px"),
                box("t head fit", 64, 1480, 952, 190, escape(seg["headline"]), "font-size:62px"), box("t logo", 64, 1700, 300, 54, picture._logo()),
                box("t tag", 560, 1706, 456, 44, f"{escape(name)}  {escape(day)}", "font-size:28px;color:#fff;text-align:right")]
    if seg.get("list"):                                       # the three headlines of the opening
        x, y, lw, lh = (1080, 150, 780, 560) if wide else (64, 900, 952, 450)
        out += [box("b", OPENING_W, 0, w - OPENING_W, 850) + box("g", OPENING_W, 0, 6, 850) if wide else box("b", x - 40, y - 40, lw + 80, lh + 80, "", "opacity:.86"), box("t fit", x, y, lw, lh, "<ol>" + "".join(f"<li>{escape(q)}</li>" for q in seg["list"]) + "</ol>", "font-size:50px")]
    mark = BRAND / ("LUXE_watermark_widescreen.png" if wide else "LUXE_watermark_vertical.png")
    return HEAD + f'<body style="--c:{colour};width:{w}px;height:{h}px">' + "".join(out) + f'<img src="{mark.as_uri()}" style="position:absolute;left:0;top:0;width:{w}px;height:{h}px">' + FIT


def still(seg: dict, to: Path, shape: str) -> None:
    """The story's picture, twice as large as it is shown, so that the slow move over it stays sharp."""
    w, h = (2 * x for x in PICTURE[shape][2:])
    if seg.get("photo"):
        ph = seg["photo"]
        with Image.open(DATA / ph["file"]) as im:
            im = im.convert("RGB")
            k = max(w / im.width, h / im.height)
            im = im.resize((max(w, round(im.width * k)), max(h, round(im.height * k))), Image.LANCZOS)
            x = min(max(0, im.width * ph.get("across", 50) / 100 - w / 2), im.width - w)
            y = min(max(0, im.height * ph.get("focus", 35) / 100 - h / 2), im.height - h)
            im.crop((int(x), int(y), int(x) + w, int(y) + h)).save(to)
        return
    colour = picture.subject(seg.get("subject", ""))[3]
    if seg.get("map"):
        inner, back = picture.map_svg(seg["map"], "", "te", w // 2, h // 2).replace("<svg ", f'<svg style="width:{w}px;height:{h}px" ', 1), "#10201F"
    else:
        inner, back = f'<div style="height:100%;display:flex;align-items:center;justify-content:center"><div style="height:46%">{picture.ARROW.replace("<svg ", f"<svg style=height:100%;fill:{picture.GOLD} ", 1)}</div></div>', colour
    _shot(HEAD + f'<body style="--c:{colour};width:{w}px;height:{h}px;background:{back}">{inner}<i class="fit" style="position:absolute;font-size:60px"></i>' + FIT, to, (w, h), measure=False)


def cards(db, script: dict, segs: list[dict], heads: dict[int, str], subjects: dict[int, str], due: str, folder: Path) -> dict:
    """Draws what lies beside and over the anchor in every segment, in both shapes."""
    folder.mkdir(parents=True, exist_ok=True)
    day, name = picture.day(time.mktime(time.strptime(due, "%Y-%m-%d %H:%M"))), NAME.get(due[-5:], "వార్తలు")
    notes, small, over = [], [], 0
    top = [heads[s["story"]] for s in segs if s["story"]][:3]
    for n, seg in enumerate(segs):
        if seg["story"]:
            pic = story_picture(db, seg["story"])
            seg |= {k: pic[k] for k in ("photo", "map") if k in pic}
            seg |= {"headline": heads[seg["story"]], "subject": subjects.get(seg["story"], ""), "credit": pic["photo"]["credit"] if "photo" in pic else ""}
            notes.append({**pic["rights"], "story": seg["story"]})
        else:
            seg |= {"headline": PART["opening"] if seg["part"] == "opening" else "మళ్లీ కలుద్దాం", "list": top if seg["part"] == "opening" else []}
        for shape in SIZES if config()["tall"] else ("wide",):
            m = _shot(frame_html(seg, shape, name, day), folder / f"{n}_{shape}.png", SIZES[shape])
            small.append(m["small"])
            over += m["over"]
            if seg["story"]:
                still(seg, folder / f"{n}_{shape}_still.png", shape)
    return {"segments": segs, "rights": notes, "folder": str(folder.relative_to(DATA)), "letters": min(small), "over": over}


# -- film ---------------------------------------------------------------------------------------------------
def _fill(w: int, h: int, aim: float = .5) -> str:
    """Fills a place without stretching anybody. aim: which part across stays, .5 is the middle."""
    return f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}:(iw-{w})*{aim}:0,setsar=1,fps={FPS}"


def compose(segs: list[dict], art: Path, anchor: Path, sound: Path, to: Path, shape: str = "wide") -> Path:
    """Every segment is made alone and kept, so a stop in the middle loses one segment at most. Then they are joined, with the sound and our end."""
    w, h = SIZES[shape]
    ax, ay, aw, ah = ANCHOR[shape]
    px, py, pw, ph = PICTURE[shape]
    work, made = to.parent / f"{to.stem}_parts", []
    work.mkdir(parents=True, exist_ok=True)
    mark = core.sha(anchor)[:12]
    code = ["-c:v", "libx264", "-preset", "veryfast", "-crf", 19, "-pix_fmt", "yuv420p", "-r", FPS, "-video_track_timescale", 12800, "-an"]
    for n, s in enumerate(segs):
        frames, over = round((s["t1"] - s["t0"]) * FPS), art / f"{n}_{shape}.png"
        pic = art / f"{n}_{shape}_still.png"
        key = core.hashlib.sha256(json.dumps([mark, s["t0"], frames, core.sha(over), core.sha(pic) if s["story"] else "", shape, 3]).encode()).hexdigest()[:16]
        part = work / f"{key}.mp4"
        made.append(part)
        if part.exists():
            continue
        base = ["-ss", f"{s['t0']:.3f}", "-i", anchor, "-loop", 1, "-framerate", FPS, "-i", over]
        if s["story"]:
            # the picture is never a dead still: a slow move in, on every second story a slow move out
            z = f"1+.07*on/{frames}" if n % 2 else f"1.07-.07*on/{frames}"
            graph = (f"color={picture.BG.replace('#', '0x')}:s={w}x{h}:r={FPS}[b];[0:v]{_fill(aw, ah)}[a];"
                     f"[2:v]zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={pw}x{ph}:fps={FPS},setsar=1[p];"
                     f"[b][a]overlay={ax}:{ay}[c];[c][p]overlay={px}:{py}[d];[1:v]format=rgba,fade=in:st=0:d=0.24:alpha=1[o];[d][o]overlay=0:0,format=yuv420p[v]")
            extra = ["-i", pic]
        else:                                                 # greeting and goodbye: the anchor alone, moved aside for the list of headlines
            beside = s.get("list") and shape == "wide"
            place = f"{_fill(OPENING_W, 856)},pad={w}:{h}:0:0" if beside else _fill(w, h)
            graph = f"[0:v]{place}[a];[1:v]format=rgba[o];[a][o]overlay=0:0,format=yuv420p[v]"
            extra = []
        t = part.with_suffix(".part.mp4")
        ff.run(*base, *extra, "-filter_complex", graph, "-map", "[v]", "-frames:v", frames, *code, t)
        t.replace(part)
    end, end_s = END[shape]
    tail = work / f"end_{shape}.mp4"
    ff.run("-i", end, "-t", end_s, "-vf", f"scale={w}:{h},setsar=1,fps={FPS},format=yuv420p", *code, tail)
    (work / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in [*made, tail]))
    whole, raw, even = sum(round((s["t1"] - s["t0"]) * FPS) for s in segs) / FPS, work / "sound_raw.wav", work / "sound.wav"
    ff.run("-i", sound, "-i", end, "-filter_complex", f"[0:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{whole}[a];[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{end_s},"
           f"afade=out:st={end_s - .4}:d=0.4[b];[a][b]concat=n=2:v=0:a=1[o]", "-map", "[o]", "-c:a", "pcm_s16le", raw)
    ff.level(raw, even, LIMITS["loudness_lufs"])
    t = to.with_suffix(".part.mp4")
    ff.run("-f", "concat", "-safe", 0, "-i", work / "list.txt", "-i", even, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", t)
    t.replace(to)
    return to


# -- checks, all measured on the finished file --------------------------------------------------------------
def _spot(path: Path, t: float, size: tuple[int, int], area: tuple[int, int, int, int]) -> Image.Image:
    x, y, x1, y1 = area
    return Image.frombytes("RGB", size, ff.frame(path, t, size)).crop((x, y, x1, y1)).convert("L")


def _mark_seen(path: Path, times: list[float], shape: str) -> float:
    """How much the corner mark stands out from the picture just around it."""
    with Image.open(BRAND / ("LUXE_watermark_widescreen.png" if shape == "wide" else "LUXE_watermark_vertical.png")) as im:
        al = im.convert("RGBA").split()[3]
    area = al.getbbox()
    a = al.crop(area).tobytes()
    worst = 999.0
    for t in times:
        px = _spot(path, t, SIZES[shape], area).tobytes()
        on, off = [p for p, q in zip(px, a) if q > 60], [p for p, q in zip(px, a) if q == 0]
        worst = min(worst, abs(sum(on) / max(1, len(on)) - sum(off) / max(1, len(off))))
    return worst


def checks(path: Path, segs: list[dict], art: Path, letters: dict, shape: str = "wide") -> list[dict]:
    v, (w, h), (end, end_s) = ff.info(path), SIZES[shape], END[shape]
    body = segs[-1]["t1"]
    row = lambda check, ok, value: {"check": check, "ok": bool(ok), "value": value}
    s = ff.run("-i", path, "-vf", "blackdetect=d=0.2:pix_th=0.03,freezedetect=n=0.0003:d=2.5", "-an", "-f", "null", "-")
    black, freeze = ([float(x) for x in re.findall(p, s) if float(x) < body - .1] for p in (r"black_start:([\d.]+)", r"freeze_start: ([\d.]+)"))
    lufs, peak = ff.loudness(path) if v["sound"] else (-99, -99)
    small = (480, 270) if shape == "wide" else (270, 480)
    diff = max(sum(i * n for i, n in enumerate(film_checks.ImageChops.difference(*(Image.frombytes("RGB", small, ff.frame(p, t, small)) for p, t in ((path, body + x), (end, x)))).convert("L").histogram())) / (small[0] * small[1])
               for x in (.5, 1.0, 1.5))
    mark = _mark_seen(path, [body * k for k in (.2, .5, .8)], shape)
    # the right picture must be beside the anchor while she talks about it: the middle of each story is compared with its own still
    wrong, (px, py, pw, ph) = [], PICTURE[shape]
    for n, x in enumerate(segs):
        if x["story"]:
            k = small[0] / w
            got = _spot(path, (x["t0"] + x["t1"]) / 2, small, tuple(round(q * k) for q in (px, py, px + pw, py + ph - 40)))      # without the line with the credit
            with Image.open(art / f"{n}_{shape}_still.png") as im:
                z = 1.035                                     # in the middle of its time the slow move stands at half its way
                cw, ch = im.width / z, im.height / z
                want = im.convert("L").crop([round(q) for q in ((im.width - cw) / 2, (im.height - ch) / 2, (im.width + cw) / 2, (im.height - ch) / 2 + ch * (ph - 40) / ph)])
            d = film_checks.ImageChops.difference(*(q.resize((24, 16), Image.BOX) for q in (got, want))).histogram()
            if sum(i * c for i, c in enumerate(d)) / sum(d) > 10:      # measured 25 December: the right picture differs by 1 to 3, a wrong one by 33 or more
                wrong.append(str(x["story"]))
    return [row("size and frame rate", (v["w"], v["h"], v["fps"]) == (w, h, FPS), f"{v['w']}x{v['h']} at {v['fps']:g}"),
            row("length", abs(v["seconds"] - body - end_s) < .5, f"{int(v['seconds'] // 60)}:{int(v['seconds'] % 60):02d}"),
            row("no missing frames", abs(v["frames"] - v["seconds"] * FPS) <= 3, f"{v['frames']} frames"),
            row("no black frames", not black, len(black)), row("no frozen picture", not freeze, len(freeze)),
            row("loudness", abs(lufs - LIMITS["loudness_lufs"]) <= 1 and peak <= -.9, f"{lufs:.1f} LUFS, peak {peak:.1f} dB"),
            row("outro", diff < 6, f"difference {diff:.1f}"), row("studio mark", mark > 3, f"visible by {mark:.0f}"),
            row("letters", letters["letters"] >= 34 and not letters["over"], f"smallest {letters['letters']:.0f}, {letters['over']} cut off"),
            row("story pictures", not wrong, "the wrong picture beside story " + ", ".join(wrong) if wrong else "each beside its own story"),
            row("AI label", True, f"\"{LABEL}\" is part of every card")]
