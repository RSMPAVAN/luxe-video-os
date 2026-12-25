"""Builds the public website from site/ into site/public/. It publishes nothing.

    .venv/bin/python scripts/build_site.py              a draft: search engines are told to stay away
    .venv/bin/python scripts/build_site.py --release    the same without that, and only if scripts/check_site.py finds nothing

The characters come from data/characters, which is never put on GitHub. Without them (a fresh copy) the pages are built without pictures."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SITE, BRAND, ART = ROOT / "site", ROOT / "brand", ROOT / "data/characters"
EMPTY = "OWNER TO FILL"                                       # scripts/check_site.py refuses a release while one of these is left
PAGES = {"index": "/", "shows": "/shows/", "brands": "/brands/", "privacy": "/privacy/", "terms": "/terms/"}
NAV = [("/shows/", "Shows"), ("/brands/", "For brands"), ("/brands/#contact", "Contact")]
# name: file, part of it (left, top, right, bottom) or None, how wide it is shown
PICTURES = {
    "house": ("farm_house/outside.png", None, "(max-width: 860px) 45vw, 243px"),
    "potta": ("potta_man/3d_front.png", None, "(max-width: 860px) 45vw, 260px"),
    "dog": ("dog.png", (485, 0, 745, 325), "(max-width: 620px) 45vw, 122px"),
    "cat": ("cat.png", (103, 0, 363, 325), "(max-width: 620px) 45vw, 122px"),
    "cow": ("cow_and_buffalo.png", (264, 580, 524, 905), "(max-width: 620px) 45vw, 122px"),
    "buffalo": ("cow_and_buffalo.png", (839, 28, 1031, 268), "(max-width: 620px) 45vw, 122px"),
    "reviewer": ("reviewer/sheet.png", (1220, 2, 1670, 380), "(max-width: 860px) 90vw, 528px"),
}
SMALL = 300
esc = lambda t: html.escape(str(t), quote=True)


def shown(v: str) -> str:
    return f"<mark>{esc(v)}</mark>" if EMPTY in v else esc(v)


def pictures(out: Path, art: Path) -> dict:
    """Each picture in two widths and three formats. The name holds a part of its content, so a browser may keep it for a year."""
    made = {}
    for name, (file, part, sizes) in PICTURES.items():
        if not (art / file).exists():
            continue
        im = Image.open(art / file).convert("RGB")
        im = im.crop(part) if part else im
        sets, last = {"avif": [], "webp": [], "jpg": []}, ""
        for w in sorted({min(SMALL, im.width), im.width}):
            one = im.resize((w, round(im.height * w / im.width)), Image.Resampling.LANCZOS)
            tag = hashlib.sha256(one.tobytes()).hexdigest()[:10]
            for ext, how in (("avif", {"quality": 60, "speed": 8}), ("webp", {"quality": 78, "method": 6}), ("jpg", {"quality": 80, "optimize": True, "progressive": True})):
                f = out / "files" / f"{name}-{w}-{tag}.{ext}"
                one.save(f, **how)
                sets[ext].append(f"/files/{f.name} {w}w")
                last = f"/files/{f.name}"
        made[name] = {"sets": sets, "sizes": sizes, "size": im.size, "jpg": last}
    return made


def picture(p: dict | None, alt: str, first: bool) -> str:
    if not p:
        return ""
    src = "".join(f'<source type="image/{t}" srcset="{", ".join(p["sets"][t])}" sizes="{p["sizes"]}">' for t in ("avif", "webp"))
    how = 'fetchpriority="high"' if first else 'loading="lazy" decoding="async"'
    return (f'<picture>{src}<img src="{p["jpg"]}" srcset="{", ".join(p["sets"]["jpg"])}" sizes="{p["sizes"]}" width="{p["size"][0]}" height="{p["size"][1]}" '
            f'alt="{esc(alt)}" {how}></picture>')


def og(out: Path, name: str, words: str, art: Path) -> str:
    """The picture that WhatsApp, X or LinkedIn shows with a link."""
    im = Image.new("RGB", (1200, 630), "#0E1414")
    logo = Image.open(BRAND / "LUXE_logo_colour_transparent.png").convert("RGBA")
    logo = logo.crop(logo.getbbox())
    logo.thumbnail((460, 220))
    house, potta = (art / PICTURES[n][0] for n in ("house", "potta"))
    x, real = 650, False
    for p in (house, potta):
        if p.exists():
            a = Image.open(p).convert("RGB")
            a = a.resize((275, round(a.height * 275 / a.width)))
            im.paste(a, (x, 70))
            real = True
        x += 275
    im.paste(logo, (90, 170), logo)
    d = ImageDraw.Draw(im)
    font = next((ImageFont.truetype(f, 46) for f in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
                 if Path(f).exists()), None) or ImageFont.load_default(46)
    d.text((90, 440), words, font=font, fill="#ECEDEE")
    if real:
        d.text((650, 578), "AI label: pictures made with AI", font=font.font_variant(size=22), fill="#A6ABB1")
    im.save(out / "og" / f"{name}.jpg", quality=84, optimize=True)
    return f"/og/{name}.jpg"


def data(cfg: dict, base: str, meta: dict, address: str, questions: list) -> list[dict]:
    """What search engines and AI assistants read. Only things that are true and visible on the website."""
    org = {"@type": "Organization", "@id": base + "/#studio", "name": cfg["name"], "url": base + "/", "description": cfg["description"], "logo": base + "/logo.png"}
    if EMPTY not in cfg["email"]:
        org["email"] = cfg["email"]
    if EMPTY not in cfg["legal_name"]:
        org["legalName"] = cfg["legal_name"]
    if cfg["profiles"]:
        org["sameAs"] = cfg["profiles"]
    page = {"@type": "FAQPage" if questions else "WebPage", "@id": base + address + "#page", "url": base + address, "name": meta["title"], "description": meta["description"],
            "inLanguage": "en", "isPartOf": {"@id": base + "/#website"}}
    if questions:
        page["mainEntity"] = [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in questions]
    out = [org, {"@type": "WebSite", "@id": base + "/#website", "url": base + "/", "name": cfg["name"], "inLanguage": "en", "publisher": {"@id": base + "/#studio"}}, page]
    if address == "/":
        out += [{"@type": "VideoObject", "name": v["name"], "description": v["description"], "thumbnailUrl": base + v["cover"], "uploadDate": v["date"],
                 "url": v["url"], "embedUrl": v["embed"], "inLanguage": "te", "publisher": {"@id": base + "/#studio"}} for v in cfg["videos"]]
    return out


def films(videos: list) -> str:
    if not videos:
        return ""
    return '<section><h2>Watch</h2><ul class="films">' + "".join(
        f'<li><a href="{esc(v["url"])}" rel="noopener"><img src="{esc(v["cover"])}" width="640" height="360" alt="" loading="lazy"><h3>{esc(v["name"])}</h3></a>'
        f'<p class="quiet">{esc(v["description"])}</p></li>' for v in videos) + "</ul></section>"


def build(out: Path, cfg: dict, release: bool, art: Path = ART) -> Path:
    if out.exists():                                          # only ever the folder this script made
        if not (out / ".made-by-build-site").exists():
            raise SystemExit(f"{out} was not made by this script. Nothing was changed.")
        shutil.rmtree(out)
    for d in (out, out / "files", out / "og"):
        d.mkdir(parents=True)
    (out / ".made-by-build-site").write_text("")
    base = "https://luxe-studios.invalid" if EMPTY in cfg["domain"] else cfg["domain"].rstrip("/")
    asked, pics, layout = json.loads((SITE / "questions.json").read_text()), pictures(out, art), (SITE / "layout.html").read_text()

    css = re.sub(r"/\*.*?\*/", "", (SITE / "style.css").read_text(), flags=re.S)
    css = re.sub(r"\s*\n\s*", "\n", css).strip()
    css_file = f"/files/style-{hashlib.sha256(css.encode()).hexdigest()[:10]}.css"
    (out / css_file[1:]).write_text(css)
    shutil.copy(BRAND / "LUXE_STUDIOS_wordmark.svg", out / "wordmark.svg")
    shutil.copy(BRAND / "LUXE_STUDIOS_icon.svg", out / "favicon.svg")
    icon = Image.open(BRAND / "LUXE_app_icon.png").convert("RGBA")
    icon.resize((48, 48), Image.Resampling.LANCZOS).save(out / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    flat = Image.new("RGB", icon.size, "#0E1414")
    flat.paste(icon, (0, 0), icon)
    for name, w in (("apple-touch-icon", 180), ("logo", 512)):
        flat.resize((w, w), Image.Resampling.LANCZOS).save(out / f"{name}.png", optimize=True)
    shutil.copy(SITE / "_headers", out / "_headers")

    mail = cfg["email"]
    fill = {
        "legal_name": shown(cfg["legal_name"]), "address": shown(cfg["address"]), "court_city": shown(cfg["court_city"]), "legal_date": esc(cfg["legal_texts_date"]),
        "email": shown(mail) if EMPTY in mail else f'<a href="mailto:{esc(mail)}">{esc(mail)}</a>',
        "contact": shown(mail) if EMPTY in mail else f'<a class="btn main" href="mailto:{esc(mail)}?subject=Brand%20video">{esc(mail)}</a>',
        "state": "Our films are out. The newest ones are on the start page." if cfg["videos"] else "We are preparing the first episodes. Nothing has been released yet.",
        "legalnote": "" if cfg["legal_texts_checked"] else "<p><mark>Draft. The owner should have this text checked by a lawyer before it is published.</mark></p>",
        "videos": films(cfg["videos"]), "css": css_file,
        "ailabel": '<p class="ailabel">AI label: the pictures on this page are made with AI.</p>' if pics else ""}

    for src in sorted((SITE / "pages").glob("*.html")):
        first, body = src.read_text().split("\n", 1)
        meta, name = json.loads(first), src.stem
        status, address = meta.get("status", False), PAGES.get(name, f"/{name}.html")
        # a third text is the answer from the day the first film is out
        questions = [(q[0], q[-1] if cfg["videos"] else q[1]) for q in asked.get(meta.get("questions", ""), [])]
        body = re.sub(r"\{\{picture:(\w+):([^:}]+)(:first)?\}\}", lambda m: picture(pics.get(m[1]), m[2], bool(m[3])), body)
        body = body.replace("{{questions}}", '<section class="questions"><h2>Questions</h2><div>' + "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in questions) + "</div></section>")
        # empty frames look broken: without the characters the text stands alone
        body = re.sub(r'<div class="(frames|cast|one|one wide)">\s*</div>', "", body)
        social = canonical = json_ld = ""
        if not status:
            canonical = f'<link rel="canonical" href="{base}{address}">\n'
            pic = og(out, name, meta["og"], art)
            social = "".join(f'<meta property="{k}" content="{esc(v)}">\n' for k, v in (
                ("og:type", "website"), ("og:site_name", cfg["name"]), ("og:title", meta["title"]), ("og:description", meta["description"]), ("og:url", base + address),
                ("og:image", base + pic), ("og:image:width", 1200), ("og:image:height", 630), ("og:image:alt", f"{cfg['name']}: {meta['og']}"))) + '<meta name="twitter:card" content="summary_large_image">\n'
            graph = {"@context": "https://schema.org", "@graph": data(cfg, base, meta, address, questions)}
            json_ld = '<script type="application/ld+json">' + json.dumps(graph, ensure_ascii=False).replace("<", "\\u003c") + "</script>\n"
        nav = "".join(f'<li><a href="{h}"{" aria-current=page" if h == address else ""}>{t}</a></li>' for h, t in NAV)
        page = layout.replace("{{body}}", body)
        for k, v in {**fill, "title": esc(meta["title"]), "description": esc(meta["description"]), "nav": nav, "canonical": canonical, "social": social, "data": json_ld,
                     "robots": "" if release and not status else '<meta name="robots" content="noindex">\n'}.items():
            page = page.replace("{{" + k + "}}", v)
        if left := re.findall(r"\{\{.*?\}\}", page):
            raise SystemExit(f"{src.name}: nothing fills {left}")
        to = out / (f"{name}.html" if status or name == "index" else f"{name}/index.html")
        to.parent.mkdir(exist_ok=True)
        to.write_text(re.sub(r"\n\s*\n+", "\n", page))

    today = date.today().isoformat()
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"<url><loc>{base}{a}</loc><lastmod>{today}</lastmod></url>\n" for a in PAGES.values()) + "</urlset>\n")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n" if release else "# A draft. Not for search engines.\nUser-agent: *\nDisallow: /\n")
    return out


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--release", action="store_true")
    a.add_argument("--out", type=Path, default=SITE / "public")
    a = a.parse_args()
    cfg = json.loads((SITE / "site.json").read_text())
    build(a.out, cfg, a.release)
    sys.path.insert(0, str(Path(__file__).parent))
    import check_site
    failed = check_site.report(a.out, cfg, a.release)
    if failed and a.release:                                  # a refused release must not lie around looking like a finished one
        build(a.out, cfg, False)
        print("Nothing is released. The folder holds a draft again.")
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
