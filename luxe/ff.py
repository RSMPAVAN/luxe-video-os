from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path


class Broken(RuntimeError):
    """ffmpeg stopped. passing: it was killed from outside, so the same call can work later."""
    technical = True

    def __init__(self, text: str, code: int = 1):
        super().__init__(text)
        self.passing = code < 0 or code in (137, 143)


def run(*args) -> str:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, args)], capture_output=True, text=True, errors="replace")
    if p.returncode:
        raise Broken("ffmpeg: " + " ".join(p.stderr.splitlines()[-4:]), p.returncode)
    return p.stderr


def info(path: Path) -> dict:
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_streams", "-show_format", "-count_packets", str(path)],
                                  capture_output=True, text=True, check=True).stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a, b = (v["r_frame_rate"].split("/") if v else (0, 1))
    return {"seconds": float(d["format"]["duration"]), "w": v and v["width"], "h": v and v["height"], "fps": int(a) / int(b),
            "frames": int(v["nb_read_packets"]) if v else 0, "sound": any(s["codec_type"] == "audio" for s in d["streams"])}


def frame(path: Path, t: float, size: tuple[int, int] = (270, 480)) -> bytes:
    """One RGB frame, small, for comparing pictures."""
    return subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(path), "-frames:v", "1", "-vf",
                           f"scale={size[0]}:{size[1]}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout


def loudness(path: Path) -> tuple[float, float]:
    s = run("-i", path, "-vn", "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-")
    d = json.loads(re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", s, re.S)[-1])
    return float(d["input_i"]), float(d["input_tp"])


def level(src: Path, dst: Path, target: float = -14, ceiling: float = -1.5) -> None:
    """Brings sound to the target loudness. A limiter lowers loudness a little, so the result is measured and corrected."""
    gain = target - loudness(src)[0]
    for _ in range(5):
        run("-i", src, "-af", f"volume={gain:.2f}dB,aresample=192000,alimiter=limit={10 ** (ceiling / 20):.4f}:level=0,aresample=48000", "-c:a", "pcm_s16le", dst)
        got = loudness(dst)[0]
        if abs(got - target) < .3:
            return
        gain += target - got
