"""Which steps an item needs. The core never names a format: it asks here."""
from __future__ import annotations

import yaml

from luxe import greybox, pace, story
from luxe import production as film
from luxe.config import ROOT
from luxe.wings import brand, encounter, movies
from news import bulletin, post

ENGINES = {"greybox": greybox, "explainers": story, "animals": story, "potta_man": story, "movie_reviews": movies, "podcasts": encounter, "brand": brand,
           "news": post, "news_bulletin": bulletin}


def all_packs() -> list[dict]:
    return [{"id": p.parent.name, **yaml.safe_load(p.read_text())} for p in sorted((ROOT / "packs").glob("*/pack.yaml"))]


def _engine(f: dict):
    """f comes from core.film(), which adds the show's format."""
    e = ENGINES.get(f.get("format"))
    if not e:
        raise RuntimeError("This show is not ready for production yet")
    return e


def writing(f: dict) -> list:
    return _engine(f).WRITING


def rewriting(f: dict) -> list:
    """The research is kept, only the script is written again."""
    e = _engine(f)
    return getattr(e, "REWRITING", [s for s in e.WRITING if s[0] != "research"])


def fact_check(f: dict) -> list:
    """The steps that check an edited script. Empty for a test show, which has no real facts."""
    return getattr(_engine(f), "FACT_CHECK", [])


def too_long(f: dict, script: dict) -> str:
    """One sentence if the voices of this show cannot say the script in time. Only for shows whose voices are known."""
    if getattr(ENGINES.get(f.get("format")), "PRODUCTION", None) != film.STEPS:
        return ""
    return pace.too_long(script["lines"], pace.look(f), story.pack(f).get("seconds", [0, None])[1])


def production(f: dict, rework: bool = False) -> list:
    return _engine(f).PRODUCTION


def agent(db, f: dict, s: dict):
    if s["name"] == "shorten":                                # the same for every show that uses production.py
        return film.shorten(db, f, s)
    return _engine(f).agent(db, f, s)


def work(db, f: dict, s: dict) -> dict:
    return _engine(f).work(db, f, s)


def finish(c, f: dict) -> None:
    if c.execute("SELECT 1 FROM steps WHERE film_id=? AND round=? AND name='shorten'", (f["id"], f["round"])).fetchone():
        return film.shortened(c, f)
    _engine(f).finish(c, f)
