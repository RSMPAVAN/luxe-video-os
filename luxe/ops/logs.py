"""The log: one JSON line for each thing that happened, in DATA/logs. Old files are removed by themselves. No keys and no email addresses are ever written."""
from __future__ import annotations

import contextvars
import json
import logging
import re
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

request = contextvars.ContextVar("luxe_request", default="")
_HIDE = [(re.compile(p, re.I | re.S), r) for p, r in [
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", "[key]"),
    (r"\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{12,}|\bAIza[\w-]{20,}|\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}|\bya29\.[\w.-]+|\bAKIA[A-Z0-9]{16}|\bxox[abprs]-[\w-]{10,}|\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*", "[key]"),
    (r"((?:[a-z0-9]+[_-])*(?:password|passwd|secret|token|api[_-]?key|authorization|cookie)[\"']?\s*[:=]\s*)(?:(?:bearer|basic)\s+)?(\"[^\"]*\"|'[^']*'|[^\s,;&}]+)", r"\1[hidden]"),
    (r"\bbearer\s+[\w.~+/-]{8,}=*", "[key]"),
    (r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "[email]"),
    (r"(?<![\w.])\+?\d[\d -]{8,13}\d(?![\w.])", "[number]"),
    (r"/Users/[^/\s\"']+", "~")]]


def clean(text: str, most: int = 4000) -> str:
    for p, r in _HIDE:
        text = p.sub(r, text)
    return text[:most]


class Lines(logging.Formatter):
    def format(self, r: logging.LogRecord) -> str:
        d = {"at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(r.created)), "level": r.levelname.lower(), "from": r.name, "what": clean(r.getMessage())}
        if i := request.get():
            d["request"] = i
        d.update(getattr(r, "more", {}))
        if r.exc_info:
            d["trace"] = clean(self.formatException(r.exc_info), 8000)
        return json.dumps(d, ensure_ascii=False)


def setup(folder: Path, size: int = 5_000_000, files: int = 8) -> logging.Handler:
    folder.mkdir(parents=True, exist_ok=True)
    h = RotatingFileHandler(folder / "luxe.jsonl", maxBytes=size, backupCount=files, encoding="utf-8", delay=True)
    h.setFormatter(Lines())
    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(logging.INFO)
    for noisy in ("httpx", "httpcore", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    return h
