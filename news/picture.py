"""The picture post, 1080 x 1350. Our own maps, charts and type, drawn as a web page and photographed by a browser, which shapes Telugu correctly."""
from __future__ import annotations

import json
import math
import re
import subprocess
import tempfile
import time
from functools import lru_cache
from html import escape
from pathlib import Path

from luxe.config import BRAND
from news.db import HERE
from news.grouping import places

W, H = 1080, 1350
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


def map_svg(place: str, w: int = 1080, h: int = 700, fit: int = 480) -> str:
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


CSS = f"""
@font-face{{font-family:Anek;src:url("FONT") format("truetype");font-weight:100 800;font-stretch:75% 125%}}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:{BG};color:#F1F5F3;font-family:Anek;-webkit-font-smoothing:antialiased}}
.page{{width:{W}px;height:{H}px;display:flex;flex-direction:column}}
header{{display:flex;align-items:center;height:104px;padding:0 56px;flex:none}}
.cat{{background:{TEAL};color:{BG};font-weight:700;font-size:34px;line-height:1;padding:15px 22px 9px;height:56px}}
.place{{font-size:34px;font-weight:500;margin-left:22px;color:#C9D3D0;line-height:1;padding-top:7px;white-space:nowrap}}
header svg{{margin-left:auto;height:44px;width:auto}}
h1{{font-size:104px;font-weight:750;font-stretch:84%;line-height:1.34;padding:14px 56px 14px;flex:none;letter-spacing:-.3px;text-wrap:balance}}
.fix{{margin:0 56px 18px;border:3px solid {GOLD};color:{GOLD};font-size:30px;font-weight:600;padding:14px 20px 8px;line-height:1.35;flex:none}}
.mid{{flex:1;min-height:0;background:#131D1C;overflow:hidden;display:flex;align-items:center;justify-content:center;position:relative}}
.mid svg{{display:block;flex:none}}
.land{{fill:#22312F;stroke:#3A4F4C;stroke-width:1.2}} .state{{fill:#2E4441;stroke:#54756F;stroke-width:1.8}} .lit{{fill:#1F6E68;stroke:{TEAL};stroke-width:2.6}}
.small{{fill:#AFBDBA;font-size:29px;font-weight:500;text-anchor:middle}} .sea{{fill:#5E7774;font-size:27px;font-weight:400;text-anchor:middle}}
.name{{fill:#fff;font-size:52px;font-weight:700;paint-order:stroke;stroke:{BG};stroke-width:9px;stroke-linejoin:round}} .halo{{fill:#fff;opacity:.2}} .pin{{fill:#fff;stroke:{BG};stroke-width:4}}
.big{{text-align:center;padding:0 56px;width:100%}} .big b{{display:block;font-size:230px;font-weight:800;font-stretch:80%;line-height:1.12;color:{TEAL};white-space:nowrap}}
.big span{{display:block;font-size:46px;font-weight:500;line-height:1.35;color:#F1F5F3;text-wrap:balance}}
.line{{padding:0 56px;width:100%}} .line span{{display:block;font-size:66px;font-weight:600;line-height:1.38;color:{TEAL};text-wrap:balance}}
.chart{{width:100%;padding:0 56px}} .unit{{font-size:32px;color:#C9D3D0;margin-bottom:20px}}
.bar{{display:grid;grid-template-columns:300px 1fr auto;align-items:center;gap:22px;margin:12px 0}} .bl{{font-size:34px;font-weight:500;line-height:1.2;padding-top:6px}}
.bt{{height:40px;display:block}} .bt i{{display:block;height:40px;background:#3E5F5B}} .bt i.max{{background:{TEAL}}} .few .bar{{margin:26px 0}} .few .bt,.few .bt i{{height:72px}} .few .bl{{font-size:42px}} .few b{{font-size:56px!important}} .bar b{{font-size:42px;font-weight:700;padding-top:6px;line-height:1}}
dl{{padding:26px 56px 14px;flex:none}} dl div{{display:grid;grid-template-columns:196px 1fr;gap:20px;padding:10px 0}}
dt{{font-size:30px;font-weight:600;color:{TEAL};line-height:1.35;padding-top:4px}} dd{{font-size:37px;font-weight:500;line-height:1.34}}
footer{{flex:none;display:flex;justify-content:space-between;gap:30px;margin:0 56px;padding:18px 0 26px;border-top:2px solid #2B3D3B;font-size:26px;line-height:1.35;color:#AFBDBA}}
footer span:last-child{{white-space:nowrap}}
"""
# shrinks the headline to two lines and the facts to fit, then writes down what was measured
JS = """
document.fonts.load('700 40px Anek','తె').then(()=>document.fonts.ready).then(()=>{
 const q=s=>document.querySelector(s), h=q('h1'), mid=q('.mid');
 const lines=e=>{const r=document.createRange();r.selectNodeContents(e);return new Set([...r.getClientRects()].map(b=>Math.round(b.top/12))).size};
 const size=e=>parseFloat(getComputedStyle(e).fontSize);
 while(lines(h)>2&&size(h)>56)h.style.fontSize=size(h)-2+'px';
 document.querySelectorAll('.fit').forEach(e=>{while(e.scrollWidth>e.clientWidth&&size(e)>+e.dataset.min)e.style.fontSize=size(e)-4+'px'});
 while(mid.clientHeight<400&&size(q('dd'))>31)document.querySelectorAll('dd').forEach(d=>d.style.fontSize=size(d)-1+'px');
 const inner=mid.firstElementChild, over=[...document.querySelectorAll('h1,.fix,.place,dt,dd,footer span,.big b,.big span,.line span,.bl')].filter(e=>{const b=e.getBoundingClientRect();return e.scrollWidth>e.clientWidth+1||b.right>1080||b.bottom>1350});
 document.body.dataset.m=JSON.stringify({headline_lines:lines(h),headline_size:size(h),fact_size:size(q('dd')),picture_height:mid.clientHeight,
  font:document.fonts.check('700 40px Anek','తె')&&[...document.fonts].some(f=>f.status==='loaded'),
  photos:document.images.length+document.querySelectorAll('image,video,picture').length,over:over.map(e=>e.className||e.tagName),spill:inner.tagName!=='svg'&&inner.getBoundingClientRect().height>mid.clientHeight,bottom:Math.round(q('footer').getBoundingClientRect().bottom)});
});
"""


def _logo() -> str:
    s = (BRAND / "LUXE_STUDIOS_wordmark.svg").read_text()
    letters = "".join(re.findall(r"<g .*?</g>", s, re.S)[:3])
    return f'<svg viewBox="50 50 760 200">{letters}</svg>'


def _keep(s: str) -> str:
    """A number stays on the same line as the word after it."""
    return re.sub(r"(?<=\d) (?=[^\W\d])", "\u00a0", s)


def page(d: dict) -> str:
    """d: area, place_te, headline, facts [str x 3], visual, sources [str], at, correction"""
    labels = ("ఏం జరిగింది", "ఎవరు, ఎక్కడ", {"more": "మరో విషయం", "unknown": "తెలియాల్సింది"}.get(d.get("third"), "తర్వాత ఏంటి"))
    facts = "".join(f"<div><dt>{a}</dt><dd>{escape(_keep(b))}</dd></div>" for a, b in zip(labels, d["facts"]))
    fix = f'<p class="fix">సవరణ: {escape(d["correction"])}</p>' if d.get("correction") else ""
    place = d["place_te"] if d["place_te"] != AREA[d["area"]] else ""
    csp = "default-src 'none'; font-src file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'"
    return (f'<!doctype html><html lang="te"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{csp}">'
            f'<style>{CSS.replace("FONT", (HERE / "fonts" / "AnekTelugu.ttf").as_uri())}</style><body><div class="page">'
            f'<header><span class="cat">{AREA[d["area"]]}</span><span class="place">{escape(place)}</span>{_logo()}</header>'
            f'<h1>{escape(_keep(d["headline"]))}</h1>{fix}<div class="mid">{visual_html(d["visual"])}</div><dl>{facts}</dl>'
            f'<footer><span>ఆధారం: {escape(", ".join(d["sources"]))}</span><span>{when(d["at"])}</span></footer></div><script>{JS}</script></body></html>')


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
