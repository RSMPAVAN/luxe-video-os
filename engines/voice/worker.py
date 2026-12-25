"""Makes the voice files of one job. Started by speak.py inside the voice environment: worker.py job.json"""
import json
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

import align
import models


def main(job_file: str) -> None:
    job = json.loads(Path(job_file).read_text(encoding="utf-8"))
    for ln in job["lines"]:
        v = {**ln["voice"], **({"raw": ln["raw"]} if ln.get("raw") else {})}
        t0 = time.time()
        x = models.make(ln["spoken"], v)
        x = models.level(x, ln["lufs"])
        took = time.time() - t0
        tmp = Path(ln["file"] + ".part.wav")
        sf.write(tmp, x, models.RATE, subtype="PCM_16")
        x16 = models.resample_poly(x, 1, 3)
        times, sure = align.words(x16, ln["said"], v["lang"])
        info = {"seconds": round(len(x) / models.RATE, 3), "words": [{"text": w, **t} for w, t in zip(ln["words"], times)],
                "match": sure, "work_seconds": round(took, 2), "memory_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6)}
        side = Path(ln["file"] + ".json.part")
        side.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        os.replace(side, ln["file"] + ".json")
        os.replace(tmp, ln["file"])          # the sound file appears last, so a killed job never leaves a half line
        print(ln["file"], info["seconds"], info["work_seconds"], flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
