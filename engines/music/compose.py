"""Original background music, made only by code: no samples, no loops, nobody else's tune.

"Soft fusion": tanpura drone, warm pad, soft plucked strings and a breathy flute in Mohanam (S R2 G3 P D2), light hand
drum, in the key of the LUXE sound logo. It leaves space for a voice.

    compose(seconds, out, energy=[(0, .2), (20, .8), (30, .3)], seed=1)     energy: time in seconds, 0 calm to 1 full
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RATE, SA = 48000, 146.83                 # D3
SCALE = [0, 2, 4, 7, 9]                  # Mohanam, the same five steps up and down
MAKER = 1


def compose(seconds: float, out_dir: Path | str, energy: list | None = None, seed: int = 1, tempo: int = 84) -> Path:
    job = {"maker": MAKER, "seconds": round(float(seconds), 3), "energy": energy or [[0, .35], [seconds, .35]], "seed": seed, "tempo": tempo}
    out = Path(out_dir).resolve(); out.mkdir(parents=True, exist_ok=True)
    f = out / f"music_{hashlib.sha256(json.dumps(job, sort_keys=True).encode()).hexdigest()[:16]}.wav"
    if not f.exists():
        p = subprocess.run([ROOT / "data/models/venv-voice/bin/python", HERE / "compose.py", json.dumps(job), f], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError("music: " + " ".join(p.stderr.splitlines()[-3:]))
    return f


def _make(job: dict, out: str) -> None:
    import os

    import numpy as np
    import soundfile as sf
    from scipy.signal import butter, fftconvolve, sosfilt

    rng, N = np.random.default_rng(job["seed"]), round(job["seconds"] * RATE)
    pts = sorted((float(a), float(b)) for a, b in job["energy"])
    level = lambda t: np.interp(t, [p[0] for p in pts], [p[1] for p in pts])
    beat = 60 / job["tempo"]
    wet, dry = np.zeros((N, 2)), np.zeros((N, 2))
    note = lambda step: SA * 2 ** ((12 * (step // 5) + SCALE[step % 5]) / 12)
    band = lambda x, kind, f: sosfilt(butter(2, f, kind, fs=RATE, output="sos"), x)

    def put(bus, t, x, gain, pan=0.0):
        i = int(t * RATE)
        if i < 0 or i >= N:
            return
        x = x[:N - i]; a = (pan + 1) * np.pi / 4
        bus[i:i + len(x)] += (x * gain)[:, None] * [np.cos(a), np.sin(a)]

    def ends(x, a=.005, r=.05):
        n, m = min(len(x) // 2, int(a * RATE)), min(len(x) // 2, int(r * RATE))
        x[:n] *= np.linspace(0, 1, n); x[-m:] *= np.linspace(1, 0, m)
        return x

    def pluck(f, dur, bright=1.0):
        t = np.arange(int(dur * RATE)) / RATE
        x = sum(np.sin(2 * np.pi * f * k * np.sqrt(1 + 2e-4 * k * k) * t + rng.uniform(0, 6)) * np.exp(-t * (1.6 + .9 * k / bright)) / k ** (1.5 / bright)
                for k in range(1, 11) if f * k < 9000)
        return ends(x, .002)

    def tanpura(f, dur):                 # bright partials that swell one after another, as on a curved bridge
        t = np.arange(int(dur * RATE)) / RATE
        x = np.zeros(len(t))
        for k in range(1, 18):
            peak = .05 + .05 * k
            x += np.sin(2 * np.pi * f * k * t + rng.uniform(0, 6)) * (t / peak) * np.exp(1 - t / peak) ** .35 * np.exp(-t * .7) / (k ** .9 + 1)
        return ends(x / np.abs(x).max(), .01, .4)

    def flute(steps, durs):
        f = np.concatenate([np.full(int(d * RATE), note(s)) for s, d in zip(steps, durs)])
        n = int(.09 * RATE); f = np.exp(fftconvolve(np.pad(np.log(f), n, mode="edge"), np.hanning(n) / np.hanning(n).sum(), "same")[n:-n])
        t = np.arange(len(f)) / RATE
        f = f * (1 + .006 * np.sin(2 * np.pi * 5.1 * t) * np.clip(t / .5, 0, 1))
        ph = 2 * np.pi * np.cumsum(f) / RATE
        x = np.sin(ph) + .22 * np.sin(2 * ph) + .07 * np.sin(3 * ph)
        x += .05 * band(rng.normal(size=len(f)), "bandpass", [900, 4200])
        env = np.concatenate([np.concatenate([np.linspace(.55, 1, m := int(min(.1, d / 3) * RATE)), np.full(int(d * RATE) - m, 1.0)]) for d in durs])
        return ends(x * fftconvolve(env, np.ones(1200) / 1200, "same"), .12, .35)

    def drum(kind):
        t = np.arange(int(.5 * RATE)) / RATE
        if kind == "low":
            return ends(np.sin(2 * np.pi * np.cumsum(66 + 46 * np.exp(-t * 22)) / RATE) * np.exp(-t * 9), .003)
        x = sum(np.sin(2 * np.pi * 293.66 * k * t) * np.exp(-t * (13 + 5 * k)) / k for k in (1, 2, 3))
        return ends(x + .15 * band(rng.normal(size=len(t)), "highpass", 2500) * np.exp(-t * 120), .001)

    # drone, always there
    t0, order, k = 0.0, [-3, 0, 0, -5], 0
    while t0 < job["seconds"]:
        put(wet, t0, tanpura(note(order[k % 4]), 4.2), .10, (-.4, .3, -.2, .1)[k % 4])
        t0 += beat * 1.5; k += 1
    # pad: open fifths that move slowly
    bars, bar = int(job["seconds"] / (4 * beat)) + 1, 4 * beat
    roots = [0, 0, 3, 4] if rng.random() < .5 else [0, 4, 3, 0]
    for b in range(0, bars, 2):
        dur = 2 * bar + 1.5; t = np.arange(int(dur * RATE)) / RATE; r = roots[(b // 2) % 4] - 5
        env = np.clip(np.minimum(t / 1.4, (dur - t) / 1.5), 0, 1)
        for s, pan in ((r, 0), (r + 5, -.5), (r + 7 if r + 7 < 6 else r + 5, .5)):
            f = note(s)
            x = sum(np.sin(2 * np.pi * f * h * (1 + d) * t + rng.uniform(0, 6)) / h ** 1.7 for h in range(1, 7) for d in (-.0016, .0016))
            put(wet, b * bar, x * env, .028 + .02 * float(level(b * bar)), pan)
    # plucked strings: a small tune that comes back, so it feels written
    motif = [int(x) for x in np.clip(np.cumsum(rng.choice([-1, 0, 1, 1, 2, -2], 8)) + 5, 3, 10)]
    for b in range(bars):
        e = float(level(b * bar))
        for i in range(8):
            t = b * bar + i * beat / 2
            if rng.random() < (.25 + .65 * e) * (1 if i % 2 == 0 else .6):
                s = motif[(i + (b % 4 == 3) * 3) % 8] + (5 if e > .7 and i % 4 == 2 else 0)
                put(wet, t + rng.normal(0, .006), pluck(note(s), 2.0, .8 + .3 * e), (.05 + .045 * e) * rng.uniform(.75, 1), rng.uniform(-.6, .6))
        if e > .3 and b % 4 in (1, 2):   # flute answers in the second half
            steps, durs = [int(np.clip(motif[j] + 2, 4, 11)) for j in (0, 2, 3, 5)], [beat * 1.5, beat * .5, beat, beat * .9]
            put(wet, b * bar + beat * .1, flute(steps, durs), .035 + .03 * e, .15)
        if e > .4:
            for i, kind in enumerate(["low", "", "high", "high", "", "low", "high", ""]):
                if kind:
                    put(dry, b * bar + i * beat / 2, drum(kind), (.16 if kind == "low" else .05) * (e - .2) * rng.uniform(.85, 1.1), .1)
    # one room for all
    n = int(2.4 * RATE); tail = np.exp(-np.arange(n) / RATE * 2.6)
    for c in range(2):
        ir = band(rng.normal(size=n), "lowpass", 5200) * tail; ir /= np.sqrt((ir ** 2).sum())
        wet[:, c] = wet[:, c] * .8 + .28 * fftconvolve(wet[:, c], ir)[:N]
    x = np.stack([band(band((wet + dry)[:, c], "highpass", 45), "lowpass", 9500) for c in range(2)], 1)
    m = min(N // 3, int(1.2 * RATE)); x[:m // 4] *= np.linspace(0, 1, m // 4)[:, None]; x[-m:] *= np.linspace(1, 0, m)[:, None]
    x *= .5 / np.abs(x).max()
    sf.write(out + ".part.wav", x, RATE, subtype="PCM_16"); os.replace(out + ".part.wav", out)


if __name__ == "__main__":
    _make(json.loads(sys.argv[1]), sys.argv[2])
