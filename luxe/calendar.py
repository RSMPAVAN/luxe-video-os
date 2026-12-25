"""Reads the owner's calendar, lists problems before accepting it, and starts films in time."""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime

from luxe import core, packs
from luxe.config import LIMITS
from luxe.db import DB, event

COLUMNS = ("date", "show", "topic", "language", "platforms", "notes")
# Rows of a plan that was set aside (luxe/wings/daily.py). They stay in the table and can come back.
HELD = "SELECT row_id FROM on_hold WHERE undone IS NULL AND row_id IS NOT NULL"
PLATFORMS = {"instagram", "youtube", "whatsapp", "facebook", "x", "linkedin"}


def read(name: str, data: bytes) -> list[dict]:
    try:
        if name.lower().endswith((".xlsx", ".xlsm")):
            from openpyxl import load_workbook
            table = [["" if v is None else v for v in r] for r in load_workbook(io.BytesIO(data), read_only=True, data_only=True).active.iter_rows(values_only=True)]
        else:
            table = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    except Exception as e:  # noqa: BLE001
        raise core.Refused("This file could not be read. Save it as CSV or Excel and try again.") from e
    table = [r for r in table if any(str(v).strip() for v in r)]
    head = [str(h).strip().lower() for h in table[0]] if table else []
    if missing := [c for c in ("date", "show", "language", "platforms") if c not in head]:
        raise core.Refused(f"These columns are missing: {', '.join(missing)}.")
    out = []
    for r in table[1:]:
        d = {c: "" for c in COLUMNS}
        for h, v in zip(head, r):
            if h in d:
                d[h] = v.strftime("%Y-%m-%d") if isinstance(v, (datetime, date)) else str(v).strip()
        out.append(d)
    return out


def check(db: DB, rows: list[dict], today: date | None = None) -> list[dict]:
    today = today or date.today()
    shows = {s["name"].lower(): s for s in db.all("SELECT * FROM shows")}
    status = {p["id"]: p for p in packs.all_packs()}
    taken = {(r["date"], r["show"]) for r in db.all(f"SELECT date, show FROM calendar_rows WHERE sample=0 AND id NOT IN({HELD})")}
    topics = {r["topic"].lower() for r in db.all(f"SELECT topic FROM calendar_rows WHERE topic<>'' AND sample=0 AND id NOT IN({HELD})")}
    out, dates, seen = [], set(), set()
    for r in rows:
        r, bad = {c: str(r.get(c) or "").strip() for c in COLUMNS}, []
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["date"]):
                raise ValueError
            if date.fromisoformat(r["date"]) < today:
                bad.append("This date is in the past.")
            show_id = (shows.get(r["show"].lower()) or {"id": r["show"].lower()})["id"]
            if (r["date"], show_id) in dates | taken:
                bad.append("This show already has a film on this date.")
            dates.add((r["date"], show_id))
        except ValueError:
            bad.append("Write the date like 2027-01-15.")
        s = shows.get(r["show"].lower())
        pack = status.get(s["format"]) if s else next((p for p in status.values() if p["name"].lower() == r["show"].lower()), None)
        if not s and not pack:
            bad.append(f"There is no show called {r['show'] or '(empty)'}.")
        elif pack and pack["status"] == "coming_soon":
            bad.append("This format is coming soon. It cannot be planned yet.")
        elif not s or pack["status"] != "ready":
            bad.append("This show is not set up yet.")
        t = r["topic"].lower()
        if t and (t in seen or t in topics):
            bad.append("This topic was already used.")
        seen.add(t)
        langs = [x.strip().capitalize() for x in re.split(r"[+,/]", r["language"]) if x.strip()]
        if not langs or set(langs) - {"Telugu", "English"}:
            bad.append("Language must be Telugu, English or Telugu+English.")
        r["language"] = "+".join(langs) or r["language"]
        ps = [x.strip() for x in re.split(r"[+,/]", r["platforms"]) if x.strip()]
        if not ps or {p.lower() for p in ps} - PLATFORMS:
            bad.append("Platforms can be Instagram, YouTube, WhatsApp, Facebook, X or LinkedIn.")
        if r["notes"].lower().startswith("example row"):
            bad.append("This is an example row. Delete it.")
        out.append({**r, "problems": bad})
    return out


def accept(db: DB, rows: list[dict]) -> int:
    checked = check(db, rows)
    if any(r["problems"] for r in checked) or not checked:
        raise core.Refused("Some rows still have problems. Fix or remove them first.")
    ids = {s["name"].lower(): s["id"] for s in db.all("SELECT * FROM shows")}
    with db.tx() as c:
        for r in checked:
            c.execute("INSERT INTO calendar_rows(date,show,topic,languages,platforms,notes) VALUES(?,?,?,?,?,?)",
                      (r["date"], ids[r["show"].lower()], r["topic"], r["language"], r["platforms"], r["notes"]))
        event(c, None, f"calendar accepted, {len(checked)} rows")
    return len(checked)


def plan(db: DB) -> int:
    """Starts films by date, up to three written at once. Films that wait for the owner do not count, and neither do films in production:
    a picture or voice engine that waits for hours must not stop tomorrow's screenplays."""
    from luxe.wings import daily
    n = 0
    with db.tx() as c:
        busy = c.execute("SELECT COUNT(*) FROM films f WHERE kind='film' AND status='writing' "
                         "AND EXISTS(SELECT 1 FROM steps s WHERE s.film_id=f.id AND s.round=f.round AND s.status IN('queued','running'))").fetchone()[0]
        rows = c.execute("SELECT r.*, s.format FROM calendar_rows r JOIN shows s ON s.id=r.show WHERE r.sample=0 AND r.date BETWEEN date('now','localtime') AND date('now','localtime',?) "
                         f"AND NOT EXISTS(SELECT 1 FROM films f WHERE f.row_id=r.id) AND r.id NOT IN({HELD}) ORDER BY r.date", (f"+{LIMITS['write_ahead_days']} days",)).fetchall()
        for r in rows:
            if busy + n >= LIMITS["parallel_films"]:
                break
            if r["format"] not in packs.ENGINES or not daily.may_start(c, r):
                continue
            f = core.new_film(c, kind="film", show=r["show"], title=r["topic"] or "Topic to choose", due=r["date"], row_id=r["id"],
                              language="te" if "Telugu" in r["languages"] else "en")
            core.start_round(c, f, "writing", packs.writing(core.film(c, f)), new_round=False)
            n += 1
    return n
