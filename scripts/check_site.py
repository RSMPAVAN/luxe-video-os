"""Checks the built website. Ends with an error when something is wrong, so a publishing step can never go past it.

    .venv/bin/python scripts/check_site.py              is the draft sound?
    .venv/bin/python scripts/check_site.py --release    may it be published? Refuses while anything still needs the owner."""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
EMPTY = "OWNER TO FILL"
MUST = ["index.html", "shows/index.html", "brands/index.html", "privacy/index.html", "terms/index.html", "404.html", "500.html", "sitemap.xml", "robots.txt", "_headers",
        "favicon.svg", "favicon.ico", "apple-touch-icon.png", "logo.png", "wordmark.svg"]
CLAIMS = r"watch now|now streaming|live now|trusted by|our clients|award|subscribers|\bmillion\b|\d\s*\+\s*(videos|brands|clients|views)|rated \d|testimonial"
PRIVATE = r"127\.0\.0\.1|localhost|:8899|/api/|Users/"
PAGE_KB, PICTURE_KB, FIRST_KB = 14, 120, 200                  # the text of a page fits in the first answer of a server; a page opens in a few seconds on a slow phone line


class Page(HTMLParser):
    def __init__(self, text: str):
        super().__init__()
        self.tags, self.ids, self.words, self.json, self.title, self._in = [], set(), [], [], "", []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        self.ids.add(a.get("id"))
        if tag in ("title", "script", "style"):
            self._in.append(tag)

    def handle_endtag(self, tag):
        if self._in and self._in[-1] == tag:
            self._in.pop()

    def handle_data(self, d):
        where = self._in[-1] if self._in else ""
        if where == "title":
            self.title += d
        elif where == "script":
            self.json.append(d)
        elif not where:
            self.words.append(d)

    def all(self, tag):
        return [a for t, a in self.tags if t == tag]

    def meta(self, name):
        return next((a.get("content", "") for a in self.all("meta") if name in (a.get("name"), a.get("property"))), "")


def check(out: Path, cfg: dict, release: bool) -> list[str]:
    bad = [f"{f} is missing." for f in MUST if not (out / f).is_file()]
    if bad:
        return bad
    base = "https://luxe-studios.invalid" if EMPTY in cfg["domain"] else cfg["domain"].rstrip("/")
    pages = {p.relative_to(out).as_posix(): Page(p.read_text()) for p in sorted(out.rglob("*.html"))}
    titles, films = [], 0

    def target(link: str) -> Path:
        p = unquote(urlparse(link).path).lstrip("/")
        return out / (p + "index.html" if not p or p.endswith("/") else p)

    for name, p in pages.items():
        say = lambda t, n=name: bad.append(f"{n}: {t}")       # noqa: B023 - used at once
        raw, words = (out / name).read_text(), " ".join(p.words)
        status = name in ("404.html", "500.html")
        titles.append(p.title)
        if not 5 < len(p.title) <= 65:
            say("the title is empty or too long for a search result.")
        if not status and not 50 <= len(p.meta("description")) <= 170:
            say("the description must have 50 to 170 letters.")
        if len(p.all("h1")) != 1 or len(p.all("main")) != 1 or not (p.all("html")[0].get("lang")):
            say("needs one main heading, one main part and a language.")
        levels = [int(t[1]) for t, _ in p.tags if re.fullmatch(r"h[1-6]", t)]
        if any(b > a + 1 for a, b in zip(levels, levels[1:])):
            say("a heading level is skipped.")
        if any("alt" not in a or not a.get("width") or not a.get("height") for a in p.all("img")):
            say("a picture has no description or no size.")
        if any(a.get("type") != "application/ld+json" for a in p.all("script")) or p.all("iframe") or p.all("form") or re.search(r"<\w+[^>]*\son\w+=|\sstyle=", raw):
            say("scripts, frames, forms and inline styles are not allowed. The privacy policy promises no tracking.")
        # -- links and files
        links = [a.get("href", "") for t in ("a", "link") for a in p.all(t) if a.get("rel") != "canonical"]
        files = [a["src"] for a in p.all("img")] + [s.split()[0] for t in ("img", "source") for a in p.all(t) for s in a.get("srcset", "").split(",") if s.strip()]
        for f in files:
            if not f.startswith("/") or not target(f).is_file():
                say(f"the picture {f} is not part of this website.")
            elif target(f).stat().st_size > PICTURE_KB * 1000:
                say(f"the picture {f} is larger than {PICTURE_KB} KB.")
        for h in links:
            u = urlparse(h)
            if u.scheme == "mailto" or (u.scheme == "https" and h in {v["url"] for v in cfg["videos"]}):
                continue
            t = out / name if h.startswith("#") else target(h)
            if u.scheme or not t.is_file():
                say(f"the link {h} leads nowhere, or to another website.")
            elif u.fragment and u.fragment not in pages[t.relative_to(out).as_posix()].ids:
                say(f"the link {h} leads to a place that is not on that page.")
        # -- weight on a slow network
        text = len(gzip.compress(raw.encode()))
        now = text + sum(len(gzip.compress(target(a["href"]).read_bytes())) for a in p.all("link") if a.get("rel") == "stylesheet")
        eager = sum(target(s).stat().st_size for a in p.all("img") if a.get("loading") != "lazy" for s in [a["src"]] if target(s).is_file())
        if text > PAGE_KB * 1000 or now + eager > FIRST_KB * 1000:
            say(f"too heavy for a slow network ({text // 1000} KB of text, {(now + eager) // 1000} KB before it can be read).")
        # -- honest words
        if m := re.search(CLAIMS, words, re.I):
            say(f"“{m[0]}” is a claim that nothing here proves.")
        if cfg["videos"] and re.search(r"nothing has been released", words, re.I):
            say("it says that nothing has been released, but there are released videos.")
        if m := re.search(PRIVATE, raw):
            say(f"“{m[0]}” belongs to the private studio, not to the public website.")
        if any("/files/" in f for f in files) and "AI label: the pictures" not in words:
            say("the pictures are made with AI and have no AI label.")
        if release and status is False and p.meta("robots"):
            say("this is a draft that tells search engines to stay away. Build it with --release.")
        if status:
            if "noindex" not in p.meta("robots"):
                say("an error page must not be listed by search engines.")
            continue
        # -- for search engines, link previews and assistants
        address = "/" + name.removesuffix("index.html")
        if [a["href"] for a in p.all("link") if a.get("rel") == "canonical"] != [base + address] or p.meta("og:url") != base + address:
            say("its own address is wrong or missing.")
        pic = target(p.meta("og:image"))
        if not p.meta("og:image").startswith(base) or not pic.is_file() or Image.open(pic).size != (1200, 630):
            say("needs a preview picture of 1200 x 630.")
        try:
            graph = {}
            for x in json.loads(p.json[0])["@graph"]:
                graph.setdefault(x["@type"], []).append(x)
        except (IndexError, KeyError, ValueError):
            say("its structured data cannot be read.")
            continue
        if not {"Organization", "WebSite"} <= set(graph):
            say("Organization or WebSite is missing in the structured data.")
        seen = re.sub(r"\s+", " ", words)
        for q in (q for f in graph.get("FAQPage", []) for q in f["mainEntity"]):
            if q["name"] not in seen or q["acceptedAnswer"]["text"] not in seen:
                say(f"the question “{q['name']}” is in the data but not on the page.")
        films += len(graph.get("VideoObject", []))
    if len(set(titles)) != len(titles):
        bad.append("Two pages have the same title.")

    # -- real videos only
    for v in cfg["videos"]:
        if any(not v.get(k) for k in ("name", "description", "cover", "date", "url", "embed")) or not all(str(v[k]).startswith("https://") for k in ("url", "embed")):
            bad.append("A video needs a name, description, cover, date and its https links.")
        elif v["date"][:10] > date.today().isoformat():
            bad.append(f"“{v['name']}” is listed as a video, but its date is in the future.")
    if films != len(cfg["videos"]):
        bad.append("The structured data and the list of released videos do not match.")
    # -- whole website
    places = re.findall(r"<loc>(.*?)</loc>", (out / "sitemap.xml").read_text())
    if sorted(places) != sorted(base + "/" + n.removesuffix("index.html") for n in pages if n not in ("404.html", "500.html")):
        bad.append("sitemap.xml does not list exactly the public pages.")
    robots, head = (out / "robots.txt").read_text(), (out / "_headers").read_text()
    if release and ("Disallow: /" in robots or f"Sitemap: {base}/sitemap.xml" not in robots):
        bad.append("robots.txt still keeps search engines away, or does not name the sitemap.")
    if not release and "Disallow: /" not in robots:
        bad.append("A draft must keep search engines away.")
    if "default-src 'none'" not in head or "immutable" not in head or "set-cookie" in head.lower():
        bad.append("_headers must have the security rules and the caching rules, and never a cookie.")
    if not release:
        return bad

    # -- what only the owner can settle
    bad += [f"The owner must fill in “{k}” in site/site.json." for k, v in cfg.items() if isinstance(v, str) and (EMPTY in v or not v.strip())]
    if EMPTY not in cfg["domain"] and not re.fullmatch(r"https://[a-z0-9-]+(\.[a-z0-9-]+)+/?", cfg["domain"]):
        bad.append("The web address must look like https://name.com.")
    if EMPTY not in cfg["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cfg["email"]):
        bad.append("The email address is not complete.")
    if cfg["legal_texts_checked"] is not True:
        bad.append("The privacy policy and the terms are drafts. The owner must have them checked and set legal_texts_checked to true.")
    if any(EMPTY in f.read_text() or ".invalid" in f.read_text() for f in out.rglob("*") if f.suffix in (".html", ".xml", ".txt")):
        bad.append("A place that the owner must fill is still visible in the built pages.")
    return bad


def report(out: Path, cfg: dict, release: bool) -> int:
    bad = check(out, cfg, release)
    print("\n".join(bad) if bad else ("The website may be published." if release else "The draft is sound. It is not published, and not ready to be."))
    return 1 if bad else 0


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--release", action="store_true")
    a.add_argument("--out", type=Path, default=ROOT / "site/public")
    a = a.parse_args()
    sys.exit(report(a.out, json.loads((ROOT / "site/site.json").read_text()), a.release))
