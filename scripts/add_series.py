"""Adds series to the calendar. Running it twice adds nothing twice. It never starts a film: the app does that, and the owner approves every script and film.

  .venv/bin/python scripts/add_series.py                 every packs/<format>/series/<id>.yaml
  .venv/bin/python scripts/add_series.py tenali          one of them, or a series the weekly report proposed"""
import sys

from luxe import scout
from luxe.db import DB

db, ready = DB(), {p["id"]: p for p in scout.plans()}
for i in sys.argv[1:] or ready:
    new = scout.add(db, ready[i]) if i in ready else scout.accept(db, i)
    print(f"{i}: {len(new)} new, {new[0]} to {new[-1]}" if new else f"{i}: nothing new")
