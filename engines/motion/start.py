"""Sent to the Colab kernel: unpacks the job, starts the work, and gives the machine back by itself when it ends, stalls or runs too long."""
import os
import signal
import subprocess
import tarfile
import threading
import time
from pathlib import Path

HARD, STALL, GRACE = int("@HARD@"), 900, 150
ROOT = Path("/content/job")
ROOT.mkdir(exist_ok=True)
with tarfile.open("/content/job.tar.gz") as t:
    t.extractall(ROOT, filter="data")
log = open(ROOT / "run.log", "ab")
proc = subprocess.Popen(["bash", "-c", f"nvidia-smi -L && pip -q install -U diffusers transformers accelerate peft ftfy imageio imageio-ffmpeg hf_xet && python3 -u {ROOT}/worker.py {ROOT}"],
                        stdout=log, stderr=log, start_new_session=True)


def watch():
    t0 = last = time.time()
    size, why = -1, None
    while proc.poll() is None:
        now, s = time.time(), (ROOT / "run.log").stat().st_size
        if s != size:
            size, last = s, now
        why = "no progress" if now - last > STALL else "time limit" if now - t0 > HARD else None
        if why:
            os.killpg(proc.pid, signal.SIGKILL)
            break
        time.sleep(10)
    (ROOT / "exit.txt").write_text(why or f"exit {proc.wait()}")
    time.sleep(GRACE)
    from google.colab import runtime
    runtime.unassign()


threading.Thread(target=watch, daemon=True).start()
print("started")
