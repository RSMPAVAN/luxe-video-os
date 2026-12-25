"""The real app with invented examples in an empty throw-away folder: .venv/bin/python scripts/demo.py [port] [--check]

Without --check it stays open to click through. With --check it opens every page at computer and phone size, looks for errors, pages that are
too wide and accessibility faults, and closes again. Your own data is not read, and nothing can be sent or paid from it."""
import io
import json
import os
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def seed() -> None:
    """Runs in its own process, where LUXE_DATA is the empty folder. The stand-ins for Claude come from the tests."""
    from luxe import claude, core
    assert "luxe-demo-" in str(core.DATA), "The examples only ever go into the throw-away folder."
    import conftest
    from fastapi.testclient import TestClient

    from luxe import server
    from luxe.db import DB
    from luxe.wings import brand, daily, encounter, movies
    import test_brand
    import test_encounter
    db, fake = DB(), conftest.FakeClaude()
    claude.run = fake
    studio, web = conftest.Studio(db, fake), TestClient(server.create(db, background=False))

    class Put:
        setattr = staticmethod(setattr)

    def ok(r):
        assert r.status_code == 200, r.text
        return r.json()

    with db.tx() as c:
        c.execute("INSERT INTO shows(id,name,format) VALUES('grey','Example show','greybox')")
    due = lambda n: str(date.today() + timedelta(days=n))
    i, _ = studio.to_final(title="Example: ready to post", due=due(1))
    core.decide(db, i, studio.ver(i, "final")["id"], "approve")
    studio.to_final(title="Example: a film to watch", due=due(2))
    studio.begin(title="Example: a script to read", due=due(3))
    studio.drain(studio.runner())
    daily.start_plan(db, date.today())
    daily.plan_days(db)
    desk = test_encounter.Desk(studio, Put)
    encounter.prepare(db, test_encounter.WEEK, now=test_encounter.at(0))
    desk.jobs()
    movies._listen = lambda *_, **__: None
    ok(web.post("/api/movies", json={"title": "Example movie", "director": "A director"}))
    claude.run = test_brand.Room(studio)
    n = ok(web.post("/api/brand/requests", json={"brand": "Example Foods"}))["id"]
    ok(web.post(f"/api/brand/requests/{n}", json=test_brand.FORM))
    ok(web.post(f"/api/brand/requests/{n}/files", files={"file": ("pack.png", io.BytesIO(test_brand.png()), "image/png")}, data={"kind": "photo", "note": "front"}))
    ok(web.post(f"/api/brand/requests/{n}/submit", json={}))
    ok(web.post(f"/api/brand/requests/{n}/accept", json={}))
    for _ in range(3):
        brand.tick(db)
    ok(web.post("/api/ideas", json={"text": "Why Irani chai tastes different", "show": "explainers"}))
    film = db.one("SELECT id FROM films WHERE status='script_wait' ORDER BY id")["id"]
    pages = ["tonight", "approvals", "production", "calendar", "releases", "news", "news/bulletin", "news/stories", "news/sources", "shows", "shows/potta_man", "shows/explainers", "movies", "movies/1", "review/1", "encounter",
             f"encounter/{test_encounter.WEEK}", "permission", "brand", f"brand/{n}", f"story/{n}", "system", "system/gpu", "system/cost", "system/quality", "system/faults", "characters", "library", "crew", "settings", "ideas", "ideas/1", "pack", f"film/{film}", f"request/{film}"]
    print(json.dumps(pages))


def main() -> None:
    args = [x for x in sys.argv[1:] if not x.startswith("-")]
    port = int(args[0]) if args else 8897
    if port == 8899:
        raise SystemExit("8899 is your real studio. Choose another port.")
    sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
    import staging
    with tempfile.TemporaryDirectory(prefix="luxe-demo-") as t:
        env = {**os.environ, "LUXE_DATA": t, "PYTHONPATH": f"{ROOT}:{ROOT / 'tests'}"}
        r = subprocess.run([sys.executable, __file__, "--seed"], env=env, cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(r.stderr[-3000:])
        p = staging.start(ROOT, Path(t), port)
        try:
            if not staging.up(port):
                raise SystemExit("The demo did not start.")
            if "--check" in sys.argv:
                raise SystemExit(subprocess.run(["node", "scripts/pages.mjs", f"http://127.0.0.1:{port}", *json.loads(r.stdout.splitlines()[-1])], cwd=ROOT / "web").returncode)
            print(f"The demo is open at http://127.0.0.1:{port}. Ctrl+C closes it.", flush=True)
            p.wait()
        except KeyboardInterrupt:
            pass
        finally:
            p.terminate()
            p.wait(20)


if __name__ == "__main__":
    seed() if "--seed" in sys.argv else main()
