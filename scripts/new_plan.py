"""Sets the old plan aside and starts the daily plan of docs/00_BIBLE.md. Nothing is deleted, and it can be undone.

  .venv/bin/python scripts/new_plan.py 2026-12-29     the old plan goes on hold, the daily plan starts on this day
  .venv/bin/python scripts/new_plan.py --undo         the old plan comes back as it was"""
import sys

from luxe.core import Refused
from luxe.db import DB
from luxe.wings import daily

if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
    sys.exit(__doc__)
try:
    print(daily.undo_plan(DB()) if sys.argv[1] == "--undo" else daily.start_plan(DB(), sys.argv[1]))
except Refused as e:
    sys.exit(str(e))
