"""The free voice models. Runs only inside data/models/venv-voice (see setup.sh)."""
from __future__ import annotations

import os
import re
import sys
import warnings
from fractions import Fraction
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
warnings.filterwarnings("ignore")
import numpy as np
from scipy.signal import resample_poly

MODELS = Path(__file__).resolve().parents[2] / "data" / "models"
RATE = 48000
_loaded: dict = {}


def _once(key, make):
    if key not in _loaded:
        _loaded[key] = make()
    return _loaded[key]


def _torch():
    import torch
    torch.set_num_threads(4)
    return torch


def _espeak():
    """espeak-ng cuts data paths longer than 160 letters and this project sits deeper than that, so a copy goes to a short path."""
    import shutil
    import tempfile

    import espeakng_loader
    real, short = Path(espeakng_loader.get_data_path()), Path(tempfile.gettempdir()) / "luxe-espeak-data"
    if real != short:
        shutil.copytree(real, short, dirs_exist_ok=True)
        espeakng_loader.get_data_path = lambda: str(short)


def _blend(styles, parts, suffix=""):
    total = sum(parts.values())
    return sum(styles[k + suffix].float() * w for k, w in parts.items()) / total


def _lively(model, v):
    """Scales how far the tune of a Kokoro type voice moves from its middle, before the sound is made, so nothing gets rough.
    `pitch` moves the whole tune up or down and leaves the body of the voice as it is."""
    k, up = v.get("lively", 1), v.get("pitch", 1)
    p = model.predictor
    if not hasattr(p, "_plain"):
        p._plain = p.F0Ntrain
    def tune(x, s):
        f, n = p._plain(x, s)
        on = f > 50
        if (k != 1 or up != 1) and on.any():
            mid = f[on].median()
            f = f.clone(); f[on] = (up * mid * (f[on] / mid) ** k).clamp(55, 480)
        return f, n
    p.F0Ntrain = tune


def _tiny(text, v, pace):
    _torch()
    folder = MODELS / v["model"]
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    from indic_tiny_tts import TinyTTS
    m = _once(folder, lambda: TinyTTS.from_pretrained(str(folder), device="cpu"))
    return m.synthesize(text, voice=v["voice"], speed=pace, seed=7), m.sample_rate


def _bhava(text, v, pace):
    _torch()
    _espeak()
    from vachik.bhava import Bhava
    m = _once(MODELS / v["model"], lambda: Bhava(str(MODELS / v["model"])))
    _lively(m.model, v)
    name = v["voice"]
    if v.get("blend"):
        name = "mix_" + "_".join(f"{k}{w}" for k, w in v["blend"].items()) + v["voice"]
        if name not in m.meta["voices"]:
            m.styles[name + ".s_ac"] = _blend(m.styles, v["blend"], ".s_ac")
            m.styles[name + ".s_pr"] = m.styles[v["voice"] + ".s_pr"]
            m.meta["voices"][name] = {**m.meta["voices"][v["voice"]], "timbre": name}
    return m(text, voice=name, speed=m.meta["voices"][name]["speed"] * pace, seed=7), m.sample_rate


def _spanda(text, v, pace):
    from vachik.spanda import Spanda
    m = _once(MODELS / v["model"], lambda: Spanda(str(MODELS / v["model"])))
    return m(text), m.sample_rate


def _piper(text, v, pace):
    from piper_tts import PiperVoice, SynthesisConfig
    m = _once(MODELS / v["model"], lambda: PiperVoice.load(str(MODELS / v["model"])))
    parts = [c.audio_float_array for c in m.synthesize(text, SynthesisConfig(length_scale=1 / pace))]
    return np.concatenate(parts), m.config.sample_rate


def _kokoro(text, v, pace):
    torch = _torch()
    _espeak()
    from kokoro import KModel, KPipeline
    d = MODELS / v["model"]
    model = _once(d, lambda: KModel(repo_id="hexgrad/Kokoro-82M", config=str(d / "config.json"), model=str(d / "kokoro-v1_0.pth")).eval())
    _lively(model, v)
    pipe = _once("kokoro-pipe", lambda: KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M", model=model))
    names = v.get("blend") or {v["voice"]: 1}
    pack = _blend({n: torch.load(d / "voices" / f"{n}.pt", weights_only=True) for n in names}, names)
    return np.concatenate([r.audio.numpy() for r in pipe(text, voice=pack, speed=pace)]), 24000


def _asked(text, v, pace):
    """Gemini and ElevenLabs. speak.py asked them before this job began, so the key never gets here. This only reads the answer."""
    import soundfile as sf
    x, rate = sf.read(v["raw"], dtype="float64", always_2d=True)
    return x.mean(axis=1), rate


ENGINES = {"gemini": _asked, "elevenlabs": _asked, "tiny": _tiny, "bhava": _bhava, "spanda": _spanda, "piper": _piper, "kokoro": _kokoro}


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!।])\s+", text.strip()) if s]


def make(text: str, v: dict) -> np.ndarray:
    """Text to 48 kHz mono sound. `size` changes pitch and body together by playing slower or faster, without the rough
    sound of a pitch effect: the model first talks faster or slower by the same amount, so the pace stays right."""
    size, pace, out = v.get("size", 1), v.get("pace", 1), []
    # These two act, so they get the whole line in one request. The small models are better with one sentence at a time.
    for s in [text] if v["engine"] in ("gemini", "elevenlabs") else sentences(text):
        x, rate = ENGINES[v["engine"]](s, v, pace / size)
        f = Fraction(RATE / (rate * size)).limit_denominator(400)
        x = resample_poly(np.asarray(x, dtype=np.float64).reshape(-1), f.numerator, f.denominator)
        loud = np.flatnonzero(np.abs(x) > 0.01 * max(np.abs(x).max(), 1e-6))
        if len(loud):
            x = x[max(0, loud[0] - 1440):loud[-1] + 3840]
        fade = min(480, len(x) // 4)
        x[:fade] *= np.linspace(0, 1, fade); x[-fade:] *= np.linspace(1, 0, fade)
        out += [x, np.zeros(int(RATE * v.get("pause", .28)))]
    return np.concatenate(out[:-1]) if out else np.zeros(1)


def level(x: np.ndarray, lufs: float) -> np.ndarray:
    """Same loudness for every line. Peaks above -1.5 dB are rounded, not cut."""
    import pyloudnorm
    pad = np.concatenate([x, np.zeros(max(0, int(RATE * .5) - len(x)))])
    now = pyloudnorm.Meter(RATE).integrated_loudness(pad)
    if not np.isfinite(now):
        raise ValueError("the voice model returned silence")
    y, top, knee = x * 10 ** ((lufs - now) / 20), 10 ** (-1.5 / 20), .6
    big = np.abs(y) > knee
    y[big] = np.sign(y[big]) * (knee + (top - knee) * np.tanh((np.abs(y[big]) - knee) / (top - knee)))
    return y
