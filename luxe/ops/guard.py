"""The door of the app. Every request passes here first: who asks, how often, how large. It also measures the time and catches faults."""
from __future__ import annotations

import json
import logging
import re
import secrets
import threading
import time
from urllib.parse import urlparse

from luxe import config
from luxe.ops import faults, logs

log = logging.getLogger("luxe")
SAFE = ("GET", "HEAD")
# the built page needs only its own files. Styles set by React on single elements count as inline styles, scripts never do
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self' data:; connect-src 'self'; "
          "manifest-src 'self'; worker-src 'self' blob:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
HEADERS = [(k.encode(), v.encode()) for k, v in {
    "content-security-policy": POLICY, "x-robots-tag": "noindex, nofollow, noarchive", "x-frame-options": "DENY", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer", "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin", "permissions-policy": "camera=(), geolocation=(), payment=(), usb=(), microphone=(self)"}.items()]


class TooLarge(Exception):
    pass


class Rates:
    """Counts requests by kind in a sliding minute. One owner, so one count for all."""

    def __init__(self, now=time.monotonic):
        self.now, self.seen, self.lock = now, {}, threading.Lock()

    def over(self, kind: str) -> bool:
        most, t = config.LIMITS["rates"][kind], self.now()
        with self.lock:
            q = [x for x in self.seen.get(kind, ()) if t - x < 60]
            full = len(q) >= most
            self.seen[kind] = q if full else [*q, t]
            return full


def kind(method: str, path: str, content: str) -> str:
    if path == "/api/system/fault":
        return "fault"
    if method not in SAFE:
        return "upload" if content.startswith("multipart/") else "write"
    return "read" if path.startswith("/api/") else "files"


def name(scope) -> str:
    """The address without numbers, so that all films count as one."""
    path = scope["path"]
    if path.startswith("/api/"):
        return f"{scope['method']} " + re.sub(r"/\d+(?=/|$)", "/{id}", path)[:80]
    return "files" if path.startswith("/files/") else "page"


class Guard:
    def __init__(self, app, db, watch, hosts, owner=None):
        self.app, self.db, self.watch, self.hosts, self.owner, self.rates = app, db, watch, hosts, owner, Rates()

    def refuse(self, scope, h: dict) -> tuple[int, str] | None:
        method, path, origin, site = scope["method"], scope["path"], h.get("origin"), h.get("sec-fetch-site", "same-origin")
        if self.owner:
            if path != "/healthz" and not self.owner.allowed(h):
                return 403, "Sign in with the owner's Google account."
            hosts = {self.owner.host}
        else:
            hosts = self.hosts
        if not (self.owner and path == "/healthz"):
            if h.get("host") not in hosts or (origin and urlparse(origin).netloc not in hosts) or (method not in SAFE and site not in ("same-origin", "none")):
                return 403, "This app answers only on this Mac." if not self.owner else "This request did not come from the app."
            # another website may open the app by a link, but it may not load pictures, films or data from it
            if site not in ("same-origin", "none") and path.startswith(("/api/", "/files/")) and h.get("sec-fetch-mode") != "navigate":
                return 403, "This request did not come from the app."
        if config.STAGING and method not in SAFE and re.search(r"/(posted|publish|send)/?$", path):
            return 403, "This is the test copy. Nothing can be posted from here."
        if self.rates.over(kind(method, path, h.get("content-type", ""))):
            return 429, "Too many requests in one minute. Wait a moment and try again."
        most = self.most(h)
        if (n := h.get("content-length", "")) and (not n.isdigit() or int(n) > most):
            return 413, f"This is too large. The most is {most // 1_000_000} MB."
        return None

    @staticmethod
    def most(h: dict) -> int:
        return int(config.LIMITS["body_mb"]["upload" if h.get("content-type", "").startswith("multipart/") else "json"] * 1_000_000)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            if scope["type"] == "websocket":                  # there are none in this app
                return await send({"type": "websocket.close", "code": 1008})
            return await self.app(scope, receive, send)
        h = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        rid, t, status, got, shut, most = secrets.token_hex(6), time.perf_counter(), [0], [0], [False], self.most(h)
        token = logs.request.set(rid)

        async def out(m):
            if m["type"] == "http.response.start":
                status[0] = m["status"]
                have = {k.lower() for k, _ in m.get("headers", [])}
                m = {**m, "headers": [*m.get("headers", []), *(x for x in HEADERS if x[0] not in have), (b"x-request-id", rid.encode()),
                                      *([(b"cache-control", b"no-store")] if scope["path"].startswith("/api/") and b"cache-control" not in have else [])]}
            await send(m)

        async def say(code: int, text: str):
            b = json.dumps({"detail": text}).encode()
            await out({"type": "http.response.start", "status": code, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(b)).encode())]})
            await out({"type": "http.response.body", "body": b})

        async def answer(m):
            if not shut[0]:
                await out(m)

        async def body():
            m = await receive()
            got[0] += len(m.get("body") or b"")
            if got[0] > most:                                 # a body that lied about its length, or did not say it
                if not status[0]:
                    await say(413, f"This is too large. The most is {most // 1_000_000} MB.")
                shut[0] = True                                # what the framework answers now is dropped
                raise TooLarge
            return m

        try:
            if no := self.refuse(scope, h):
                return await say(*no)
            try:
                await self.app(scope, body, answer)
            except TooLarge:
                pass
            except Exception as e:  # noqa: BLE001 - the owner sees one sentence, the log has the rest
                log.exception("%s failed", name(scope))
                faults.record(self.db, name(scope), e)
                if status[0]:
                    raise
                await say(500, f"Something went wrong here. It is written down with the number {rid}. Try again.")
        finally:
            took = time.perf_counter() - t
            if status[0] not in (0, 403, 404, 405, 429):       # strangers' addresses must not fill the list
                self.watch.speed(name(scope), took, status[0] < 500)
            if status[0] >= 400 or scope["method"] not in SAFE or took > 2:
                log.info("%s", name(scope), extra={"more": {"status": status[0], "seconds": round(took, 3)}})
            logs.request.reset(token)
