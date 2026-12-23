"""Finds real portraits of a historical person that we are allowed to use, and keeps where each came from.

Source: Wikimedia Commons, which holds museum scans with their licence. Google Images is not used as a source: most pictures
there belong to someone. Only public domain, CC0, CC BY and CC BY-SA pass. People who died less than 100 years ago are refused
here: they need an approval file (CLAUDE.md rule 6)."""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

AGENT = "LuxeVideoOS/0.1 (private film research tool)"
GOOD = re.compile(r"^(public domain|pd\b|cc0|cc by(-sa)? \d|no restrictions)", re.I)
NEVER = {"Q9458": "Muhammad is never pictured."}          # out of respect; gods are not people and do not pass the human check


class Refused(Exception):
    pass


_last = [0.0]


def fetch(url: str, timeout: float = 60) -> bytes:
    """One request at a time with a gap. If the site says wait, we wait as long as it says."""
    for attempt in range(4):
        time.sleep(max(0, _last[0] + 1.5 - time.time()))
        _last[0] = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == 3:
                raise
            wait = e.headers.get("Retry-After") or ""
            time.sleep(min(300, int(wait) if wait.isdigit() else 20 * (attempt + 1)))
    raise AssertionError


def get(base: str, **q) -> dict:
    return json.loads(fetch(f"{base}?{urllib.parse.urlencode({**q, 'format': 'json', 'maxlag': 5})}"))


def _year(claims: dict, prop: str) -> int | None:
    for c in claims.get(prop, []):
        t = c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("time", "")
        if m := re.match(r"([+-]\d+)-", t):
            return int(m.group(1))
    return None


def person(name: str) -> dict:
    """The person in Wikidata, with the dates that decide whether we may show them."""
    api = "https://www.wikidata.org/w/api.php"
    for hit in get(api, action="wbsearchentities", search=name, language="en", limit=6)["search"]:
        e = get(api, action="wbgetentities", ids=hit["id"], props="claims|labels|descriptions", languages="en")["entities"][hit["id"]]
        c = e["claims"]
        if "Q5" not in [x["mainsnak"].get("datavalue", {}).get("value", {}).get("id") for x in c.get("P31", [])]:
            continue
        if hit["id"] in NEVER:
            raise Refused(NEVER[hit["id"]])
        died = _year(c, "P570")
        if died is None or died > date.today().year - 100:
            raise Refused(f"{hit.get('label', name)} is living or died less than 100 years ago. An approval file is needed.")
        first = lambda p: [x["mainsnak"]["datavalue"]["value"] for x in c.get(p, []) if "datavalue" in x["mainsnak"]]
        return {"id": hit["id"], "name": e["labels"]["en"]["value"], "about": e.get("descriptions", {}).get("en", {}).get("value", ""), "born": _year(c, "P569"),
                "died": died, "main_images": first("P18"), "category": (first("P373") or [None])[0]}
    raise Refused(f"No historical person called {name} was found.")


def candidates(p: dict, limit: int = 40) -> list[dict]:
    api, text = "https://commons.wikimedia.org/w/api.php", lambda m, k: re.sub(r"<[^>]+>|\s+", " ", html.unescape(m.get(k, {}).get("value", ""))).strip()
    info = {"action": "query", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1600}
    pages = {}
    if p["main_images"]:
        pages.update(get(api, **info, titles="|".join("File:" + f for f in p["main_images"][:5]))["query"]["pages"])
    main = {"File:" + f for f in p["main_images"]}
    inside: set[str] = set()                              # filed under this person by Commons editors
    if p["category"]:
        top = "Category:" + p["category"]
        subs = [x["title"] for x in get(api, action="query", list="categorymembers", cmtitle=top, cmtype="subcat", cmlimit=100)["query"]["categorymembers"]]
        for cat in [top, *[x for x in subs if re.search(r"portrait|painting|miniature|statue|sculpture|depiction|in art", x, re.I)][:6]]:
            got = get(api, **info, generator="categorymembers", gcmtitle=cat, gcmtype="file", gcmlimit=limit).get("query", {}).get("pages", {})
            pages.update(got)
            inside |= {g["title"] for g in got.values()}
    for q in (f'intitle:"{p["name"]}" portrait', f'"{p["name"]}" painting OR sculpture OR miniature'):
        pages.update(get(api, **info, generator="search", gsrnamespace=6, gsrlimit=limit, gsrsearch=q + " filetype:bitmap").get("query", {}).get("pages", {}))
    out = []
    for g in pages.values():
        i = (g.get("imageinfo") or [None])[0]
        if not i or i["mime"] not in ("image/jpeg", "image/png", "image/tiff") or min(i["width"], i["height"]) < 500:
            continue
        m = i["extmetadata"]
        lic, title = text(m, "LicenseShortName"), g["title"]
        if not GOOD.match(lic) or (title not in main | inside and p["name"].split()[0].lower() not in (title + text(m, "ImageDescription")).lower()):
            continue
        words = (title + " " + text(m, "ImageDescription")).lower()
        if re.search(r"\b(coin|map|tomb|fort|signature|inscription|manuscript page|letter|stamp|plaque|book cover|film|actor)\b", words) and title not in main:
            continue
        old = re.search(r"\b(1[0-8]\d\d)\b", text(m, "DateTimeOriginal"))
        near = abs(int(old.group(1)) - p["died"]) if old else 999
        out.append({"years_from_life": near, "title": title.removeprefix("File:"), "main": title in main, "licence": lic, "author": text(m, "Artist")[:160], "date": text(m, "DateTimeOriginal")[:80],
                    "about": text(m, "ImageDescription")[:300], "page": i["descriptionurl"], "url": i.get("thumburl") or i["url"], "size": [i["width"], i["height"]]})
    return sorted(out, key=lambda x: (not x["main"], x["years_from_life"] > 60, not re.search("portrait", x["title"] + x["about"], re.I), x["years_from_life"], -min(x["size"])))


def collect(name: str, out: Path, n: int = 8) -> dict:
    p = person(name)
    out.mkdir(parents=True, exist_ok=True)
    keep, failed = [], []
    for c in candidates(p):
        if len(keep) == n:
            break
        f = out / f"{len(keep) + 1:02d}.{'png' if '.png' in c['url'].lower()[-5:] else 'jpg'}"
        try:
            f.write_bytes(fetch(c["url"]))
        except OSError as e:
            failed.append(f"{c['title']}: {e}")
            continue
        keep.append({**c, "file": f.name})
    data = {"person": p, "portraits": keep, "failed": failed, "note": "Portraits are the painter's view. The film's notes say the 3D face is our interpretation."}
    (out / "references.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    return data


if __name__ == "__main__":
    d = collect(sys.argv[1], Path(sys.argv[2]))
    print(d["person"]["name"], d["person"]["born"], d["person"]["died"], d["person"]["about"])
    print("failed:", len(d["failed"]), d["failed"][:3])
    for x in d["portraits"]:
        print(x["file"], x["licence"], "|", x["title"][:70], "|", x["date"][:30], "|", x["author"][:40])
