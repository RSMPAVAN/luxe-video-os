"""Copies the owner's character sheets into the app's private data. The repository is public, so a sheet never goes into it.

    .venv/bin/python scripts/import_characters.py            shows what would be copied
    .venv/bin/python scripts/import_characters.py --go       copies it

The originals are only read. Nothing is approved here: every sheet waits for the owner's yes in the character library."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Matched by looking at the pictures. "Potta Man Character Design Sheet.png" is NOT here on purpose: it shows another man, with a
# Charminar shirt and round glasses. The owner approved Chill Bro, with the yellow hoodie. The two extra copies with (1) are the same files.
SHEETS = {
    "dog": "CHARECTERS/Adorable Indian Street Dog Character Sheet.png",
    "cat": "CHARECTERS/Calico Cat Expression Sheet.png",
    "cow": "CHARECTERS/Cow and Buffalo Character Sheets.png",
    "buffalo": "CHARECTERS/Cow and Buffalo Character Sheets.png",
    "potta_man": "AI VIDEO OS PLANNING/LUXE Video OS Handover/Chill Bro character sheet@2x.png",
    "reviewer": "CHARECTERS/Telugu Movie Reviewer Character Sheet.png",
    "news_anchor": "CHARECTERS/Professional News Anchor in Teal Studio.png",
    "nithya": "CHARECTERS/South Asian Saree Portrait Reference Sheet.png",
}


def run(db, base: Path, go: bool) -> list[tuple[str, str]]:
    from luxe import core
    from luxe.wings import characters
    out = []
    for who, name in SHEETS.items():
        p = base / name
        if not p.is_file():
            out.append((who, f"not found: {p}"))
        elif not go:
            out.append((who, f"would copy {p.name}"))
        else:
            try:
                characters.add_sheet(db, who, p.read_bytes())
                out.append((who, f"copied {p.name}"))
            except core.Refused as e:
                out.append((who, str(e)))
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--go", action="store_true", help="really copy")
    a.add_argument("--from", dest="base", type=Path, default=Path(__file__).resolve().parents[3], help="the folder AI VIDEO OS")
    x = a.parse_args()
    db = None
    if x.go:
        from luxe.db import DB
        db = DB()
    for who, what in run(db, x.base, x.go):
        print(f"{who:12} {what}")
