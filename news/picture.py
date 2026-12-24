"""The picture post, 1920 x 1080 (16:9). Our own maps, charts and type, drawn as a web page and photographed by a browser, which shapes Telugu correctly."""
from __future__ import annotations

import json
import math
import re
import subprocess
import tempfile
import time
import unicodedata
from functools import lru_cache
from html import escape
from pathlib import Path

from PIL import Image

from luxe.config import BRAND
from news.db import HERE
from news.grouping import places

W, H = 1920, 1080
BG, TEAL, GOLD = "#0E1414", "#37B4AA", "#C5AB5C"
AREA = {"andhra": "ఆంధ్రప్రదేశ్", "telangana": "తెలంగాణ", "central": "కేంద్ర ప్రభుత్వం", "india": "దేశం", "world": "ప్రపంచం"}
MONTHS = "జనవరి ఫిబ్రవరి మార్చి ఏప్రిల్ మే జూన్ జులై ఆగస్టు సెప్టెంబర్ అక్టోబర్ నవంబర్ డిసెంబర్".split()
COUNTRY = {"India": "భారత్", "Pakistan": "పాకిస్థాన్", "Afghanistan": "ఆఫ్ఘనిస్థాన్", "Bangladesh": "బంగ్లాదేశ్", "China": "చైనా", "Nepal": "నేపాల్", "Sri Lanka": "శ్రీలంక",
           "Iran": "ఇరాన్", "Iraq": "ఇరాక్", "Israel": "ఇజ్రాయెల్", "Saudi Arabia": "సౌదీ అరేబియా", "United Arab Emirates": "యూఏఈ", "Ukraine": "ఉక్రెయిన్", "Russia": "రష్యా",
           "Turkey": "టర్కీ", "United States of America": "అమెరికా", "Canada": "కెనడా", "Mexico": "మెక్సికో", "France": "ఫ్రాన్స్", "Germany": "జర్మనీ", "Japan": "జపాన్",
           "South Africa": "దక్షిణాఫ్రికా", "Myanmar": "మయన్మార్", "Egypt": "ఈజిప్ట్", "United Kingdom": "బ్రిటన్", "Poland": "పోలండ్", "Oman": "ఒమన్", "Kazakhstan": "కజకిస్థాన్"}


def when(at: float) -> str:
    t = time.localtime(at)
    part = "ఉదయం" if 4 <= t.tm_hour < 12 else "మధ్యాహ్నం" if t.tm_hour < 16 and t.tm_hour >= 12 else "సాయంత్రం" if 16 <= t.tm_hour < 19 else "రాత్రి"
    return f"{t.tm_mday} {MONTHS[t.tm_mon - 1]} {t.tm_year}, {part} {(t.tm_hour - 1) % 12 + 1}:{t.tm_min:02d}"


@lru_cache(1)
def _maps() -> dict:
    return json.loads((HERE / "tables" / "maps.json").read_text())


def _inside(lon: float, lat: float, rings: list) -> bool:
    hit = False
    for r in rings:
        for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
            if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                hit = not hit
    return hit


def _centre(rings: list) -> tuple[float, float]:
    r = max(rings, key=len)
    return (min(p[0] for p in r) + max(p[0] for p in r)) / 2, (min(p[1] for p in r) + max(p[1] for p in r)) / 2


def map_svg(place: str, w: int = 1920, h: int = 860, fit: int = 700) -> str:
    """The place, with a pin, inside its state, India or its part of the world."""
    p, m = places()[place], _maps()
    lon, lat, area = p["lon"], p["lat"], p["area"]
    if area in ("andhra", "telangana"):
        x0, x1, y0, y1 = 74.6, 87.2, 12.4, 20.1
    elif area == "india":
        x0, x1, y0, y1 = 66, 100, 6.2, 37.4
    else:
        x0, x1, y0, y1 = lon - 27, lon + 27, max(-55, lat - 13), min(78, lat + 13)
    k = math.cos(math.radians((y0 + y1) / 2))
    s = min(w / ((x1 - x0) * k), fit / (y1 - y0)) if area != "world" else w / ((x1 - x0) * k)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    X = lambda x: w / 2 + (x - cx) * k * s
    Y = lambda y: h / 2 - (y - cy) * s
    path = lambda rings: "".join("M" + "L".join(f"{X(a):.1f} {Y(b):.1f}" for a, b in r) + "Z" for r in rings)
    seen = lambda r: any(-60 < X(a) < w + 60 and -60 < Y(b) < h + 60 for a, b in r)
    out, labels = [], []
    x, y, name = X(lon), Y(lat), p["te"]
    left = x > w * .62
    wide = 34 + 27 * len(name)                                # about how much room the pin's own name takes
    x0_, x1_ = (x - wide, x + 34) if left else (x - 34, x + wide)
    clear = lambda a, b, half=85: abs(b - y) > 62 or a + half < x0_ or a - half > x1_
    home = next((n for n, r in m["countries"].items() if _inside(lon, lat, r)), None)
    for n, rings in m["countries"].items():
        near = [r for r in rings if seen(r)]
        if not near:
            continue
        lit = n == home and area in ("world", "india")
        out.append(f'<path d="{path(near)}" class="{"lit" if lit else "land"}"/>')
        if area == "world" and n in COUNTRY and n != home:
            a, b = _centre(near)
            if 90 < X(a) < w - 90 and 150 < Y(b) < h - 150 and clear(X(a), Y(b)):
                labels.append(f'<text x="{X(a):.0f}" y="{Y(b):.0f}" class="small">{COUNTRY[n]}</text>')
    if area in ("andhra", "telangana"):
        for n, rings in m["states"].items():
            mine = n == ("Andhra Pradesh" if area == "andhra" else "Telangana")
            out.append(f'<path d="{path(rings)}" class="{"lit" if mine else "state"}"/>')
        for n, a, b in (("తెలంగాణ", 79.0, 18.55), ("ఆంధ్రప్రదేశ్", 78.75, 15.0)):
            if clear(X(a), Y(b)):
                labels.append(f'<text x="{X(a):.0f}" y="{Y(b):.0f}" class="small">{n}</text>')
        labels.append(f'<text x="{X(84.2):.0f}" y="{Y(14.6):.0f}" class="sea">బంగాళాఖాతం</text>')
    pin = (f'<circle cx="{x:.0f}" cy="{y:.0f}" r="34" class="halo"/><circle cx="{x:.0f}" cy="{y:.0f}" r="13" class="pin"/>'
           f'<text x="{x + (-34 if left else 34):.0f}" y="{y + 16:.0f}" class="name" text-anchor="{"end" if left else "start"}">{escape(name)}</text>')
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">{"".join(out)}{"".join(labels)}{pin}</svg>'


def _num(v: float) -> str:
    """Indian commas: 12,34,567"""
    a, _, b = f"{v:.2f}".rstrip("0").rstrip(".").partition(".")
    head, tail = a[:-3], a[-3:]
    head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
    return (head + "," if head else "") + tail + ("." + b if b else "")


def chart_html(bars: list[dict], unit: str) -> str:
    top = max(abs(b["value"]) for b in bars) or 1
    rows = "".join(f'<div class="bar"><span class="bl">{escape(b["label"])}</span><span class="bt"><i class="{"max" if b["value"] == max(x["value"] for x in bars) else ""}" '
                   f'style="width:{max(1.5, 100 * abs(b["value"]) / top):.1f}%"></i></span><b>{_num(b["value"])}</b></div>' for b in bars)
    return f'<div class="chart{" few" if len(bars) < 4 else ""}"><div class="unit">{escape(unit)}</div>{rows}</div>'


def visual_html(v: dict) -> str:
    if v["kind"] == "map" and v["place"] in places():
        return map_svg(v["place"])
    if v["kind"] == "chart" and len(v["bars"]) >= 2:
        return chart_html(v["bars"], v["unit"])
    if v["kind"] == "number" and v["number"]:
        return f'<div class="big"><b class="fit" data-min="90">{escape(v["number"])}</b><span>{escape(v["label"])}</span></div>'
    return f'<div class="line"><span>{escape(v["label"])}</span></div>'


ORANGE = "#F5A331"
CSS = f"""
@font-face{{font-family:Anek;src:url("FONT") format("truetype");font-weight:100 800;font-stretch:75% 125%}}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:#000;color:#fff;font-family:Anek;-webkit-font-smoothing:antialiased}}
.page{{width:{W}px;height:{H}px;display:flex;flex-direction:column}}
h1{{flex:none;padding:36px 60px 0;font-weight:750;font-stretch:84%;text-align:center;font-size:92px;line-height:1.24;white-space:nowrap}}
h1 span{{display:inline-block;transform:skewX(-6deg)}} h1 span+span{{color:{ORANGE};margin-left:.26em}}
.fix{{margin:0 60px 12px;border:3px solid {ORANGE};color:{ORANGE};font-size:34px;font-weight:600;padding:8px 20px 2px;line-height:1.35;flex:none}}
.mid{{flex:1;min-height:0;background:#131D1C;overflow:hidden;display:flex;align-items:center;justify-content:center;position:relative}}
.mid>img{{width:100%;height:100%;object-fit:cover;object-position:50% 35%;filter:contrast(1.05) saturate(1.06)}}
.mid>svg.map{{display:block;flex:none}}
.credit{{position:absolute;left:0;bottom:0;background:rgba(0,0,0,.72);font-size:22px;line-height:1.3;padding:6px 14px 2px;color:#fff;max-width:100%}}
.land{{fill:#22312F;stroke:#3A4F4C;stroke-width:1.2}} .state{{fill:#2E4441;stroke:#54756F;stroke-width:1.8}} .lit{{fill:#1F6E68;stroke:{TEAL};stroke-width:2.6}}
.small{{fill:#AFBDBA;font-size:29px;font-weight:500;text-anchor:middle}} .sea{{fill:#5E7774;font-size:27px;font-weight:400;text-anchor:middle}}
.name{{fill:#fff;font-size:60px;font-weight:700;paint-order:stroke;stroke:{BG};stroke-width:9px;stroke-linejoin:round}} .halo{{fill:#fff;opacity:.2}} .pin{{fill:{ORANGE};stroke:{BG};stroke-width:4}}
.big{{text-align:center;padding:0 56px;width:100%}} .big b{{display:block;font-size:230px;font-weight:800;font-stretch:80%;line-height:1.12;color:{TEAL};white-space:nowrap}}
.big span{{display:block;font-size:50px;font-weight:500;line-height:1.35;text-wrap:balance}}
.line{{padding:0 56px;width:100%}} .line span{{display:block;font-size:84px;font-weight:700;line-height:1.36;color:{TEAL};text-wrap:balance;text-align:center}}
.chart{{width:100%;padding:60px 56px 0}} .unit{{font-size:32px;color:#C9D3D0;margin-bottom:20px}}
.bar{{display:grid;grid-template-columns:300px 1fr auto;align-items:center;gap:22px;margin:12px 0}} .bl{{font-size:34px;font-weight:500;line-height:1.2;padding-top:6px}}
.bt{{height:40px;display:block}} .bt i{{display:block;height:40px;background:#3E5F5B}} .bt i.max{{background:{TEAL}}} .few .bar{{margin:26px 0}} .few .bt,.few .bt i{{height:72px}} .few .bl{{font-size:42px}} .few b{{font-size:56px!important}} .bar b{{font-size:42px;font-weight:700;padding-top:6px;line-height:1}}
.key{{flex:none;padding:14px 60px 0;color:{ORANGE};font-size:52px;font-weight:650;font-stretch:88%;line-height:1.3;text-align:center;white-space:nowrap}}
footer{{flex:none;display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:30px;padding:0 48px 14px;font-size:28px;font-weight:500;line-height:1.3;color:#D5DCDA}}
footer span:last-child{{text-align:right}} footer svg{{height:26px;width:auto;display:block}}
"""
# a long headline or key fact is made smaller until it fits on its one line, then the page is measured
JS = """
document.fonts.load('700 40px Anek','తె').then(()=>document.fonts.ready).then(()=>document.readyState==='complete'?0:new Promise(r=>addEventListener('load',r))).then(()=>{
 const q=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)], mid=q('.mid');
 const size=e=>parseFloat(getComputedStyle(e).fontSize);
 const wide=e=>{const r=document.createRange();r.selectNodeContents(e);return r.getBoundingClientRect().width};
 all('h1,.key').forEach(e=>{while(wide(e)>1790&&size(e)>30)e.style.fontSize=size(e)-1+'px'});
 all('.fit').forEach(e=>{while(e.scrollWidth>e.clientWidth&&size(e)>+e.dataset.min)e.style.fontSize=size(e)-4+'px'});
 const inner=mid.firstElementChild, over=all('h1,.key,.fix,footer span,.credit,.big b,.big span,.line span,.bl').filter(e=>{const b=e.getBoundingClientRect();return e.scrollWidth>e.clientWidth+1||b.left<0||b.right>1920||b.bottom>1080});
 document.body.dataset.m=JSON.stringify({headline_size:size(q('h1')),fact_size:size(q('.key')),picture_height:mid.clientHeight,
  font:document.fonts.check('700 40px Anek','తె')&&[...document.fonts].some(f=>f.status==='loaded'),
  photos:[...document.images].filter(i=>i.naturalWidth>0).length,over:over.map(e=>e.className||e.tagName),spill:!['svg','IMG'].includes(inner.tagName)&&inner.getBoundingClientRect().height>mid.clientHeight,bottom:Math.round(q('footer').getBoundingClientRect().bottom)});
});
"""


def halves(text: str) -> list[str]:
    """The headline in two parts of about the same length, for the two colours."""
    w = _keep(text).split(" ")
    if len(w) < 2:
        return w
    long = lambda s: sum(1 for c in s if not unicodedata.category(c).startswith("M") and c not in "\u200c\u200d")
    cuts = [(" ".join(w[:i]), " ".join(w[i:])) for i in range(1, len(w))]
    return list(min(cuts, key=lambda c: abs(long(c[0]) - long(c[1])) - (4 if c[0][-1] in ":,-" else 0)))


def _logo() -> str:
    s = (BRAND / "LUXE_STUDIOS_wordmark.svg").read_text()
    letters = "".join(re.findall(r"<g .*?</g>", s, re.S)[:3])
    return f'<svg viewBox="50 50 760 200">{letters}</svg>'


def _keep(s: str) -> str:
    """A number stays on the same line as the word after it."""
    return re.sub(r"(?<=\d) (?=[^\W\d])", "\u00a0", s)


def key_fact(d: dict) -> str:
    """The one more thing to know, under the picture. The writer's own line when there is one, else the second fact."""
    v = d["visual"]
    return v["label"] if v["kind"] == "text" and v["label"] else d["facts"][1]


def cut(ph: dict, w: int = W, h: int = 808) -> float:
    """Where to hold the photo, as CSS wants it, so that the important part is in the middle of the strip or as near as the photo allows."""
    with Image.open(ph["file"]) as im:
        tall = w * im.height / im.width
    return 50.0 if tall <= h else round(100 * min(1, max(0, (ph.get("focus", 35) / 100 * tall - h / 2) / (tall - h))), 1)


def page(d: dict) -> str:
    """d: area, place_te, headline, facts [str x 3], visual, photo {file, credit} or None, sources [str], at, correction.
    Slim black band with the headline on one line, half white and half orange, one large picture, slim black band with the key fact. The other facts are in the caption."""
    spans = lambda t: "".join(f"<span>{escape(x)}</span>" for x in halves(t))
    fix = f'<p class="fix">సవరణ: {escape(d["correction"])}</p>' if d.get("correction") else ""
    ph = d.get("photo")
    mid = (f'<img src="{Path(ph["file"]).resolve().as_uri()}" alt="" style="object-position:50% {cut(ph)}%"><span class="credit">ఫైల్ ఫోటో: {escape(ph["credit"])}</span>' if ph
           else visual_html(d["visual"]).replace("<svg ", '<svg class="map" ', 1))
    csp = "default-src 'none'; font-src file:; img-src file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'"
    return (f'<!doctype html><html lang="te"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{csp}">'
            f'<style>{CSS.replace("FONT", (HERE / "fonts" / "AnekTelugu.ttf").as_uri())}</style><body><div class="page">'
            f'<h1>{spans(d["headline"])}</h1>{fix}<div class="mid">{mid}</div><div class="key">{escape(_keep(key_fact(d)))}</div>'
            f'<footer><span>– ఆధారం: {escape(", ".join(d["sources"][:2]))}</span>{_logo()}<span>{when(d["at"]).split(",")[0]}</span></footer></div><script>{JS}</script></body></html>')


@lru_cache(1)
def browser() -> str:
    found = sorted((Path.home() / "Library/Caches/ms-playwright").glob("chromium_headless_shell-*/*/chrome-headless-shell"), key=lambda p: int(p.parts[-3].split("-")[-1]))
    if not found:
        raise RuntimeError("The browser that draws the news pictures is missing. Install it with: npx playwright install chromium-headless-shell")
    return str(found[-1])


def draw(d: dict, out: Path) -> dict:
    """Writes the PNG and returns what the page measured about itself."""
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "post.html"
        p.write_text(page(d))
        base = [browser(), "--headless", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--force-device-scale-factor=1", f"--window-size={W},{H}",
                "--virtual-time-budget=4000", f"--user-data-dir={t}/profile"]
        shot = Path(t) / "post.png"
        subprocess.run([*base, f"--screenshot={shot}", p.as_uri()], capture_output=True, timeout=90, check=True)
        dom = subprocess.run([*base, "--dump-dom", p.as_uri()], capture_output=True, text=True, timeout=90, check=True).stdout
        m = re.search(r'data-m="([^"]*)"', dom)
        if not shot.exists() or not m:
            raise RuntimeError("The picture could not be drawn.")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(shot.read_bytes())
    return json.loads(m[1].replace("&quot;", '"').replace("&amp;", "&"))
