"""The feed tester. Opens every candidate address from this Mac and writes the result into feeds.yaml.

    python -m news.feeds
"""
from __future__ import annotations

import json
import time
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import httpx

from news.collector import AGENT, client, parse
from news.db import HERE, feeds

KEEP = ("id", "outlet", "url", "lang", "group", "terms", "terms_note", "area", "official", "every", "format")


def robots_ok(h: httpx.Client, url: str) -> bool:
    p = urlsplit(url)
    try:
        r = h.get(f"{p.scheme}://{p.netloc}/robots.txt")
    except httpx.HTTPError:
        return True
    if r.status_code != 200 or "<html" in r.text[:500].lower():
        return True
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp.can_fetch(AGENT, url)


def test(h: httpx.Client, f: dict, now: float) -> dict:
    out = {"works": False, "items": 0, "per_day": None, "checked": time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), "note": ""}
    if not robots_ok(h, f["url"]):
        return {**out, "note": "robots.txt asks automatic readers to stay away"}
    try:
        r = h.get(f["url"])
    except httpx.HTTPError as e:
        return {**out, "note": f"Could not be opened: {type(e).__name__}"}
    if r.status_code != 200:
        return {**out, "note": f"Refused or missing: HTTP {r.status_code}"}
    items = parse(f, r.content, now)
    out["items"] = len(items)
    if not items:
        return {**out, "note": "Opens, but it is not a feed or it is empty"}
    dated = sorted(x["at"] for x in items if x["at"] < now)
    if not dated:
        return {**out, "works": True, "note": "Gives no times. The time we first see an item is used"}
    age = (now - dated[-1]) / 3600
    if len(dated) > 1:
        out["per_day"] = round(len(dated) / max((dated[-1] - dated[0]) / 86400, 1 / 24), 1)
    if age > 7 * 24:
        return {**out, "note": f"Opens, but the newest item is {age / 24:.0f} days old"}
    return {**out, "works": True, "note": f"Newest item {age:.1f} hours old"}


def main() -> None:
    now, rows = time.time(), feeds()
    with client() as h, ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda f: test(h, f, now), rows))
    p = HERE / "feeds.yaml"
    head = p.read_text().split("feeds:\n")[0]
    line = lambda d: "- {" + ", ".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in d.items()) + "}\n"
    p.write_text(head + "feeds:\n" + "".join(line({**{k: f[k] for k in KEEP if k in f}, **r}) for f, r in zip(rows, results)))
    for f, r in zip(rows, results):
        print(f"{'ok ' if r['works'] else 'NO '} {f['terms']:9}{f['id']:18}{r['items']:5} {r['per_day'] or '':>7}  {r['note']}")


if __name__ == "__main__":
    main()
