"""A copy of the database, scripts and show books every day. The last fourteen are kept, each one is opened and checked, and scripts/restore.py brings one back."""
from __future__ import annotations

import json
import logging
import os
import shutil
import sqlite3
import tempfile
import time
import zipfile
from pathlib import Path

from luxe.config import DATA, LIMITS, ROOT
from luxe.db import DB

KEEP = int(LIMITS.get("backups_keep", 14))
TABLES = ("films", "versions", "approvals", "steps", "calendar_rows", "comments")     # compared between the live studio and its copy
log = logging.getLogger("luxe")


def folder() -> Path:
    # next to the project, not inside it: outside the .nosync folder it is also copied to iCloud, when that is on.
    # resolve(): a release folder has only a link to the data, and the copies belong next to the real one
    p = DATA.resolve().parent.parent / "backups" if DATA == ROOT / "data" else DATA / "backups"
    p.mkdir(parents=True, exist_ok=True)
    return p


def second() -> Path | None:
    s = str(LIMITS.get("backup_second_folder") or "").strip()
    return Path(s).expanduser() if s else None


def listing() -> list[dict]:
    return [{"name": p.name, "at": p.stat().st_mtime, "mb": round(p.stat().st_size / 1e6, 1)} for p in sorted(folder().glob("luxe_*.zip"), reverse=True)]


def counts(db_file: Path) -> dict[str, int]:
    c = sqlite3.connect(f"{Path(db_file).resolve().as_uri()}?mode=ro", uri=True)
    try:
        if (said := c.execute("PRAGMA integrity_check").fetchone()[0]) != "ok":
            raise RuntimeError(f"the database copy is damaged: {said[:200]}")
        return {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    finally:
        c.close()


def check(path: Path) -> dict[str, int]:
    """Opens the finished file, as a restore would, and counts what is inside."""
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory(prefix="luxe-check-") as t:
        if bad := z.testzip():
            raise RuntimeError(f"{bad} in the backup is damaged")
        return counts(Path(z.extract("luxe.db", t)))


def run(db: DB) -> Path:
    name = folder() / f"luxe_{time.strftime('%Y-%m-%d')}.zip"
    copy, part = DATA / ".backup.db", name.with_suffix(".part")
    copy.unlink(missing_ok=True)
    src, dst = db.connect(), sqlite3.connect(copy)
    try:
        src.backup(dst)                                  # safe while the app is working
    finally:
        dst.close()
        src.close()
    before = counts(copy)
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(copy, "luxe.db")
        for p in DATA.glob("films/*/script_v*.json"):
            z.write(p, p.relative_to(DATA))
        for d in ("shows", "config", "crew"):
            for p in (ROOT / d).rglob("*"):
                if p.is_file():
                    z.write(p, f"{d}/{p.relative_to(ROOT / d)}")
        z.writestr("backup.json", json.dumps({"at": time.time(), "counts": before}))
    copy.unlink()
    if check(part) != before:                            # only a copy that opens may take the place of an older one
        raise RuntimeError("the backup does not hold the same number of items as the studio")
    part.replace(name)
    for old in listing()[KEEP:]:
        (folder() / old["name"]).unlink()
    _second(name)
    return name


def _second(name: Path) -> None:
    """The same file in a second place. A disk that is not connected must not spoil the first copy: an alert says it."""
    if not (to := second()):
        return
    try:
        if not to.parent.exists():                       # never create a folder where a disk should be
            raise OSError("the disk is not connected")
        to.mkdir(exist_ok=True)
        shutil.copy2(name, to / f"{name.name}.part")
        os.replace(to / f"{name.name}.part", to / name.name)
        for old in sorted(to.glob("luxe_????-??-??.zip"), reverse=True)[KEEP:]:
            old.unlink()
    except OSError as e:
        log.warning("the second backup was not made: %s", e)


def due() -> bool:
    b = listing()
    return not b or time.strftime("%Y-%m-%d") not in b[0]["name"]
