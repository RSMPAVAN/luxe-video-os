"""When each word is spoken. Matches the known text to the sound with a letter model (wav2vec2, Apache-2.0) and the best path."""
from __future__ import annotations

import re

import numpy as np

from models import MODELS, _once

EN_ONES = "zero one two three four five six seven eight nine".split()


def _load(lang):
    import torch
    from transformers import Wav2Vec2CTCTokenizer, Wav2Vec2ForCTC
    d = str(MODELS / f"align-{lang}")
    return Wav2Vec2ForCTC.from_pretrained(d).eval(), Wav2Vec2CTCTokenizer.from_pretrained(d).get_vocab()


def letters(word: str, lang: str, vocab: dict) -> list[int]:
    if lang == "en":
        if re.search(r"\d", word):
            from num2words import num2words
            word = re.sub(r"\d+", lambda m: num2words(int(m[0]), to="year" if 1000 < int(m[0]) < 2100 else "cardinal"), word.replace(",", ""))
        word = word.upper()
    return [vocab[c] for c in word if c in vocab and c != "|"]


def path(logp: np.ndarray, target: list[int], blank: int) -> list[tuple[int, int]]:
    """Best path through a CTC model. Gives first and last frame of every letter."""
    T, n = len(logp), len(target)
    lab = np.full(2 * n + 1, blank); lab[1::2] = target
    S = len(lab)
    if T < n:
        raise ValueError("sound is too short for its text")
    score, back = np.full(S, -np.inf), np.zeros((T, S), dtype=np.int8)
    score[0], score[1] = logp[0, blank], logp[0, lab[1]]
    skip = np.zeros(S, dtype=bool); skip[3::2] = lab[3::2] != lab[1:-2:2]
    for t in range(1, T):
        one = np.concatenate([[-np.inf], score[:-1]])
        two = np.where(skip, np.concatenate([[-np.inf] * 2, score[:-2]]), -np.inf)
        all_ = np.stack([score, one, two]); back[t] = all_.argmax(0)
        score = all_.max(0) + logp[t, lab]
    s = S - 1 if score[S - 1] > score[S - 2] else S - 2
    first, last = {}, {}
    for t in range(T - 1, -1, -1):
        if s % 2:
            first[s // 2] = t; last.setdefault(s // 2, t)
        s -= int(back[t, s])
    return [(first[i], last[i]) for i in range(n)]


def words(x16: np.ndarray, said: list[str], lang: str) -> tuple[list[dict], float]:
    """Start and end in seconds for each entry of `said`. Entries without letters (a lone dash) get the neighbour's time."""
    import torch
    model, vocab = _once("align-" + lang, lambda: _load(lang))
    blank, bar = vocab.get("[PAD]", vocab.get("<pad>")), vocab["|"]
    ids, own = [], []
    for i, w in enumerate(said):
        ls = letters(w, lang, vocab)
        if ls and ids:
            ids.append(bar); own.append(-1)
        ids += ls; own += [i] * len(ls)
    x = (x16 - x16.mean()) / (x16.std() + 1e-7)
    with torch.inference_mode():
        logp = torch.log_softmax(model(torch.tensor(x[None], dtype=torch.float32)).logits[0], -1).numpy()
    sec, out, prob = len(x16) / 16000 / len(logp), {}, []
    for (a, b), i, c in zip(path(logp, ids, blank), own, ids):
        if i >= 0:
            s = out.setdefault(i, [a * sec, 0]); s[1] = (b + 1) * sec
            prob.append(float(np.exp(logp[a:b + 1, c].max())))
    res, t = [], 0.0
    for i in range(len(said)):
        a, b = out.get(i, [t, t]); t = b
        res.append([a, b])
    return [{"start": round(a, 3), "end": round(b, 3)} for a, b in res], round(float(np.mean(prob)), 3)
