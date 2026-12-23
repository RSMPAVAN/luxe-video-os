"""The Mac's side: sends pictures to one Colab machine, brings every finished shot home at once, and always gives the machine back.

python engines/motion/colab.py <folder>    folder/job.json {"items": [{id, prompt, w, h, frames, seed}]} and folder/in/<id>.png. Results in folder/out.
A shot that is already home is not made again."""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).parent
UNITS_PER_HOUR = 13.1                                        # the highest A100 rate reported: never counts too little
EXE = shutil.which("colab") or str(Path.home() / ".local/bin/colab")


def colab(*a: str, timeout: float = 600) -> subprocess.CompletedProcess:
    try:
        return subprocess.run([EXE, *a], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        return subprocess.CompletedProcess(e.cmd, 124, "", f"no answer in {timeout:g} s")


def home(d: Path, i: str) -> bool:
    m, v = d / f"{i}.json", d / f"{i}.mp4"
    return m.exists() and v.exists() and json.loads(m.read_text())["sha256"] == hashlib.sha256(v.read_bytes()).hexdigest()


def run(folder: Path, max_units: float, call=colab, sleep=time.sleep, say=print) -> dict:
    job, out, tmp = json.loads((folder / "job.json").read_text()), folder / "out", folder / ".work"
    out.mkdir(exist_ok=True)
    tmp.mkdir(exist_ok=True)
    todo = [x for x in job["items"] if not home(out, x["id"])]
    if not todo:
        return {"made": 0, "left": [], "units_at_most": 0, "ended": "nothing to do"}
    hard = int(max_units / UNITS_PER_HOUR * 3600) - 420       # start-up and hand-back are inside the limit too
    pack = tmp / "job.tar.gz"
    with tarfile.open(pack, "w:gz") as t:
        b = json.dumps({"items": todo}).encode()
        n = tarfile.TarInfo("job.json")
        n.size = len(b)
        t.addfile(n, io.BytesIO(b))
        t.add(HERE / "worker.py", "worker.py")
        for x in todo:
            t.add(folder / "in" / f"{x['id']}.png", f"in/{x['id']}.png")
    (tmp / "start.py").write_text((HERE / "start.py").read_text().replace("@HARD@", str(hard)))
    name, t0, ended, stopped = f"luxe-motion-{int(time.time())}", time.time(), "unknown", False

    def must(*a, **k):
        r = call(*a, **k)
        if r.returncode:
            raise RuntimeError(f"colab {a[0]}: {(r.stderr or r.stdout).strip()[-400:]}")

    def fetch(remote: str) -> Path | None:
        p = tmp / Path(remote).name
        p.unlink(missing_ok=True)
        return p if call("download", "-s", name, f"/content/job/{remote}", str(p)).returncode == 0 and p.exists() else None

    try:
        must("new", "-s", name, "--gpu", "A100", "--high-mem")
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
            if call("stop", "-s", name).returncode == 0:
                stopped = True
                break
            sleep(wait)
        units = round((time.time() - t0) / 3600 * UNITS_PER_HOUR, 2)
        with open(folder.parent / "units.jsonl", "a") as f:
            f.write(json.dumps({"at": time.time(), "job": folder.name, "units_at_most": units, "ended": ended, "stopped": stopped}) + "\n")
    left = [x["id"] for x in todo if not home(out, x["id"])]
    return {"made": len(todo) - len(left), "left": left, "units_at_most": units, "ended": ended, "stop_confirmed": stopped}


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve(), float(sys.argv[2])), indent=1))
