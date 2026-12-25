"""A finished film in a second, for tests that are about rules and not about pictures."""
import json

from luxe import claude, config, core, ff

CHECKS = [{"check": n, "ok": True, "value": ""} for n in ("outro", "studio mark", "length")]
LINES = ["Pilli intiki vachindi", "Kukka tondaraga lechindi", "Gate daggara pedda sabdam", "Andaru bayataki parigettaru", "Chivariki idi oka balloon"]
HOOKS = [{"te": f"hook {n} enti idi", "te_script": f"హుక్ {n}", "en": f"hook {n} what is this", "why": ""} for n in range(3)]
TEXTS = {"title": "కుక్క లేచింది", "summary": "ఒక కుక్క కథ", "youtube": "ఇది కుక్క కథ.", "youtube_shorts": "చూడండి.", "instagram": "కుక్క ఎందుకు లేచింది?", "facebook": "మీ కుక్క ఇలా చేస్తుందా?",
         "hashtags": ["#Kukka", "Telugu Story", "#Pilli"], "cover": "ఏంటి ఇది?"}


def answers(monkeypatch, *more, texts=None):
    """Claude's part. `more` are answers to give first. Gives the list of prompts."""
    from luxe.wings import postpack
    seen, first, n = [], list(more), [0]

    def run(prompt, *, schema=None, **k):
        seen.append(prompt)
        if first:
            return first.pop(0)
        n[0] += 1
        data = {"te": f"kotta hook {'x' * n[0]}", "te_script": f"కొత్త హుక్ {'అ' * n[0]}", "en": "new", "why": "new"} if schema is postpack.HOOK else {"clips": []} if schema is postpack.CLIPS else dict(texts or TEXTS)
        return claude.Reply(ok=True, data=json.loads(json.dumps(data)))
    monkeypatch.setattr(claude, "run", run)
    return seen


def video(path, seconds=10, size="180x320"):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        ff.run("-f", "lavfi", "-i", f"testsrc2=s={size}:r=30:d={seconds}", "-f", "lavfi", "-i", f"sine=d={seconds}", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path)
    return path


def script(**more):
    return {"title": "Kukka", "lines": [{"id": n, "te": t, "te_script": t, "en": t, "factual": False, "sources": []} for n, t in enumerate(more.pop("lines", LINES), 1)], "sources": [], "hooks": HOOKS, "best_hook": 0, **more}


def written(s, show="grey", fmt=None, title="Kukka katha", row=None, due="2027-01-15", **more):
    """A film whose script waits for the owner. The steps are marked as done, as the runner does."""
    with s.db.tx() as c:
        if fmt:
            c.execute("INSERT OR IGNORE INTO shows(id,name,format) VALUES(?,?,?)", (show, show.title(), fmt))
        i = core.new_film(c, kind="film", show=show, title=title, due=due, row_id=row)
        from luxe import packs
        core.start_round(c, i, "writing", packs.writing(core.film(c, i)), new_round=False)
        c.execute("UPDATE steps SET status='done', output='{}' WHERE film_id=?", (i,))
        core.script_ready(c, i, script(**more))
    return i


def finish(s, i, seconds=10, wide=False, meta=None):
    with s.db.tx() as c:
        c.execute("UPDATE steps SET status='done', output='{}' WHERE film_id=? AND status='queued'", (i,))
        d, n = core.folder(i), c.execute("SELECT COUNT(*) FROM versions WHERE film_id=? AND kind='final'", (i,)).fetchone()[0] + 1
        lines = json.loads((config.DATA / core.latest(c, i, "script")["path"]).read_text())["lines"]
        p, each = video(d / f"film_r{n}.mp4", seconds), seconds / len(lines)
        m = {"timeline": [{"shot": k, "line": x["id"], "t0": (k - 1) * each, "t1": k * each} for k, x in enumerate(lines, 1)], **(meta or {})}
        if wide:
            m["editions"] = {"9:16": str(p.relative_to(config.DATA)), "16:9": str(video(d / f"wide_r{n}.mp4", seconds, "320x180").relative_to(config.DATA))}
        core.final_ready(c, i, p, CHECKS, m)


def ready(s, monkeypatch=None, **k):
    """In the release folder: both approvals given by the owner."""
    opt = {x: k.pop(x) for x in ("seconds", "wide", "meta") if x in k}
    i = written(s, **k)
    s.yes(i, "script")
    finish(s, i, **opt)
    s.yes(i, "final")
    assert s.status(i) == "in_reserve"
    return i
