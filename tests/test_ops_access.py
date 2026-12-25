"""Who may come in, how often and with how much. Every address of the app is walked, so a new one cannot be forgotten."""
import base64
import json
import re

import pytest
from fastapi.testclient import TestClient

from luxe import config, server
from luxe.ops import access, guard


@pytest.fixture
def app(studio, monkeypatch, tmp_path):
    for m in ("server", "backup"):
        monkeypatch.setattr(f"luxe.{m}.DATA", tmp_path)
    return server.create(studio.db, background=False)


def addresses(routes, prefix="") -> set[tuple[str, str]]:
    out = set()
    for r in routes:
        inner = getattr(r, "routes", None) or getattr(getattr(r, "original_router", None), "routes", None)
        path = prefix + (getattr(r, "path", "") or "")
        if inner:
            deeper = path or prefix + (getattr(getattr(r, "include_context", None), "prefix", "") or "")
            out |= addresses(inner, deeper)
        elif getattr(r, "methods", None):
            out |= {(m, path) for m in r.methods}
    return out


def test_every_address_refuses_strangers(app, monkeypatch):
    monkeypatch.setitem(config.LIMITS, "rates", {k: 10**6 for k in config.LIMITS["rates"]})
    found = addresses(app.routes)
    assert len(found) > 60 and ("POST", "/api/films/{i}/decision") in found and any("movies" in p for _, p in found), sorted(found)[:80]
    c = TestClient(app)
    for method, path in sorted(found):
        url = re.sub(r"\{[^}]+\}", "1", path)
        for h in ({"host": "evil.example"}, {"origin": "https://evil.example"}, {"origin": "null"}, {"host": "127.0.0.1:8899.evil.example"}, *([{"sec-fetch-site": "cross-site"}, {"sec-fetch-site": "same-site"}] if method != "GET" else [])):
            assert c.request(method, url, headers=h).status_code == 403, (method, path, h)


def test_another_website_cannot_load_data_but_a_link_works(app):
    c, h = TestClient(app), {"sec-fetch-site": "cross-site"}
    assert c.get("/api/home", headers={**h, "sec-fetch-mode": "no-cors"}).status_code == 403
    assert c.get("/files/x.mp4", headers={**h, "sec-fetch-mode": "no-cors"}).status_code == 403
    assert c.get("/", headers={**h, "sec-fetch-mode": "navigate"}).status_code in (200, 503)


def test_the_security_headers(app):
    r = TestClient(app).get("/api/home")
    p = r.headers["content-security-policy"]
    assert "script-src 'self';" in p and "unsafe-eval" not in p and "default-src 'none'" in p and "frame-ancestors 'none'" in p
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY" and "noindex" in r.headers["x-robots-tag"] and r.headers["cache-control"] == "no-store" and r.headers["x-request-id"]


def test_the_built_page_fits_the_policy():
    """No script inside the page, and nothing from another address."""
    p = config.ROOT / "web" / "dist" / "index.html"
    if not p.exists():
        pytest.skip("the screens are not built")
    html = p.read_text()
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>|\son\w+=", html) and not re.findall(r"(?:src|href)=[\"'](?:https?:)?//", html)


def test_too_many_and_too_large(app, monkeypatch):
    c = TestClient(app)
    monkeypatch.setitem(config.LIMITS, "body_mb", {"json": .001, "upload": .002})
    assert c.post("/api/calendar/accept", content=b"x" * 1500, headers={"content-type": "application/json"}).status_code == 413
    assert c.post("/api/calendar/check", files={"file": ("a.csv", b"x" * 3000)}).status_code == 413
    r = c.post("/api/calendar/accept", content=(b"x" * 400 for _ in range(6)), headers={"content-type": "application/json"})
    assert r.status_code == 413 and "too large" in r.json()["detail"]                    # a body that does not say its length
    monkeypatch.setitem(config.LIMITS, "rates", {**config.LIMITS["rates"], "write": 5})
    got = [c.post("/api/calendar/accept", json={"rows": []}).status_code for _ in range(6)]
    assert got[-1] == 429 and c.get("/api/home").status_code == 200


def test_the_count_starts_again_after_a_minute(monkeypatch):
    t = [0.0]
    r = guard.Rates(lambda: t[0])
    monkeypatch.setitem(config.LIMITS, "rates", {"write": 2})
    assert [r.over("write") for _ in range(3)] == [False, False, True]
    t[0] = 61
    assert not r.over("write")


# -- online ------------------------------------------------------------------------------------------------
ENV = {"LUXE_OWNER": "owner@example.org", "LUXE_IAP_AUDIENCE": "/projects/1/global/backendServices/2", "LUXE_HOST": "studio.example.org"}
NOW = 1_800_000_000


def token(alg="ES256", kid="k1", **k) -> str:
    b = lambda x: base64.urlsafe_b64encode(json.dumps(x).encode()).rstrip(b"=").decode()
    claims = {"iss": access.ISSUER, "aud": ENV["LUXE_IAP_AUDIENCE"], "email": "owner@example.org", "iat": NOW - 10, "exp": NOW + 500, **k}
    return f"{b({'alg': alg, 'kid': kid})}.{b(claims)}.{base64.urlsafe_b64encode(b'good').rstrip(b'=').decode()}"


def check(pem, sig, text):
    if (pem, sig) != ("pem", b"good"):
        raise ValueError


def owner(**k):
    return access.Owner(ENV, **{"fetch": lambda: {"k1": "pem"}, "verify": check, "now": lambda: NOW, **k})


def test_only_the_owner_with_a_fresh_signed_header():
    o, ok = owner(), lambda t: o.allowed({access.HEADER: t})
    assert ok(token()) and ok(token(email="Owner@Example.org"))
    for bad in (dict(alg="none"), dict(alg="HS256"), dict(kid="other"), dict(iss="https://evil.example"), dict(aud="/projects/9"), dict(email="stranger@example.org"), dict(exp=NOW - 60),
                dict(iat=NOW + 600), dict(exp=NOW + 90000), dict(email=None)):
        assert not ok(token(**bad)), bad
    good = token()
    assert not ok("") and not ok("a.b") and not ok(good.rsplit(".", 1)[0] + ".YmFk") and not o.allowed({}) and not o.allowed({"x-goog-authenticated-user-email": "accounts.google.com:owner@example.org"})


def test_strangers_cannot_make_us_ask_for_keys_again_and_again():
    n = []
    o = owner(fetch=lambda: n.append(1) or {"k1": "pem"})
    for _ in range(10):
        o.allowed({access.HEADER: token(kid="unknown")})
    assert len(n) == 1


def test_online_mode_does_not_start_when_something_is_missing(monkeypatch):
    with pytest.raises(access.NotReady, match="LUXE_OWNER"):
        access.Owner({}, verify=check)
    import sys
    for m in [m for m in sys.modules if m.startswith("cryptography")] + ["cryptography"]:
        monkeypatch.setitem(sys.modules, m, None)
    with pytest.raises(access.NotReady, match="cryptography"):
        access.Owner(ENV)


def test_online_every_address_but_health_needs_the_owner(studio, monkeypatch, tmp_path):
    monkeypatch.setattr("luxe.server.DATA", tmp_path)
    monkeypatch.setattr(config, "MODE", "online")
    monkeypatch.setitem(config.LIMITS, "rates", {k: 10**6 for k in config.LIMITS["rates"]})
    google = owner()
    monkeypatch.setattr(access, "Owner", lambda: google)
    app = server.create(studio.db, background=False)
    c = TestClient(app, headers={"host": ENV["LUXE_HOST"]})
    for method, path in addresses(app.routes):
        if path != "/healthz":
            assert c.request(method, re.sub(r"\{[^}]+\}", "1", path)).status_code == 403, path
    assert c.get("/healthz").json() == {"ok": True}
    h = {access.HEADER: token()}
    assert c.get("/api/home", headers=h).status_code == 200
    assert c.get("/api/home", headers={**h, "host": "evil.example"}).status_code == 403
    assert c.post("/api/settings/clear-sample", headers={**h, "origin": "https://evil.example"}).status_code == 403
