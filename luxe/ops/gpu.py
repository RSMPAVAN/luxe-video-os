"""The graphics cards: the one in this Mac, and the machine rented on Colab. Only reads. An unknown value is null."""
from __future__ import annotations

import json
import re
import subprocess
import time

from luxe import config

LOST = 180                                                    # a rented machine writes a sign of life every 20 s; after this it is not trusted


def _run(*a: str) -> str:
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def mac() -> dict:
    t, mem = _run("ioreg", "-r", "-d", "1", "-c", "IOAccelerator"), _run("sysctl", "-n", "hw.memsize").strip()
    n = lambda key: int(m[1]) if (m := re.search(rf'"{re.escape(key)}"\s*=\s*(\d+)', t)) else None
    name = re.search(r'"model"\s*=\s*"([^"]+)"', t)
    used, free = n("In use system memory"), re.search(r"free percentage:\s*(\d+)", _run("memory_pressure", "-Q"))
    return {"name": name[1] if name else "This Mac", "busy": n("Device Utilization %"), "memory_gb": round(used / 2**30, 1) if used is not None else None,
            "of_gb": round(int(mem) / 2**30) if mem.isdigit() else None, "mac_memory_free": int(free[1]) if free else None}


def _json(line: str) -> dict:
    try:
        d = json.loads(line)
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def colab(now: float | None = None) -> dict:
    """state: working, lost (it should work but gives no sign), check (it may still run and cost units), off, never."""
    now, base = now or time.time(), config.DATA / "motion"
    log, live = base / "units.jsonl", base / "live.json"
    runs = [d for x in (log.read_text().splitlines()[-200:] if log.is_file() else []) if (d := _json(x)).get("at")]
    last = runs[-1] if runs else None
    now_ = _json(live.read_text()) if live.is_file() else {}
    out = {"state": "off" if runs else "never", "sentence": "No machine is rented." if runs else "No machine was rented yet.", "machine": None, "job": None, "since": None, "made": None, "total": None,
           "units_now": None, "units_most": None, "limit_film": config.LIMITS.get("motion_units_per_film"),
           "runs": [{"at": r["at"], "job": r.get("job"), "machine": r.get("machine"), "units": r.get("units_at_most"), "ended": str(r.get("ended") or "")[:200], "given_back": bool(r.get("stopped"))} for r in runs[::-1][:8]]}
    if now_.get("seen"):
        lost = now - now_["seen"] > LOST
        out.update(state="lost" if lost else "working", machine=now_.get("machine"), job=now_.get("job"), since=now_.get("since"), made=now_.get("made"), total=now_.get("total"),
                   units_now=round((now - now_["since"]) / 3600 * now_["rate"], 1), units_most=now_.get("most"),
                   sentence="The rented machine gives no sign of life. Look in Colab whether it still runs, and stop it there." if lost else f"{now_.get('made')} of {now_.get('total')} shots are made.")
    elif last and last.get("machine") and not last.get("stopped"):
        out.update(state="check", sentence="The last machine did not confirm that it was given back. Look in Colab whether it still runs, and stop it there.")
    return out


def cards() -> dict:
    return {"mac": mac(), "colab": colab()}
