"""Starts the studio app inside a container. The Mac does not use this file: there `luxe/server.py` starts itself.

LUXE_MODE=online   a server. Every request needs the note that Google signed for the owner (luxe/ops/access.py). Without the settings it does not start.
LUXE_TRIAL=1       a trial of the container on your own computer, without a login. deploy/compose.yaml opens it for this computer only.
LUXE_BACKGROUND=1  this machine also does the clock work and the film steps. Off by default: only one machine may do that."""
from __future__ import annotations

import os


def allowed(env=os.environ) -> None:
    online, trial = env.get("LUXE_MODE") == "online", env.get("LUXE_TRIAL") == "1"
    if online == trial:
        raise SystemExit("Set LUXE_MODE=online on a server, or LUXE_TRIAL=1 for a trial on your own computer. Without one of them the app does not start.")
    if trial and env.get("K_SERVICE"):                        # Cloud Run sets this
        raise SystemExit("A trial has no login, so it is not allowed on a server.")


class Private:
    """No search engine may list the studio, whatever page or file it finds."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def out(m):
            if m["type"] == "http.response.start":
                m = {**m, "headers": [*m.get("headers", []), (b"x-robots-tag", b"noindex, nofollow, noarchive")]}
            await send(m)
        await self.app(scope, receive, out if scope["type"] == "http" else send)


def main() -> None:
    allowed()
    import uvicorn

    from luxe import server
    app = server.create(background=os.environ.get("LUXE_BACKGROUND") == "1")
    uvicorn.run(Private(app), host="0.0.0.0", port=server.PORT, log_level="info")


if __name__ == "__main__":
    main()
