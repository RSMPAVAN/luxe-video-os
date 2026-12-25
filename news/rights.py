"""May we show this picture? Plain code, for posts and bulletins. A picture without a known source and a free licence is refused.

Three kinds are allowed: our own drawing, a photo with a free licence and its photographer's name, and an official release of a government office that allows it."""
from __future__ import annotations

from urllib.parse import urlsplit

from news.photo import FREE

OWN = {"map", "chart", "plain", "anchor", "card"}             # everything our own code draws
PLACES = ("commons.wikimedia.org", "upload.wikimedia.org")    # the only place photos are taken from today
OFFICES = ("pib.gov.in", "isro.gov.in", "nasa.gov")           # offices whose own terms allow the use of their releases with their name


def own(kind: str, what: str = "") -> dict:
    return {"kind": "own", "drawn_as": kind, "what": what or f"our own {kind}"}


def of_photo(p: dict) -> dict:
    """The record that news/photo.py keeps of a photo."""
    return {"kind": "photo", "what": p.get("name", ""), "source": p.get("page", ""), "licence": p.get("licence", ""), "credit": p.get("credit", "")}


def _at(link: str, places: tuple) -> bool:
    u = urlsplit(link or "")
    return u.scheme == "https" and any((u.hostname or "") == x or (u.hostname or "").endswith("." + x) for x in places)


def problem(r: dict | None) -> str:
    """Why this picture may not be used, or "" when it may."""
    if not r or r.get("kind") not in ("own", "photo", "official"):
        return "a picture came without a note of where it is from"
    name = r.get("what") or "a picture"
    if r["kind"] == "own":
        return "" if r.get("drawn_as") in OWN else f"{name}: it is not known who drew it"
    if not r.get("source"):
        return f"{name}: no source"
    if not (r.get("credit") or "").strip():
        return f"{name}: the maker is not named"
    if r["kind"] == "official":
        return "" if _at(r["source"], OFFICES) else f"{name}: not from an office that allows the use of its releases"
    if not FREE.match(r.get("licence") or ""):
        return f"{name}: no free licence ({r.get('licence') or 'none given'})"
    return "" if _at(r["source"], PLACES) else f"{name}: not from Wikimedia, the only place we take photos from"


def row(records: list[dict]) -> dict:
    """One line for the list of checks. No pictures at all is a fault too: then nobody has noted them."""
    bad = [x for x in map(problem, records) if x] if records else ["no picture was noted"]
    kinds = [(r or {}).get("kind") for r in records]
    return {"check": "copyright", "ok": not bad, "value": "; ".join(bad) or f"{kinds.count('own')} drawn by us, {len(kinds) - kinds.count('own')} with a free licence or an official release"}
