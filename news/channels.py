"""Where finished news will go one day: Instagram and YouTube. No account is connected, so everything here says so and refuses.

This file is the one door for posting. When the owner has connected an account, a sender is put into SENDERS and nothing else in the desk changes."""
from __future__ import annotations

import time
from collections.abc import Callable

from luxe import core

NAMES = {"instagram": "Instagram", "youtube": "YouTube"}
TAKES = {"instagram": ("post", "bulletin"), "youtube": ("bulletin",)}     # YouTube takes no picture posts from a program: news/POSTING.md
SENDERS: dict[str, Callable[[dict, dict], str]] = {}          # name -> send(item, version), gives the address of the post. Empty: nothing is connected
READY = "Ready, waiting for accounts"


def connected(name: str) -> bool:
    return name in SENDERS


def listing() -> list[dict]:
    return [{"id": k, "name": n, "connected": connected(k), "note": "Connected." if connected(k) else f"{n} is not connected yet. Posts stay ready in their folder."} for k, n in NAMES.items()]


def state(film_status: str) -> str:
    """One plain sentence. It says "posted" only for an item somebody marked as posted."""
    if film_status == "released":
        return "Posted"
    if film_status in ("in_reserve", "approved"):
        return READY if not SENDERS else "Ready to post"
    return {"planned": "Next in line", "writing": "Being written and checked", "producing": "The pictures are being made", "script_wait": "Waiting for you", "final_wait": "Waiting for you",
            "expired": "Left out", "rejected": "Pulled back", "blocked": "Stopped by a check"}.get(film_status, film_status)


def post(db, film_id: int, name: str) -> str:
    """Posts one finished item. Refuses unless it passed everything and the account is connected."""
    if name not in NAMES:
        raise core.Refused("This channel is not known.")
    f = db.one("SELECT * FROM films WHERE id=?", film_id)
    if not f or f["kind"] not in ("post", "bulletin"):
        raise core.Refused("Only a news item can be posted here.")
    if f["status"] != "in_reserve":
        raise core.Refused("This item is already posted." if f["status"] == "released" else "This item is not ready to post.")
    if f["kind"] == "bulletin" and f["due"] and time.strftime("%Y-%m-%d %H:%M") < f["due"]:
        raise core.Refused(f"This bulletin goes out at {f['due'][-5:]}, not before.")
    if f["kind"] not in TAKES[name]:
        raise core.Refused(f"{NAMES[name]} does not take picture posts from a program. Post it by hand from its folder.")
    if not connected(name):
        raise core.Refused(f"{NAMES[name]} is not connected yet, so nothing was posted. The item is ready in its folder.")
    v = db.one("SELECT * FROM versions WHERE film_id=? AND kind='final' ORDER BY number DESC LIMIT 1", film_id)
    address = SENDERS[name](f, v)
    if not address:
        raise core.Refused(f"{NAMES[name]} did not confirm the post, so it is not marked as posted.")
    core.mark_released(db, film_id)
    return address
