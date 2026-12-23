"""Voice, music and effects into one track: about -14 LUFS, peaks below -1 dB. The music steps back while someone speaks.

    mix(out, seconds, voice=[(file, start)], music=file, effects=[(file, start, gain_db)])
Needs only ffmpeg. Gives {"file", "lufs", "peak"}."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

LUFS, PEAK = -14.0, -1.0


def _ff(*a) -> str:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, a)], capture_output=True, text=True, errors="replace")
    if p.returncode:
        raise RuntimeError("mix: " + " ".join(p.stderr.splitlines()[-4:]))
    return p.stderr


def measure(f: Path | str) -> tuple[float, float]:
    d = json.loads(re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", _ff("-i", f, "-vn", "-af", "loudnorm=print_format=json", "-f", "null", "-"), re.S)[-1])
    return float(d["input_i"]), float(d["input_tp"])


def mix(out: Path | str, seconds: float, voice: list = (), music: Path | str | None = None, effects: list = (), music_db: float = -10) -> dict:
    """music_db: how far the music sits below the voice before it ducks (it drops about 6 to 9 dB more under speech)."""
    out = Path(out).resolve(); raw = out.with_suffix(".raw.wav")
    ins, f, n, fmt = [], [], 0, "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    whole = f"apad=whole_dur={seconds:.3f},atrim=0:{seconds:.3f}"

    def group(items, name):
        nonlocal n
        tags = []
        for file, start, gain in items:
            ins.extend(["-i", str(file)]); f.append(f"[{n}:a]{fmt},volume={gain:.2f}dB,adelay={round(start * 1000)}:all=1[{name}{n}]"); tags.append(f"[{name}{n}]"); n += 1
        f.append(f"{''.join(tags)}amix=inputs={len(tags)}:normalize=0:duration=longest,{whole}[{name}]")

    parts = []
    if voice:
        group([(a, t, 0) for a, t in voice], "voice"); parts.append("[v1]")
        f.append("[voice]asplit=2[v1][v2]")
    if music:
        m = measure(music)[0]
        ins.extend(["-i", str(music)])
        f.append(f"[{n}:a]{fmt},volume={-18 + (music_db if voice else 0) - m:.2f}dB,{whole}[m0]"); n += 1
        f.append("[m0][v2]sidechaincompress=threshold=0.02:ratio=4:attack=60:release=450:makeup=1[m1]" if voice else "[m0]anull[m1]")
        parts.append("[m1]")
    elif voice:
        f.append("[v2]anullsink")
    if effects:
        group(effects, "fx"); parts.append("[fx]")
    if not parts:
        raise ValueError("nothing to mix")
    f.append(f"{''.join(parts)}amix=inputs={len(parts)}:normalize=0:duration=first[out]")
    _ff(*ins, "-filter_complex", ";".join(f), "-map", "[out]", "-c:a", "pcm_f32le", raw)
    try:
        start = measure(raw)[0]
        if start < -60:
            raise RuntimeError("mix: the track is silent")
        gain = LUFS - start
        for _ in range(6):       # the limiter takes a little loudness away, so measure and correct
            _ff("-i", raw, "-af", f"volume={gain:.2f}dB,aresample=192000,alimiter=limit={10 ** (-1.6 / 20):.4f}:attack=4:release=60:level=0,aresample=48000", "-c:a", "pcm_s16le", out)
            lufs, peak = measure(out)
            if abs(lufs - LUFS) <= .3:
                break
            gain += LUFS - lufs
    finally:
        raw.unlink(missing_ok=True)
    if peak > PEAK or abs(lufs - LUFS) > 1:
        raise RuntimeError(f"mix: {lufs} LUFS, peak {peak} dB is outside the limits")
    return {"file": str(out), "lufs": lufs, "peak": peak}
