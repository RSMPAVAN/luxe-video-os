"""Who may use the app when it runs on a server (LUXE_MODE=online). On this Mac nothing here is used.

Google's Identity-Aware Proxy stands in front, asks for the Google sign-in and signs a header. Read on 25 December 2026, docs.cloud.google.com/iap/docs/signed-headers-howto:
header x-goog-iap-jwt-assertion, ES256, keys by kid at gstatic.com/iap/verify/public_key, issuer https://cloud.google.com/iap, 30 seconds of clock difference.

Environment: LUXE_OWNER (his Google address), LUXE_IAP_AUDIENCE (/projects/…), LUXE_HOST (the address of the site, without https://)."""
from __future__ import annotations

import base64
import hmac
import json
import os
import threading
import time
import urllib.request
from collections.abc import Callable, Mapping

HEADER, KEYS, ISSUER, SKEW = "x-goog-iap-jwt-assertion", "https://www.gstatic.com/iap/verify/public_key", "https://cloud.google.com/iap", 30


class NotReady(RuntimeError):
    """The app must not start: something needed for the online mode is missing."""


def _signature() -> Callable[[str, bytes, bytes], None]:
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    except ImportError:
        raise NotReady("The online mode needs the package cryptography, which is not installed. The app does not start without it.") from None

    def verify(pem: str, signature: bytes, text: bytes) -> None:
        if len(signature) != 64:
            raise ValueError("signature")
        key = serialization.load_pem_public_key(pem.encode())
        key.verify(encode_dss_signature(int.from_bytes(signature[:32]), int.from_bytes(signature[32:])), text, ec.ECDSA(hashes.SHA256()))
    return verify


def _fetch() -> dict[str, str]:
    with urllib.request.urlopen(KEYS, timeout=10) as r:
        return json.loads(r.read(200_000))


class Owner:
    """allowed(headers) is True only for a fresh header signed by Google for this site and the owner's address. Every doubt is a no."""

    def __init__(self, env: Mapping[str, str] = os.environ, *, fetch: Callable = _fetch, verify: Callable | None = None, now: Callable[[], float] = time.time):
        missing = [k for k in ("LUXE_OWNER", "LUXE_IAP_AUDIENCE", "LUXE_HOST") if not env.get(k, "").strip()]
        if missing:
            raise NotReady(f"The online mode needs {', '.join(missing)} in the environment. The app does not start without it.")
        self.owner, self.audience, self.host = (env[k].strip() for k in ("LUXE_OWNER", "LUXE_IAP_AUDIENCE", "LUXE_HOST"))
        self.verify, self.fetch, self.now = verify or _signature(), fetch, now
        self.keys, self.got, self.lock = {}, 0.0, threading.Lock()

    def _key(self, kid: str) -> str:
        with self.lock:
            age = self.now() - self.got
            # an unknown key may be a new one, but strangers must not make us ask Google again and again
            if age > 86400 or (kid not in self.keys and age > 60):
                self.got = self.now()
                self.keys = self.fetch()
            return self.keys[kid]

    def allowed(self, headers: Mapping[str, str]) -> bool:
        try:
            head, body, sig = headers.get(HEADER, "").split(".")
            part = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
            h = json.loads(part(head))
            if h.get("alg") != "ES256":
                return False
            self.verify(self._key(h["kid"]), part(sig), f"{head}.{body}".encode())
            c, now = json.loads(part(body)), self.now()
            return (c["iss"] == ISSUER and c["aud"] == self.audience and now < c["exp"] + SKEW and c["iat"] <= now + SKEW and c["exp"] - c["iat"] <= 600 + 2 * SKEW
                    and hmac.compare_digest(str(c["email"]).lower().encode(), self.owner.lower().encode()))
        except Exception:  # noqa: BLE001 - whatever is wrong with the header, the answer is no
            return False
