from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("LUXE_DATA", ROOT / "data"))
BRAND = ROOT / "brand"


def load(name: str) -> dict:
    return yaml.safe_load((ROOT / "config" / f"{name}.yaml").read_text()) or {}


LIMITS = load("limits")
STAGING = os.environ.get("LUXE_STAGING") == "1"      # a test copy: no Claude, no paid call, nothing can be marked as posted
if STAGING:
    LIMITS.update(film_limit_usd=0.0, day_limit_usd=0.0, month_limit_usd=0.0)
MODE = os.environ.get("LUXE_MODE", "local")            # local: this Mac only. online: behind Google's sign-in, see luxe/ops/access.py


def version() -> str:
    """The name of the release folder the app runs from, or "work copy"."""
    p = ROOT / "VERSION"
    return p.read_text().strip() if p.is_file() else "work copy"
if MODE not in ("local", "online"):
    raise RuntimeError("LUXE_MODE is local or online")   # a typing mistake must not open the door
