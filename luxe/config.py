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
