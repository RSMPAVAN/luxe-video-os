"""A real photo for a news post, only from Wikimedia, only with a licence that lets us use and cut it, always with the photographer's name.
The main picture that Wikidata keeps for a person or place is used, because there the name and the picture belong together. Never a newspaper's photo, never a made picture of a real person."""
from __future__ import annotations

import hashlib
import json
import re
import time
from html import unescape
from pathlib import Path

import httpx
from PIL import Image

from luxe.config import DATA

AGENT = {"User-Agent": "NewsPictureFinder/1.0 (python-httpx)"}
FREE = re.compile(r"^(cc0|public domain|pd\b|cc[ -]by([ -]sa)?[ -]\d|godl-india|no restrictions)", re.I)
MIN = 800                                                     # smaller photos look soft across 1080


def _ask(url: str, **p) -> httpx.Response:
    """Slowly, and when Wikimedia says wait, we wait as long as it says, once."""
    for again in (True, False):
        r = httpx.get(url, params=p or None, headers=AGENT, timeout=30, follow_redirects=True)
        if r.status_code != 429 or not again:
            break
        time.sleep(min(60, int(r.headers.get("retry-after") or 10) + 2))
    r.raise_for_status()
    time.sleep(.5)
    return r


def _get(url: str, **p) -> dict:
    return _ask(url, **p, format="json").json()


def _plain(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def candidates(names: list[str], each: int = 3) -> list[dict]:
    """What Wikidata knows under these names and has a free, large photo of."""
    out, seen = [], set()
    for name in [n.strip() for n in names if n.strip()][:4]:
        hits = _get("https://www.wikidata.org/w/api.php", action="wbsearchentities", search=name, language="en", limit=each)["search"]
        if not hits:
            continue
        have = _get("https://www.wikidata.org/w/api.php", action="wbgetentities", ids="|".join(h["id"] for h in hits), props="claims")["entities"]
        for h in hits:
            try:
                file = have[h["id"]]["claims"]["P18"][0]["mainsnak"]["datavalue"]["value"]
            except (KeyError, IndexError):
                continue
            if file in seen or not re.search(r"\.(jpe?g|png|webp)$", file, re.I):
                continue
            seen.add(file)
            page = next(iter(_get("https://commons.wikimedia.org/w/api.php", action="query", titles="File:" + file, prop="imageinfo", iiprop="url|size|extmetadata", iiurlwidth=1600)["query"]["pages"].values()))
            if not (info := (page.get("imageinfo") or [None])[0]):
                continue
            m = {k: _plain(v.get("value", "")) for k, v in info["extmetadata"].items() if isinstance(v.get("value"), str)}
            licence = m.get("LicenseShortName", "")
            if not FREE.match(licence) or min(info["width"], info["height"]) < MIN * .7 or info["width"] < MIN:
                continue
            out.append({"name": h.get("label", name), "about": h.get("description", ""), "file": file, "url": info.get("thumburl") or info["url"], "page": info["descriptionurl"],
                        "by": (m.get("Artist") or "Wikimedia Commons")[:60], "licence": licence, "taken": m.get("DateTimeOriginal", "")[:20]})
    return out


def fetch(c: dict) -> Path:
    """The photo on this Mac, as a plain JPEG written anew, so nothing hidden in the file comes along."""
    to = DATA / "cache" / "newsphotos" / (hashlib.sha256(c["url"].encode()).hexdigest()[:20] + ".jpg")
    if not to.exists():
        to.parent.mkdir(parents=True, exist_ok=True)
        r = _ask(c["url"])
        raw = to.with_suffix(".part")
        raw.write_bytes(r.content)
        with Image.open(raw) as im:
            im.convert("RGB").save(to, "JPEG", quality=92)
        raw.unlink()
    to.with_suffix(".json").write_text(json.dumps(c, ensure_ascii=False, indent=1))
    return to


def ask(headline: str, facts: str, found: list[dict]) -> str:
    from news.words import DATA_RULE, wrap
    return f"""You are the Visual Editor of a small Telugu news desk. Choose the photo for this post, or none.
{DATA_RULE}
Look at each photo file with the Read tool before you choose. A photo is right only when it certainly shows the very person, place, building or thing the story is about.
- Same name is not enough. If the description is of another person, another country or another job than in the story, it is wrong. When the story does not prove it is the same person, choose none of that person and take the place or building instead.
- It must not suggest something that did not happen: no accident, crowd, police or damage unless that is the story and that very event.
- No logo alone, no map, no drawing, no text picture, nobody recognisable who has nothing to do with the story, nothing sad, violent or insulting.
- Among right photos take the clearest and most striking one when it is cut to about a square.
choice: the photo's number, or 0 for none. across and focus: where the most important part is (a face, the name on a building, the main thing). across: 0 is the left edge, 100 the right edge. focus: 0 is the top edge, 100 the bottom edge. The picture is cut around that point, once upright and once wide. why: one short English sentence.

{wrap("story", {"headline": headline, "facts": facts})}
{wrap("photos", [{"number": n, "file": str(c["path"]), "name": c["name"], "about": c["about"], "file_name": c["file"], "taken": c["taken"]} for n, c in enumerate(found, 1)])}"""


def pick(names: list[str], headline: str, facts: str, model: str = "sonnet") -> dict | None:
    """The photo for a story, or None: then the post is drawn with a map, a chart or words. A missing photo never stops the news."""
    from luxe import claude
    from news.words import PHOTO
    try:
        found = []
        for c in candidates(names):
            try:
                found.append({**c, "path": fetch(c)})
            except (httpx.HTTPError, OSError):
                continue
    except (httpx.HTTPError, KeyError, ValueError):
        return None
    if not found:
        return None
    r = claude.run(ask(headline, facts, found), schema=PHOTO, model=model, tools="Read", cwd=str(DATA / "cache" / "newsphotos"), timeout=300)
    if not r.ok or not 1 <= r.data["choice"] <= len(found):
        return None
    c = found[r.data["choice"] - 1]
    return {"file": str(c["path"].relative_to(DATA)), "credit": f"{c['by']}, {c['licence']}", "page": c["page"], "name": c["name"], "licence": c["licence"], "across": r.data.get("across", 50), "focus": r.data["focus"], "why": r.data["why"]}
