"""Farm sounds made only by code, so no licence is needed: moo, buffalo grunt, bark, meow, cow bell, chewing.
Run in the voice environment: animals.py out_dir. Two takes of each, written with a licences.json next to them."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, lfilter, sosfilt

RATE = 48000
SOURCE = "Made by engines/music/animals.py. No recording was used. Owned by LUXE STUDIOS."


def curve(points, n):
    return np.interp(np.linspace(0, 1, n), [p[0] for p in points], [p[1] for p in points])


def band(x, kind, f):
    return sosfilt(butter(2, f, kind, fs=RATE, output="sos"), x)


def throat(f0, rng, rough=.0, sub=.0):
    """Vocal cords: a buzz that follows f0, with shake, and every second beat stronger when `sub` is set (a growl)."""
    n = len(f0); shake = band(rng.normal(size=n), "lowpass", 30); shake /= np.abs(shake).max() + 1e-9
    ph = np.cumsum(f0 * (1 + rough * shake)) / RATE
    x = sum(np.sin(2 * np.pi * k * ph) / k ** 1.05 for k in range(1, 60) if k * f0.max() < 12000)
    return x * (1 + sub * np.sin(np.pi * ph))


def formants(x, tracks, step=480):
    """Mouth: moving resonances. tracks: [(points of Hz, width Hz, gain)]"""
    out, n = np.zeros(len(x)), len(x)
    for pts, bw, g in tracks:
        f = curve(pts, n // step + 1); zi = np.zeros(2); y = np.zeros(n); r = np.exp(-np.pi * bw / RATE)
        for i, fc in enumerate(f):
            s = slice(i * step, min(n, (i + 1) * step))
            if s.start >= n:
                break
            y[s], zi = lfilter([1 - r], [1, -2 * r * np.cos(2 * np.pi * fc / RATE), r * r], x[s], zi=zi)
        out += g * y / (np.abs(y).max() + 1e-9)
    return out


def moo(rng, deep=1.0, sec=2.3):
    n = int(sec * rng.uniform(.9, 1.1) * RATE)
    f0 = curve([(0, 95), (.12, 118), (.45, 150 * rng.uniform(.95, 1.05)), (.8, 138), (1, 98)], n) * deep
    x = throat(f0, rng, .03, .35) + .10 * rng.normal(size=n)
    y = formants(x, [([(0, 240), (.22, 280), (.42, 520), (.8, 560), (1, 330)], 90, 1), ([(0, 700), (.3, 800), (.5, 1050), (1, 750)], 140, .5),
                     ([(0, 2100), (1, 2300)], 260, .10)])
    return y * curve([(0, 0), (.06, .5), (.35, .85), (.55, 1), (.85, .7), (1, 0)], n)


def grunt(rng):
    n = int(rng.uniform(.55, .8) * RATE)
    x = throat(curve([(0, 62), (.25, 78), (1, 48)], n), rng, .10, .8) + .45 * band(rng.normal(size=n), "lowpass", 1400)
    y = formants(x, [([(0, 210), (.4, 300), (1, 220)], 90, 1), ([(0, 620), (1, 520)], 160, .45), ([(0, 1500), (1, 1300)], 300, .08)])
    return y * curve([(0, 0), (.07, 1), (.45, .75), (1, 0)], n)


def bark(rng):
    parts = []
    for _ in range(2):
        n = int(rng.uniform(.15, .19) * RATE)
        x = throat(curve([(0, 330), (.22, 620 * rng.uniform(.93, 1.07)), (1, 260)], n), rng, .10, .4) + .8 * rng.normal(size=n)
        y = formants(x, [([(0, 600), (.3, 1050), (1, 600)], 170, 1), ([(0, 1500), (.3, 2100), (1, 1500)], 260, .55), ([(0, 3400), (1, 3100)], 500, .18)])
        parts += [y * curve([(0, 0), (.05, 1), (.45, .75), (1, 0)], n), np.zeros(int(rng.uniform(.16, .24) * RATE))]
    return np.concatenate(parts)


def meow(rng):
    n = int(rng.uniform(.75, .95) * RATE)
    f0 = curve([(0, 480), (.22, 720), (.5, 690 * rng.uniform(.95, 1.05)), (1, 410)], n)
    x = throat(f0 * (1 + .012 * np.sin(2 * np.pi * 6 * np.arange(n) / RATE)), rng, .012) + .05 * rng.normal(size=n)
    y = formants(x, [([(0, 480), (.25, 900), (.55, 1250), (1, 620)], 150, 1), ([(0, 2500), (.3, 2300), (.6, 1900), (1, 1100)], 220, .7), ([(0, 3700), (1, 3300)], 400, .2)])
    return y * curve([(0, 0), (.12, .6), (.4, 1), (.75, .6), (1, 0)], n)


def bell(rng):
    n = int(2.2 * RATE); t = np.arange(n) / RATE; out = np.zeros(n)
    for at, g in ((0, 1), (.42, .6), (.78, .8)):
        i = int((at + rng.uniform(-.03, .03) * (at > 0)) * RATE); s = t[:n - i]
        for f, d, a in ((587, 5, 1), (845, 6, .8), (1310, 8, .55), (1876, 10, .4), (2710, 14, .25), (3890, 20, .15)):
            out[i:] += g * a * np.sin(2 * np.pi * f * s) * np.exp(-d * s)
        out[i:] += g * .5 * band(rng.normal(size=n - i), "highpass", 2500) * np.exp(-s * 160)
    return out


def chewing(rng):
    n = int(3.6 * RATE); out = np.zeros(n)
    for k in range(6):
        i, m = int((.05 + k * .58 + rng.uniform(-.04, .04)) * RATE), int(.34 * RATE); x = np.zeros(m)
        for _ in range(int(rng.integers(45, 70))):      # many tiny grass snaps make one bite
            j, w = int(m * rng.beta(2, 3.2)), int(rng.uniform(.002, .010) * RATE); w = min(w, m - j)
            x[j:j + w] += rng.normal(size=w) * np.exp(-np.arange(w) / w * 5) * rng.uniform(.2, 1)
        x = band(x, "bandpass", [500, 5200]) + .7 * band(rng.normal(size=m), "bandpass", [160, 700]) * np.hanning(m) * .25
        j = min(m, n - i); out[i:i + j] += x[:j]
    return out


SOUNDS = {"moo_cow": moo, "moo_buffalo": lambda r: moo(r, .68, 2.7), "grunt_buffalo": grunt, "bark_dog": bark, "meow_cat": meow, "bell_cow": bell, "chewing": chewing}


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True); note = {}
    for i, (name, f) in enumerate(SOUNDS.items()):
        for take in (1, 2):
            rng = np.random.default_rng(100 * i + take); x = band(f(rng), "highpass", 40)
            ir = band(rng.normal(size=int(.22 * RATE)), "lowpass", 5000) * np.exp(-np.arange(int(.22 * RATE)) / RATE * 24)
            x = np.concatenate([x, np.zeros(len(ir))])
            room = np.fft.irfft(np.fft.rfft(x, 2 * len(x)) * np.fft.rfft(ir, 2 * len(x)))[:len(x)]
            x = x / np.abs(x).max() + .12 * room / np.abs(room).max()
            sf.write(out / f"{name}_{take}.wav", x * .7 / np.abs(x).max(), RATE, subtype="PCM_16")
            note[f"{name}_{take}.wav"] = SOURCE
    (out / "licences.json").write_text(json.dumps(note, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
