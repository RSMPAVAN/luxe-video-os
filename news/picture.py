"""The picture post in Telugu, Hindi and English, each as 16:9 and 9:16. Our own maps, charts and type, drawn as a web page and photographed by a browser, which shapes Telugu and Hindi correctly."""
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

from PIL import Image

from luxe.config import BRAND
from news.db import HERE
from news.grouping import places

SIZES = {"wide": (1920, 1080), "tall": (1080, 1920)}
LANGS = {"te": "Telugu", "hi": "Hindi", "en": "English"}
BG, GOLD = "#0E1414", "#E3C467"
FONTS = {"te": "AnekTelugu.ttf", "en": "AnekTelugu.ttf", "hi": "AnekDevanagari.ttf"}
SOURCE = {"te": "ఆధారం", "hi": "स्रोत", "en": "Source"}
PHOTO = {"te": "ఫైల్ ఫోటో", "hi": "फ़ाइल फ़ोटो", "en": "File photo"}
FIX = {"te": "సవరణ", "hi": "सुधार", "en": "Correction"}
# each subject: its name in three languages and its own colour, dark enough for white and gold letters
SUBJECT = {"weather": ("వాతావరణం", "मौसम", "Weather", "#1B4F7A"), "space": ("అంతరిక్షం", "अंतरिक्ष", "Space", "#35307F"), "science": ("సైన్స్", "विज्ञान", "Science", "#35307F"),
           "health advice from an official body": ("ఆరోగ్యం", "स्वास्थ्य", "Health", "#7A2348"), "sport result": ("ఆటలు", "खेल", "Sport", "#0C5A2E"), "transport": ("ప్రయాణం", "यातायात", "Transport", "#1B4F7A"),
           "exams and jobs": ("చదువు, ఉద్యోగాలు", "शिक्षा और नौकरी", "Education and jobs", "#8C3414"), "prices": ("ధరలు", "दाम", "Prices", "#0B5F59"), "culture": ("సంస్కృతి", "संस्कृति", "Culture", "#7A2348"),
           "technology": ("టెక్నాలజీ", "तकनीक", "Technology", "#35307F"), "government service": ("ప్రభుత్వ సేవ", "सरकारी सेवा", "Public service", "#0B5F59"), "good news": ("మంచి వార్త", "अच्छी खबर", "Good news", "#8C3414"),
           "government decision": ("ప్రభుత్వ నిర్ణయం", "सरकारी फ़ैसला", "Government", "#0B5F59"), "politics": ("రాజకీయం", "राजनीति", "Politics", "#1B4F7A"),
           "international news": ("అంతర్జాతీయం", "अंतरराष्ट्रीय", "World", "#35307F"), "economy": ("ఆర్థికం", "अर्थव्यवस्था", "Economy", "#8C3414")}
OTHER = ("వార్త", "खबर", "News", "#0B5F59")
MONTHS = {"te": "జనవరి ఫిబ్రవరి మార్చి ఏప్రిల్ మే జూన్ జులై ఆగస్టు సెప్టెంబర్ అక్టోబర్ నవంబర్ డిసెంబర్".split(), "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
          "en": "January February March April May June July August September October November December".split()}
COUNTRY = {"India": "భారత్", "Pakistan": "పాకిస్థాన్", "Afghanistan": "ఆఫ్ఘనిస్థాన్", "Bangladesh": "బంగ్లాదేశ్", "China": "చైనా", "Nepal": "నేపాల్", "Sri Lanka": "శ్రీలంక",
           "Iran": "ఇరాన్", "Iraq": "ఇరాక్", "Israel": "ఇజ్రాయెల్", "Saudi Arabia": "సౌదీ అరేబియా", "United Arab Emirates": "యూఏఈ", "Ukraine": "ఉక్రెయిన్", "Russia": "రష్యా",
           "Turkey": "టర్కీ", "United States of America": "అమెరికా", "Canada": "కెనడా", "Mexico": "మెక్సికో", "France": "ఫ్రాన్స్", "Germany": "జర్మనీ", "Japan": "జపాన్",
           "South Africa": "దక్షిణాఫ్రికా", "Myanmar": "మయన్మార్", "Egypt": "ఈజిప్ట్", "United Kingdom": "బ్రిటన్", "Poland": "పోలండ్", "Oman": "ఒమన్", "Kazakhstan": "కజకిస్థాన్"}


HINDI = {"India": "भारत", "Pakistan": "पाकिस्तान", "Afghanistan": "अफ़ग़ानिस्तान", "Bangladesh": "बांग्लादेश", "China": "चीन", "Nepal": "नेपाल", "Sri Lanka": "श्रीलंका", "Iran": "ईरान", "Iraq": "इराक",
         "Israel": "इज़राइल", "Saudi Arabia": "सऊदी अरब", "United Arab Emirates": "यूएई", "Ukraine": "यूक्रेन", "Russia": "रूस", "Turkey": "तुर्की", "United States of America": "अमेरिका", "Canada": "कनाडा",
         "Mexico": "मेक्सिको", "France": "फ़्रांस", "Germany": "जर्मनी", "Japan": "जापान", "South Africa": "दक्षिण अफ़्रीका", "Myanmar": "म्यांमार", "Egypt": "मिस्र", "United Kingdom": "ब्रिटेन",
         "Poland": "पोलैंड", "Oman": "ओमान", "Kazakhstan": "कज़ाख़स्तान"}
ON_MAP = {"te": ("తెలంగాణ", "ఆంధ్రప్రదేశ్", "బంగాళాఖాతం"), "hi": ("तेलंगाना", "आंध्र प्रदेश", "बंगाल की खाड़ी"), "en": ("Telangana", "Andhra Pradesh", "Bay of Bengal")}


def day(at: float, lang: str = "te") -> str:
    t = time.localtime(at)
    return f"{t.tm_mday} {MONTHS[lang][t.tm_mon - 1]} {t.tm_year}"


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


def map_svg(place: str, name: str = "", lang: str = "te", w: int = 900, h: int = 1080) -> str:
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
    s = max(w / ((x1 - x0) * k), h / (y1 - y0)) if area == "world" else min(w / ((x1 - x0) * k), h / (y1 - y0))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    X = lambda x: w / 2 + (x - cx) * k * s
    Y = lambda y: h / 2 - (y - cy) * s
    path = lambda rings: "".join("M" + "L".join(f"{X(a):.1f} {Y(b):.1f}" for a, b in r) + "Z" for r in rings)
    seen = lambda r: any(-60 < X(a) < w + 60 and -60 < Y(b) < h + 60 for a, b in r)
    out, labels, names = [], [], {"te": COUNTRY, "hi": HINDI}.get(lang, {})
    x, y, name = X(lon), Y(lat), name or (p["te"] if lang == "te" else place)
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
                labels.append(f'<text x="{X(a):.0f}" y="{Y(b):.0f}" class="small">{escape(names.get(n, n))}</text>')
    if area in ("andhra", "telangana"):
        for n, rings in m["states"].items():
            mine = n == ("Andhra Pradesh" if area == "andhra" else "Telangana")
            out.append(f'<path d="{path(rings)}" class="{"lit" if mine else "state"}"/>')
        for n, a, b in ((ON_MAP[lang][0], 79.0, 18.55), (ON_MAP[lang][1], 78.75, 15.0)):
            if clear(X(a), Y(b)):
                labels.append(f'<text x="{X(a):.0f}" y="{Y(b):.0f}" class="small">{n}</text>')
        labels.append(f'<text x="{X(84.2):.0f}" y="{Y(14.6):.0f}" class="sea">{ON_MAP[lang][2]}</text>')
    pin = (f'<circle cx="{x:.0f}" cy="{y:.0f}" r="34" class="halo"/><circle cx="{x:.0f}" cy="{y:.0f}" r="13" class="pin"/>'
           f'<text x="{x + (-34 if left else 34):.0f}" y="{y + 16:.0f}" class="name" text-anchor="{"end" if left else "start"}">{escape(name)}</text>')
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">{"".join(out)}{"".join(labels)}{pin}</svg>'


def _num(v: float) -> str:
    """Indian commas: 12,34,567"""
    a, _, b = f"{v:.2f}".rstrip("0").rstrip(".").partition(".")
    head, tail = a[:-3], a[-3:]
    head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
    return (head + "," if head else "") + tail + ("." + b if b else "")


def chart_html(bars: list[dict], names: list[str], unit: str) -> str:
    top = max(abs(b["value"]) for b in bars) or 1
    rows = "".join(f'<div class="bar"><span class="bl">{escape(n)}</span><span class="bt"><i class="{"max" if b["value"] == max(x["value"] for x in bars) else ""}" '
                   f'style="width:{max(1.5, 100 * abs(b["value"]) / top):.1f}%"></i></span><b>{_num(b["value"])}</b></div>' for b, n in zip(bars, names))
    return f'<div class="chart{" few" if len(bars) < 4 else ""}"><div class="unit">{escape(unit)}</div>{rows}</div>'


CSS = f"""
@font-face{{font-family:Anek;src:url("FONT") format("truetype");font-weight:100 800;font-stretch:75% 125%}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:Anek;color:#fff;overflow:hidden;position:relative;background:var(--c);-webkit-font-smoothing:antialiased}}
.ph{{position:absolute;overflow:hidden}} .ph>img{{width:100%;height:100%;object-fit:cover;display:block}} .ph>svg{{width:100%;height:100%;display:block}}
.own{{background:#10201F}} .bare{{background:color-mix(in srgb,var(--c) 72%,black);display:flex;align-items:center;justify-content:center}} .bare>svg{{height:46%;width:auto;fill:{GOLD}}}
.panel,.edge{{position:absolute;inset:0}} .panel{{background:var(--c)}} .edge{{background:{GOLD}}}
.txt{{position:absolute;display:flex;flex-direction:column}} .tag{{font-weight:600;color:{GOLD};line-height:1.3}}
.hook{{font-weight:780;font-stretch:80%;line-height:1.25;white-space:nowrap;display:flex;align-items:center;gap:.2em}} .ar{{height:.62em;flex:none;fill:{GOLD};margin-top:-.14em}}
.head{{font-weight:680;font-stretch:88%;line-height:1.3;text-wrap:balance}} .sub{{font-weight:420;line-height:1.42;text-wrap:pretty;color:#F1F5F3}}
.fix{{border:3px solid {GOLD};color:{GOLD};font-size:34px;font-weight:600;padding:8px 20px 4px;line-height:1.35;margin-bottom:18px}}
.row{{display:grid;align-items:baseline;border-top:2px solid rgba(255,255,255,.28)}} .q{{font-weight:650;color:{GOLD};line-height:1.35}} .a{{font-weight:520;line-height:1.42;text-wrap:pretty}}
.foot{{position:absolute;display:flex;align-items:center;gap:28px;font-weight:450;color:#E8EEEC;white-space:nowrap}} .foot svg{{height:1em;width:auto;filter:brightness(0) invert(1)}}
.cr{{position:absolute;background:rgba(0,0,0,.6);padding:6px 14px 2px;font-size:21px;line-height:1.35}}
.land{{fill:#22312F;stroke:#3A4F4C;stroke-width:1.2}} .state{{fill:#2E4441;stroke:#54756F;stroke-width:1.8}} .lit{{fill:var(--c);stroke:{GOLD};stroke-width:2.6}}
.small{{fill:#AFBDBA;font-size:29px;font-weight:500;text-anchor:middle}} .sea{{fill:#5E7774;font-size:27px;text-anchor:middle}}
.name{{fill:#fff;font-size:56px;font-weight:700;paint-order:stroke;stroke:{BG};stroke-width:9px;stroke-linejoin:round}} .halo{{fill:#fff;opacity:.2}} .pin{{fill:{GOLD};stroke:{BG};stroke-width:4}}
.chart{{width:100%;height:100%;display:flex;flex-direction:column;justify-content:center;gap:26px;padding:0 60px}} .unit{{font-size:32px;color:#C9D3D0}}
.bar{{display:grid;grid-template-columns:1fr auto;align-items:end;gap:6px 22px}} .bl{{font-size:36px;font-weight:500;line-height:1.3}} .bar b{{font-size:44px;font-weight:700;line-height:1.1;grid-column:2;grid-row:1}}
.bt{{grid-column:1/3;height:34px;display:block}} .bt i{{display:block;height:34px;background:#5B7773}} .bt i.max{{background:{GOLD}}}
"""
# the tall one keeps its words between y 250 and 1690: above and below, apps lay their own name and buttons over the picture
LAYOUT = {"wide": """body{width:1920px;height:1080px}.ph{left:760px;top:0;width:1160px;height:1080px}.own,.bare{padding-left:290px}
.edge{clip-path:polygon(0 0,892px 0,1052px 540px,892px 1080px,0 1080px)}.panel{clip-path:polygon(0 0,870px 0,1030px 540px,870px 1080px,0 1080px)}
.txt{left:84px;top:0;height:980px;width:810px;justify-content:center;gap:16px}.tag{font-size:40px;margin-bottom:18px}.hook{font-size:150px}.head{font-size:76px}.sub{font-size:48px;margin-top:14px;width:780px}
.foot{left:84px;bottom:44px;font-size:27px}.cr{right:0;bottom:0}""",
          "tall": """body{width:1080px;height:1920px}.ph{left:0;top:0;width:1080px;height:920px}.own,.bare{height:780px}
.edge{clip-path:polygon(0 756px,540px 866px,1080px 756px,1080px 1920px,0 1920px)}.panel{clip-path:polygon(0 772px,540px 882px,1080px 772px,1080px 1920px,0 1920px)}
.txt{left:64px;top:900px;width:952px}.tag{font-size:42px;margin-bottom:16px}.hook{font-size:150px}.head{font-size:72px}
.rows{margin-top:30px;display:grid;gap:22px}.row{grid-template-columns:300px 1fr;gap:20px;padding-top:22px}.q{font-size:42px}.a{font-size:47px}
.foot{left:64px;top:1730px;font-size:30px}.cr{left:0;top:664px}"""}
# the big line fits its width, then headline and text shrink together until they are clear of the bottom line, then the page is measured
JS = """
document.fonts.load('700 40px Anek','తెहिE').then(()=>document.fonts.ready).then(()=>document.readyState==='complete'?0:new Promise(r=>addEventListener('load',r))).then(()=>{
 const q=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)], size=e=>e?parseFloat(getComputedStyle(e).fontSize):0, W=innerWidth, H=innerHeight;
 const hook=q('.hook'), foot=q('.foot'), gap=()=>foot.getBoundingClientRect().top-q('.txt').lastElementChild.getBoundingClientRect().bottom, top=()=>q('.txt').firstElementChild.getBoundingClientRect().top;
 while(hook.scrollWidth>hook.clientWidth&&size(hook)>60)hook.style.fontSize=size(hook)-1+'px';
 while(foot.getBoundingClientRect().right>+document.body.dataset.foot&&size(foot)>18)foot.style.fontSize=size(foot)-.5+'px';
 for(let i=0;i<60&&(gap()<36||top()<50);i++)all('.head,.sub,.a,.q').forEach(e=>e.style.fontSize=size(e)*.985+'px');
 const over=all('.tag,.hook,.head,.sub,.a,.q,.fix,.foot,.cr,.bl').filter(e=>{const b=e.getBoundingClientRect();return e.scrollWidth>e.clientWidth+1||b.left<0||b.right>W+1||b.bottom>H+1});
 document.body.dataset.m=JSON.stringify({hook:size(hook),head:size(q('.head')),small:size(q('.a')||q('.sub')),gap:Math.round(gap()),top:Math.round(top()),over:over.map(e=>e.className),
  font:document.fonts.check('700 40px Anek')&&[...document.fonts].some(f=>f.status==='loaded'),photos:[...document.images].filter(i=>i.naturalWidth>0).length});
});
"""


def _logo() -> str:
    s = (BRAND / "LUXE_STUDIOS_wordmark.svg").read_text()
    letters = "".join(re.findall(r"<g .*?</g>", s, re.S)[:3])
    return f'<svg viewBox="50 50 760 200">{letters}</svg>'


def _keep(s: str) -> str:
    """A number stays on the same line as the word after it."""
    return re.sub(r"(?<=\d) (?=[^\W\d])", "\u00a0", s)


def cut(ph: dict, shape: str) -> tuple[float, float]:
    """Where to hold the photo, across and down as CSS wants it, so that the important part is in the middle of the part that stays visible, or as near as the photo allows."""
    w, h, mx, my = (1160, 1080, 700, 540) if shape == "wide" else (1080, 920, 540, 430)      # the frame, and the middle of what the colour leaves free
    with Image.open(ph["file"]) as im:
        k = max(w / im.width, h / im.height)
        pw, ph_ = im.width * k, im.height * k
    at = lambda want, whole, frame, mid: 50.0 if whole - frame < 1 else round(100 * min(1, max(0, (want / 100 * whole - mid) / (whole - frame))), 1)
    return at(ph.get("across", 50), pw, w, mx), at(ph.get("focus", 35), ph_, h, my)


ARROW = '<svg class="ar" viewBox="0 0 43 104"><path d="M4 4L39 52L4 100Z"/></svg>'


def subject(kind: str) -> tuple:
    return SUBJECT.get(kind, OTHER)


def _behind(d: dict, lang: str, shape: str) -> str:
    """The photo; without one our own map or chart; without those the LUXE arrow on plain colour."""
    ph, v, t = d.get("photo"), d["visual"], d["text"][lang]
    if ph:
        x, y = cut(ph, shape)
        return f'<div class="ph"><img src="{Path(ph["file"]).resolve().as_uri()}" alt="" style="object-position:{x}% {y}%"></div>'
    if v["kind"] == "map" and v["place"] in places():
        return f'<div class="ph own">{map_svg(v["place"], t["place"], lang, *((870, 1080) if shape == "wide" else (1080, 780)))}</div>'
    if v["kind"] == "chart" and len(v["bars"]) >= 2:
        return f'<div class="ph own">{chart_html(v["bars"], t["bar_names"], t["unit"])}</div>'
    return f'<div class="ph bare">{ARROW}</div>'


def page(d: dict, lang: str = "te", shape: str = "wide") -> str:
    """d: subject, text {te, hi, en: {hook, headline, line, points [{q, a} x 3], place, bar_names, unit, correction}}, visual, photo {file, credit, focus, across} or None, sources [str], at.
    One big line to remember, the headline, then one line (wide) or three short questions with answers (tall). The colour belongs to the subject, the arrow to the LUXE mark."""
    t, sub, n = d["text"][lang], subject(d["subject"]), list(LANGS).index(lang)
    hook = ARROW.join(f"<span>{escape(_keep(x.strip()))}</span>" for x in t["hook"].split("→"))
    fix = f'<p class="fix">{FIX[lang]}: {escape(t["correction"])}</p>' if t.get("correction") else ""
    rest = (f'<p class="sub">{escape(_keep(t["line"]))}</p>' if shape == "wide" else
            '<div class="rows">' + "".join(f'<div class="row"><p class="q">{escape(x["q"])}</p><p class="a">{escape(_keep(x["a"]))}</p></div>' for x in t["points"]) + "</div>")
    credit = f'<span class="cr">{PHOTO[lang]}: {escape(d["photo"]["credit"])}</span>' if d.get("photo") else ""
    csp = "default-src 'none'; font-src file:; img-src file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'"
    return (f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{csp}">'
            f'<style>{CSS.replace("FONT", (HERE / "fonts" / FONTS[lang]).as_uri())}{LAYOUT[shape]}</style><body style="--c:{sub[3]}" data-foot="{880 if shape == "wide" else 1016}">{_behind(d, lang, shape)}'
            f'<div class="edge"></div><div class="panel"></div><div class="txt">{fix}<p class="tag">{sub[n]}</p><div class="hook">{hook}</div><p class="head">{escape(_keep(t["headline"]))}</p>{rest}</div>'
            f'<div class="foot">{_logo()}<span>{SOURCE[lang]}: {escape(", ".join(d["sources"][:2]))}</span><span>{day(d["at"], lang)}</span></div>{credit}<script>{JS}</script></body></html>')


@lru_cache(1)
def browser() -> str:
    found = sorted((Path.home() / "Library/Caches/ms-playwright").glob("chromium_headless_shell-*/*/chrome-headless-shell"), key=lambda p: int(p.parts[-3].split("-")[-1]))
    if not found:
        raise RuntimeError("The browser that draws the news pictures is missing. Install it with: npx playwright install chromium-headless-shell")
    return str(found[-1])


def draw(d: dict, out: Path, lang: str = "te", shape: str = "wide") -> dict:
    """Writes one PNG and returns what the page measured about itself."""
    w, h = SIZES[shape]
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "post.html"
        p.write_text(page(d, lang, shape))
        base = [browser(), "--headless", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--force-device-scale-factor=1", f"--window-size={w},{h}",
                "--virtual-time-budget=4000", f"--user-data-dir={t}/profile"]
        shot = Path(t) / "post.png"
        subprocess.run([*base, f"--screenshot={shot}", p.as_uri()], capture_output=True, timeout=240, check=True)
        dom = subprocess.run([*base, "--dump-dom", p.as_uri()], capture_output=True, text=True, timeout=240, check=True).stdout
        m = re.search(r'data-m="([^"]*)"', dom)
        if not shot.exists() or not m:
            raise RuntimeError("The picture could not be drawn.")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(shot.read_bytes())
    return json.loads(m[1].replace("&quot;", '"').replace("&amp;", "&"))


def draw_all(d: dict, folder: Path) -> tuple[list[dict], Path]:
    """All six pictures, and one sheet that shows them together for the review page."""
    files = []
    for lang, name in LANGS.items():
        for shape in SIZES:
            to = folder / name / f"{shape} {'16x9' if shape == 'wide' else '9x16'}.png"
            files.append({"lang": lang, "shape": shape, "file": to, "measured": draw(d, to, lang, shape)})
    sheet = Image.new("RGB", (1920, 3 * 640 + 80), "#0E1414")
    for n, f in enumerate(files):
        with Image.open(f["file"]) as im:
            small = im.convert("RGB").resize((1138, 640) if f["shape"] == "wide" else (360, 640), Image.LANCZOS)
        sheet.paste(small, (201 if f["shape"] == "wide" else 1359, 20 + n // 2 * 660))
    to = folder / "all six.png"
    sheet.save(to)
    return files, to
