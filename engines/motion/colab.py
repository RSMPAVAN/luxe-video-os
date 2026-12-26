"""The Mac's side: sends pictures to one Colab machine, brings every finished shot home at once, and always gives the machine back.

python engines/motion/colab.py <folder>    folder/job.json {"items": [{id, prompt, w, h, frames, seed}]} and folder/in/<id>.png. Results in folder/out.
A shot that is already home is not made again."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).parent
UNITS_PER_HOUR = 20.0                                        # used only when Colab does not tell its real rate: never counts too little
MACHINES = (("--gpu", "A100", "--high-mem"), ("--gpu", "G4"), ("--gpu", "H100"), ("--gpu", "A100"))   # Google often has none of one kind free
# Google may think for minutes before it gives a card. The tool itself hangs up after 120 s, and a request that is cut off never gets one.
ANSWER, PATIENCE = 540, 1200                                 # seconds: for one answer, and for one kind of machine with the tool's own second try
EXE = shutil.which("colab") or str(Path.home() / ".local/bin/colab")


def colab(*a: str, timeout: float = 600) -> subprocess.CompletedProcess:
    try:
        return subprocess.run([EXE, *a], capture_output=True, text=True, timeout=timeout,
                              env={**os.environ, "COLAB_CLI_REQUEST_TIMEOUT": str(ANSWER)})
    except subprocess.TimeoutExpired as e:
        return subprocess.CompletedProcess(e.cmd, 124, "", f"no answer in {timeout:g} s")


def home(d: Path, i: str) -> bool:
    m, v = d / f"{i}.json", d / f"{i}.mp4"
    return m.exists() and v.exists() and json.loads(m.read_text())["sha256"] == hashlib.sha256(v.read_bytes()).hexdigest()


def busy(live: Path) -> bool:
    """True if another program that still runs is using a machine."""
    if not live.exists():
        return False
    pid = json.loads(live.read_text()).get("pid")
    if not pid or pid == os.getpid():
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def lost(folder: Path, live: Path, call) -> float:
    """The app was stopped while a machine ran, so nobody wrote down its units or gave it back. That is done now. Gives the units that belong to this film."""
    if not live.exists():
        return 0.0
    x = json.loads(live.read_text())
    if x.get("name"):
        call("stop", "-s", x["name"])
    units = round(min(x["most"], max(0.0, time.time() - x["since"]) / 3600 * x["rate"]), 2)
    with open(folder.parent / "units.jsonl", "a") as f:
        f.write(json.dumps({"at": time.time(), "job": x["job"], "machine": x["machine"], "units_at_most": units, "ended": "the app was stopped", "stopped": True}) + "\n")
    live.unlink(missing_ok=True)
    return units if x["job"] == folder.name else 0.0


def run(folder: Path, max_units: float, call=colab, sleep=time.sleep, say=print) -> dict:
    job, out, tmp = json.loads((folder / "job.json").read_text()), folder / "out", folder / ".work"
    out.mkdir(exist_ok=True)
    tmp.mkdir(exist_ok=True)
    todo = [x for x in job["items"] if not home(out, x["id"])]
    if not todo:
        return {"made": 0, "left": [], "units_at_most": 0, "ended": "nothing to do"}
    pack = tmp / "job.tar.gz"
    with tarfile.open(pack, "w:gz") as t:
        b = json.dumps({"items": todo}).encode()
        n = tarfile.TarInfo("job.json")
        n.size = len(b)
        t.addfile(n, io.BytesIO(b))
        t.add(HERE / "worker.py", "worker.py")
        for x in todo:
            t.add(folder / "in" / f"{x['id']}.png", f"in/{x['id']}.png")
    name, t0, ended, stopped, rate, machine = f"luxe-motion-{int(time.time())}", time.time(), "unknown", False, UNITS_PER_HOUR, None
    kinds = MACHINES[(k := job.get("skip", 0) % len(MACHINES)):] + MACHINES[:k]

    live = folder.parent / "live.json"                        # for the control room: this machine runs now and costs units
    if busy(live):
        return {"machine": None, "made": 0, "left": [x["id"] for x in todo], "units_at_most": 0, "ended": "another job uses the graphics card now"}
    max_units -= lost(folder, live, call)
    if max_units < 4:
        return {"machine": None, "made": 0, "left": [x["id"] for x in todo], "units_at_most": 0, "ended": "the units for this film are used"}

    def alive() -> None:
        live.write_text(json.dumps({"seen": time.time(), "since": t0, "name": name, "pid": os.getpid(), "machine": machine, "job": folder.name, "rate": rate, "most": max_units,
                                    "total": len(todo), "made": sum(home(out, x["id"]) for x in todo)}))

    def must(*a, **k):
        r = call(*a, **k)
        if r.returncode:
            raise RuntimeError(f"colab {a[0]}: {(r.stderr or r.stdout).strip()[-400:]}")

    def fetch(remote: str) -> Path | None:
        p = tmp / Path(remote).name
        p.unlink(missing_ok=True)
        return p if call("download", "-s", name, f"/content/job/{remote}", str(p)).returncode == 0 and p.exists() else None

    try:
        for m in kinds:
            r = call("new", "-s", name, *m, timeout=PATIENCE)
            if r.returncode == 0:
                machine = m[1]
                break
        if not machine:
            orphan = re.search(r"Active assignments:\s*([1-9]\d*)", call("usage").stdout or "")      # given to us after we hung up: it would cost units
            raise RuntimeError(f"{'A MACHINE MAY STILL RUN on Colab, look there. ' if orphan else ''}no graphics card is free on Colab now: {(r.stderr or r.stdout).strip()[-200:]}")
        t0 = time.time()
        if k := re.search(r"Usage rate:\s*([\d.]+)", call("usage").stdout or ""):
            rate = float(k[1]) or rate
        alive()
        hard = int(max_units / rate * 3600) - 420             # hand-back is inside the limit too
        (tmp / "start.py").write_text((HERE / "start.py").read_text().replace("@HARD@", str(hard)))
        say(f"{machine}, {rate} units per hour, stops after {hard // 60} minutes at the latest")
        must("upload", "-s", name, str(pack), "/content/job.tar.gz")
        must("exec", "-s", name, "--timeout", "180", "-f", str(tmp / "start.py"))
        seen = time.time()
        while True:
            sleep(20)
            if log := fetch("run.log"):
                seen = time.time()
                log.replace(out / "run.log")
            end = fetch("exit.txt")
            for x in todo:
                if not home(out, x["id"]) and fetch(f"out/{x['id']}.json") and fetch(f"out/{x['id']}.mp4") and home(tmp, x["id"]):
                    (tmp / f"{x['id']}.mp4").replace(out / f"{x['id']}.mp4")
                    (tmp / f"{x['id']}.json").replace(out / f"{x['id']}.json")
                    say(f"home: {x['id']}")
            alive()
            if end:
                ended = end.read_text().strip()
                break
            if time.time() - t0 > hard + 300 or time.time() - seen > 600:
                ended = "time limit" if time.time() - t0 > hard + 300 else "lost contact"
                break
    except RuntimeError as e:
        ended = str(e)
    finally:
        for wait in (5, 15, 0):
            if call("stop", "-s", name).returncode == 0 or name not in (call("sessions").stdout or name):
                stopped = True
                break
            sleep(wait)
        live.unlink(missing_ok=True)
        units = round((time.time() - t0) / 3600 * rate, 2) if machine else 0.0
        with open(folder.parent / "units.jsonl", "a") as f:
            f.write(json.dumps({"at": time.time(), "job": folder.name, "machine": machine, "units_at_most": units, "ended": ended, "stopped": stopped}) + "\n")
    left = [x["id"] for x in todo if not home(out, x["id"])]
    return {"machine": machine, "made": len(todo) - len(left), "left": left, "units_at_most": units, "ended": ended, "stop_confirmed": stopped}


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve(), float(sys.argv[2])), indent=1))
