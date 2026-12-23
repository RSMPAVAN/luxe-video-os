"""A copy of the database, scripts and show books every day. The last fourteen are kept."""
from __future__ import annotations

import sqlite3
import time
import zipfile
from pathlib import Path

from luxe.config import DATA, ROOT
from luxe.db import DB

KEEP = 14


def folder() -> Path:
    # next to the project, not inside it: outside the .nosync folder it is also copied to iCloud, when that is on
    p = DATA.parent.parent / "backups" if DATA == ROOT / "data" else DATA / "backups"
    p.mkdir(parents=True, exist_ok=True)
    return p


def listing() -> list[dict]:
    return [{"name": p.name, "at": p.stat().st_mtime, "mb": round(p.stat().st_size / 1e6, 1)} for p in sorted(folder().glob("luxe_*.zip"), reverse=True)]


def run(db: DB) -> Path:
    name = folder() / f"luxe_{time.strftime('%Y-%m-%d')}.zip"
    copy, part = DATA / ".backup.db", name.with_suffix(".part")
    copy.unlink(missing_ok=True)
    src, dst = db.connect(), sqlite3.connect(copy)
    src.backup(dst)                                      # safe while the app is working
    good = dst.execute("PRAGMA integrity_check").fetchone()[0]
    dst.close()
    src.close()
    if good != "ok":
        raise RuntimeError("the database copy is damaged")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(copy, "luxe.db")
        for p in DATA.glob("films/*/script_v*.json"):
            z.write(p, p.relative_to(DATA))
        for d in ("shows", "config", "crew"):
            for p in (ROOT / d).rglob("*"):
                if p.is_file():
                    z.write(p, f"{d}/{p.relative_to(ROOT / d)}")
    copy.unlink()
    part.replace(name)
    for old in listing()[KEEP:]:
        (folder() / old["name"]).unlink()
    return name


def due() -> bool:
    b = listing()
    return not b or time.strftime("%Y-%m-%d") not in b[0]["name"]
