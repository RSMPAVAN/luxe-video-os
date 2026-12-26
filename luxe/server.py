"""The app. It answers only on this Mac, and only to its own pages."""
from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import Body, FastAPI, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from luxe import backup, calendar, claude, config, core, crew, journey, mailbox, packs, scout, trouble, wings
from luxe.config import BRAND, DATA, LIMITS, ROOT, load
from luxe.db import DB, event
from luxe.ops import access, alerts, evals, faults, guard, logs, status
from luxe.ops.watch import Watch
from luxe.runner import Runner, usage

PORT = int(os.environ.get("LUXE_PORT", 8899))
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}", "testserver"}
AGENT = Path.home() / "Library/LaunchAgents/studio.luxe.videoos.plist"
log = logging.getLogger("luxe")
WINGS = {"memory": "Story memory", "daily": "Daily shows", "movies": "Movies", "encounter": "The Encounter", "brand": "Brand requests", "characters": "Characters", "approvals": "Approval list",
         "postpack": "Post packs", "rerelease": "Re-releases", "requests": "Request details", "ideas": "Your own ideas"}


def item(db: DB, f: dict) -> dict:
    steps = db.all("SELECT name,status FROM steps WHERE film_id=? AND round=? ORDER BY id", f["id"], f["round"])
    v = db.one("SELECT * FROM versions WHERE film_id=? AND kind='final' ORDER BY number DESC LIMIT 1", f["id"])
    meta = json.loads(v["meta"]) if v else {}
    show = db.one("SELECT name FROM shows WHERE id=?", f["show"])
    path = v["path"] if v else None
    return {**{k: f[k] for k in ("id", "kind", "show", "title", "language", "status", "due", "since", "careful", "blocked_why")},
            "trouble": trouble.of(db, f),
            "show_name": show["name"] if show else f["show"], "sample": bool(f["sample"]),
            "step": next((s["name"] for s in steps if s["status"] != "done"), None) if f["status"] in ("writing", "producing") else None,
            "steps_done": sum(s["status"] == "done" for s in steps), "steps_total": len(steps),
            "cover": meta.get("cover") or (path if path and path.endswith((".png", ".jpg")) else None),
            "video": path if path and path.endswith(".mp4") else None, "seconds": meta.get("timeline", [{}])[-1].get("t1") if meta.get("timeline") else None}


def version(v: dict) -> dict:
    meta, out = json.loads(v["meta"]), {k: v[k] for k in ("id", "kind", "number", "path", "change_plan", "made_at")}
    out["checks"] = json.loads(v["checks"])
    if v["kind"] == "script" and (DATA / v["path"]).exists():
        out["script"] = json.loads((DATA / v["path"]).read_text())
    for k in ("timeline", "score"):
        if k in meta:
            out[k] = meta[k]
    return out


def health() -> list[dict]:
    def tool(name, cmd, need=True, help_=""):
        p = shutil.which(cmd)
        return {"name": name, "ok": bool(p) if need or p else None, "value": "installed" if p else "not installed", "help": "" if p else help_}
    free = shutil.disk_usage(ROOT).free / 1e9
    blender = shutil.which("blender") or Path("/Applications/Blender.app").exists()
    last = backup.listing()
    return [tool("Claude Code", "claude"), tool("Video tools (ffmpeg)", "ffmpeg"),
            {"name": "3D (Blender)", "ok": True if blender else None, "value": "installed" if blender else "not installed", "help": "" if blender else "Needed for the 3D films."},
            {"name": "Free disk space", "ok": free > 30, "value": f"{free:.0f} GB", "help": "" if free > 30 else "Less than 30 GB is left."},
            {"name": "Brand kit", "ok": (BRAND / "LUXE_shorts_ending.mp4").exists(), "value": "in place", "help": ""},
            {"name": "Daily backup", "ok": bool(last), "value": last[0]["name"] if last else "none yet", "help": ""},
            {"name": "Start at login", "ok": AGENT.exists() or None, "value": "on" if AGENT.exists() else "off", "help": "" if AGENT.exists() else "Run Install LUXE once."}]


def create(db: DB | None = None, background: bool = True) -> FastAPI:
    db = db or DB()
    watch, runner = Watch(db), Runner(db)

    def clockwork():
        jobs = [("Calendar", lambda: calendar.plan(db)), ("Daily backup", lambda: backup.due() and backup.run(db)), ("News collection", lambda: _news_tick(db)),
                ("Email", lambda: mailbox.tick(db)), ("Topic scout", lambda: scout.tick(db)),
                *((WINGS.get(n := m.__name__.rsplit(".", 1)[-1], n), lambda m=m: m.tick(db)) for m in wings.modules())]
        while not runner.stop.is_set():
            for name, job in jobs:
                if runner.stop.is_set():
                    return
                watch.job(name, job)
            runner.stop.wait(20)

    def lookout():
        """In its own thread, so that it also sees a job that never comes back."""
        while not runner.stop.wait(60):
            try:
                alerts.tick(db, watch, tell=alerts.notify if sys.platform == "darwin" else None)
                watch.save()
            except Exception as e:  # noqa: BLE001
                log.exception("alerts")
                faults.record(db, "Alerts", e)

    @asynccontextmanager
    async def life(_):
        if background:
            runner.start()
            claude.sink = status.call_sink(db)
            for work in (clockwork, lookout):
                threading.Thread(target=work, daemon=True, name=f"luxe-{work.__name__}").start()
        yield
        runner.stop.set()
        watch.save(force=True)

    app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(core.Refused)
    async def refused(_, e):
        return JSONResponse({"detail": str(e)}, 400)

    app.add_middleware(guard.Guard, db=db, watch=watch, hosts=HOSTS, owner=access.Owner() if config.MODE == "online" else None)

    @app.get("/healthz")
    def alive():
        """For an outside watcher: it says only that the app and its database answer."""
        db.one("SELECT 1 FROM films LIMIT 1")
        return {"ok": True}

    @app.get("/api/system")
    def system(days: int = 7):
        return status.system(db, watch, runner, health(), days, live=background)

    @app.get("/api/system/film/{i}")
    def system_film(i: int):
        return status.trace(db, i)

    @app.post("/api/system/evals")
    def system_evals():
        return {"started": evals.start(db)}

    @app.post("/api/system/fault")
    async def system_fault(req: Request):
        """A fault in the page itself, sent by the page."""
        raw = await req.body()
        if len(raw) > 8000:
            raise core.Refused("This report is too long.")
        try:
            b = json.loads(raw)
            what, where = str(b.get("what") or "").strip(), str(b.get("where") or "the page")
        except (ValueError, AttributeError):
            raise core.Refused("This report cannot be read.") from None
        if not what:
            raise core.Refused("Say what went wrong.")
        faults.record(db, f"Page {where[:80]}", what, detail=str(b.get("detail") or ""))
        return {"ok": True}

    def films(where: str, *a) -> list[dict]:
        return [item(db, f) for f in db.all(f"SELECT * FROM films WHERE {where}", *a)]

    def lined(rows: list[dict]) -> list[dict]:
        """Adds the short journey to each item, for the lists."""
        stop = bool(runner.limit()["paused"])
        return [{**r, "journey": journey.short(db, db.one("SELECT * FROM films WHERE id=?", r["id"]), stop)} for r in rows]

    @app.get("/api/home")
    def home():
        lim, ready = runner.limit(), films("status='in_reserve' ORDER BY due, id")
        real = sum(1 for r in ready if r["kind"] == "film" and not r["sample"] and r["language"] == "te")
        warnings = []
        if real <= LIMITS["reserve_warning"] and db.one("SELECT 1 FROM calendar_rows WHERE sample=0"):
            warnings.append(f"Only {real} of {LIMITS['reserve_target']} films are in reserve.")
        warnings += [f"{h['name']}: {h['help'] or h['value']}" for h in health() if h["ok"] is False]
        nxt = db.one("SELECT due,status FROM films WHERE kind='bulletin' AND status NOT IN('expired','rejected','released') AND due>=? ORDER BY due LIMIT 1", time.strftime("%Y-%m-%d %H:%M"))
        return {"waiting": lined([item(db, f) for f in core.waiting(db)]), "working": lined(films("status IN('planned','writing','producing') ORDER BY due, id")),
                "blocked": lined(films("status='blocked' ORDER BY since")), "ready": lined(ready),
                "reserve": {"ready": real, "target": LIMITS["reserve_target"], "warning": real <= LIMITS["reserve_warning"]},
                "claude": {"paused": bool(lim["paused"]), "kind": lim["kind"], "resets_at": lim["resets_at"], "continues_at": lim["next_try"],
                           "five": lim["five"], "week": lim["week"], "five_resets": lim["five_resets"], "week_resets": lim["week_resets"], "sentence": claude.sentence(lim)},
                "warnings": warnings, "next_bulletin": nxt}

    @app.get("/api/films/{i}")
    def film(i: int):
        f = db.one("SELECT * FROM films WHERE id=?", i)
        if not f:
            return JSONResponse({"detail": "There is no such item."}, 404)
        vs = [version(v) for v in db.all("SELECT * FROM versions WHERE film_id=? ORDER BY id DESC", i)]
        first = lambda k: next((v for v in vs if v["kind"] == k), None)
        script = first("script")
        if not script and f["parent_id"]:
            v = db.one("SELECT * FROM versions WHERE film_id=? AND kind='script' ORDER BY number DESC LIMIT 1", f["parent_id"])
            script = version(v) if v else None
        root = f["parent_id"] or i
        cost = db.one("SELECT COALESCE(SUM(l.usd),0) u FROM ledger l JOIN films f ON f.id=l.film_id WHERE COALESCE(f.parent_id,f.id)=?", root)["u"]
        return {"item": item(db, f), "script": script, "final": first("final"), "versions": vs, "cost": cost, "usage": usage(db, i),
                "steps": db.all("SELECT name,agent,kind,status,round,error,started,ended FROM steps WHERE film_id=? ORDER BY id", i),
                "comments": db.all("SELECT c.id,c.version_id,c.t,c.text,c.status,c.change_made FROM comments c JOIN versions v ON v.id=c.version_id WHERE v.film_id=? ORDER BY c.id", i),
                "events": db.all("SELECT at,what FROM events WHERE film_id=? ORDER BY id DESC LIMIT 60", i)}

    @app.get("/api/films/{i}/journey")
    def film_journey(i: int):
        f = db.one("SELECT * FROM films WHERE id=?", i)
        return journey.journey(db, f, bool(runner.limit()["paused"])) if f else JSONResponse({"detail": "There is no such item."}, 404)

    @app.post("/api/films/{i}/pull_back")
    def pull_back(i: int):
        """News goes on without the owner, so he can stop any item before it is posted. Its files are kept."""
        with db.tx() as c:
            f = core.film(c, i)
            if f["kind"] not in ("post", "bulletin"):
                raise core.Refused("Only news can be pulled back. Films wait for your decision.")
            if f["status"] in ("released", "rejected", "expired"):
                raise core.Refused("This item is already posted." if f["status"] == "released" else "This item is already stopped.")
            c.execute("UPDATE steps SET status='failed', error='pulled back' WHERE film_id=? AND status IN('queued','running')", (i,))
            core.set_status(c, i, "rejected", "You pulled it back.")
        return item(db, db.one("SELECT * FROM films WHERE id=?", i))

    @app.post("/api/films/{i}/try_again")
    def try_again(i: int):
        core.try_again(db, i)
        return item(db, db.one("SELECT * FROM films WHERE id=?", i))

    @app.post("/api/films/{i}/decision")
    def decision(i: int, b: dict = Body()):
        if b.get("decision") not in ("approve", "rework", "reject") or not isinstance(b.get("version_id"), int):
            raise core.Refused("Choose Approve, Rework or Reject.")
        core.decide(db, i, b["version_id"], b["decision"], b.get("comments"), b.get("words") or "")
        return item(db, db.one("SELECT * FROM films WHERE id=?", i))

    @app.post("/api/films/{i}/lines")
    def lines(i: int, b: dict = Body()):
        core.edit_lines(db, i, b.get("version_id"), b.get("lines") or [])
        return item(db, db.one("SELECT * FROM films WHERE id=?", i))

    @app.post("/api/films/{i}/posted")
    def posted(i: int):
        core.mark_released(db, i)
        return item(db, db.one("SELECT * FROM films WHERE id=?", i))

    @app.get("/api/calendar")
    def cal():
        rows = db.all("SELECT r.*, s.name show_name FROM calendar_rows r LEFT JOIN shows s ON s.id=r.show "
                      f"WHERE r.id NOT IN({calendar.HELD}) ORDER BY r.date")
        for r in rows:
            f = db.one("SELECT * FROM films WHERE row_id=? AND parent_id IS NULL", r["id"])
            r.update(item=item(db, f) if f else None, sample=bool(r["sample"]), show_name=r["show_name"] or r["show"])
        return {"rows": rows}

    @app.post("/api/calendar/check")
    async def cal_check(file: UploadFile):
        data = await file.read(5_000_001)
        if len(data) > 5_000_000:
            raise core.Refused("This file is too large for a calendar.")
        return {"rows": calendar.check(db, calendar.read(file.filename or "", data))}

    @app.post("/api/calendar/accept")
    def cal_accept(b: dict = Body()):
        return {"accepted": calendar.accept(db, b.get("rows") or [])}

    @app.get("/api/shows")
    def shows():
        order = sorted(packs.all_packs(), key=lambda p: p.get("order", 99))
        return {"packs": [{"id": p["id"], "name": p["name"], "status": p["status"], "length": p.get("length") or ""} for p in order],
                "shows": [{**s, "sample": bool(s["sample"])} for s in db.all("SELECT id,name,format,sample FROM shows")]}

    @app.get("/api/library")
    def library():
        kinds = {".png": "image", ".jpg": "image", ".svg": "image", ".mp4": "video", ".wav": "sound", ".mp3": "sound", ".glb": "model", ".blend": "model"}
        def group(name, base, prefix):
            return {"name": name, "items": [{"name": p.stem.replace("_", " "), "path": f"{prefix}/{p.relative_to(base)}", "kind": kinds[p.suffix.lower()], "note": ""}
                                            for p in sorted(base.rglob("*")) if p.suffix.lower() in kinds]}
        return {"groups": [group("Brand", BRAND, "brand"), group("3D kit", ROOT / "kit", "kit")]}

    @app.get("/api/news")
    def news():
        try:
            from news.api import screen
            return screen(db)
        except ImportError:
            now = datetime.now()
            n = next(t for d in (0, 1) for h in (9, 21) if (t := (now + timedelta(days=d)).replace(hour=h, minute=0, second=0, microsecond=0)) > now)
            return {"clock": {"next": n.timestamp(), "script_by": n.timestamp() - 3600, "final_by": n.timestamp() - 300}, "stories": [], "drafts": [], "feeds": []}

    @app.get("/api/crew")
    def crew_():
        rooms = crew.rooms()
        for r in rooms:
            for a in r["agents"]:
                a["recent"] = db.all("SELECT s.film_id, f.title, s.name step, s.ended at FROM steps s JOIN films f ON f.id=s.film_id WHERE s.agent=? AND s.status='done' ORDER BY s.ended DESC LIMIT 3", a["name"])
        return {"rooms": rooms}

    @app.get("/api/health")
    def health_():
        return {"checks": health()}

    @app.get("/api/settings")
    def settings():
        return {"limits": LIMITS, "prices": load("prices"), "backups": backup.listing(), "sample": bool(db.one("SELECT 1 FROM films WHERE sample=1 AND status NOT IN('rejected')")),
                "start_at_login": AGENT.exists(), "data_folder": str(DATA)}

    @app.post("/api/settings/clear-sample")
    def clear():
        """Samples leave every list. Their files and history stay, because nothing is deleted without a clear yes."""
        with db.tx() as c:
            for f in c.execute("SELECT id FROM films WHERE sample=1 AND status<>'rejected'").fetchall():
                core.set_status(c, f["id"], "rejected")
            c.execute("UPDATE calendar_rows SET date='2000-01-01' WHERE sample=1")
            event(c, None, "sample items cleared")
        return {"ok": True}

    for m in wings.modules():
        try:
            app.include_router(m.router(db), prefix="/api")
        except Exception as e:  # noqa: BLE001 - one broken wing must not close the whole studio
            log.exception("wing %s", m.__name__)
            faults.record(db, f"Wing {m.__name__}", e)
    from news.api import router as news_router
    app.include_router(news_router(db), prefix="/api")

    @app.get("/files/{path:path}")
    def files(path: str):
        base = {"brand": ROOT, "kit": ROOT}.get(path.split("/")[0], DATA)
        p = (base / path).resolve()
        if not p.is_file() or not p.is_relative_to(base.resolve()) or p.suffix.lower() not in (".png", ".jpg", ".svg", ".mp4", ".wav", ".mp3", ".json", ".vtt"):
            return JSONResponse({"detail": "This file is not here."}, 404)
        return FileResponse(p)

    @app.get("/{path:path}")
    def page(path: str):
        web = ROOT / "web" / "dist"
        p = (web / path).resolve()
        if path.startswith("api/"):
            return JSONResponse({"detail": "Unknown address."}, 404)
        p = p if path and p.is_file() and p.is_relative_to(web.resolve()) else web / "index.html"
        return FileResponse(p) if p.exists() else JSONResponse({"detail": "The screens are not built yet."}, 503)

    return app


def _news_tick(db: DB) -> None:
    try:
        from news.collector import tick
    except ImportError:
        return
    tick(db)


def released() -> Path | None:
    """The release folder to run from, if scripts/release.py made one and this is not already it. LUXE_WORK_COPY=1 stays here."""
    now = ROOT.parent / "releases" / "current"
    if os.environ.get("LUXE_WORK_COPY") == "1" or (ROOT / "VERSION").exists() or not (now / "luxe" / "server.py").is_file():
        return None
    return now.resolve()


def main() -> None:
    import uvicorn
    if to := released():
        os.chdir(to)
        os.execv(sys.executable, [sys.executable, "-m", "luxe.server"])
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    logs.setup(DATA / "logs")
    log.info("started, %s, port %d", config.version(), PORT)
    # the test copy has no background work: no mail, no Claude, no news, no posts
    # online: only the address inside the server's own container is open, and every request needs Google's signature
    uvicorn.run(create(background=not config.STAGING), host=os.environ.get("LUXE_BIND", "127.0.0.1") if config.MODE == "online" else "127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
