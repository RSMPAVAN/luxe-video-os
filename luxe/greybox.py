"""The dull test show: grey boxes and tones, used to find faults in the system. Its steps have the same shape as a real show's."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from luxe import checks, claude, core, ff
from luxe.config import BRAND, DATA

WRITING = [["research", "agent", "Researcher"], ["script", "agent", "Dialogue Writer"]]
PRODUCTION = [["voice", "work", "Dubbing Artist"], ["shots", "work", "Animation Director"], ["edit", "work", "Editor"],
              ["checks", "work", "Script Supervisor"], ["score", "agent", "Script Supervisor"]]
S = {"type": "string"}
FACTS = {"type": "object", "required": ["facts"], "properties": {"facts": {"type": "array", "minItems": 2, "items": {
    "type": "object", "required": ["claim"], "properties": {"claim": S}}}}}
SCRIPT = {"type": "object", "required": ["lines"], "properties": {"lines": {"type": "array", "minItems": 5, "maxItems": 5, "items": {
    "type": "object", "required": ["te", "te_script", "en", "sources"], "properties": {"te": S, "te_script": S, "en": S, "sources": {"type": "array", "items": {"type": "integer"}}}}}}}
SCORE = {"type": "object", "required": ["clarity", "reason"], "properties": {"clarity": {"type": "integer"}, "reason": S}}


def prev(db, f: dict, kind: str) -> dict | None:
    root = f["parent_id"] or f["id"] if kind == "script" else f["id"]
    return db.one("SELECT * FROM versions WHERE film_id=? AND kind=? ORDER BY number DESC LIMIT 1", root, kind)


def script_of(db, f: dict) -> dict:
    return json.loads((DATA / prev(db, f, "script")["path"]).read_text())


def comments(db, f: dict) -> list[dict]:
    """The owner's comments from the decision that started this round."""
    return db.all("SELECT c.*, v.meta FROM comments c JOIN versions v ON v.id=c.version_id WHERE v.film_id=? AND c.status='open'", f["id"])


def agent(db, f: dict, s: dict) -> claude.Reply:
    from luxe.runner import output
    if s["name"] == "research":
        return claude.run(f"Test data for software. Give 3 simple, well-known facts about: {f['title']}. One short sentence each.", schema=FACTS, model="haiku")
    if s["name"] == "script":
        facts = output(db, f["id"], "research")["facts"]
        old, notes = prev(db, f, "script"), [c["text"] for c in comments(db, f)]
        more = f"\nThe last script: {json.dumps(script_of(db, f)['lines'], ensure_ascii=False)}\nThe owner's comments, change only what they ask for: {json.dumps(notes, ensure_ascii=False)}" if old and notes else ""
        return claude.run("Test data for software. Write 5 short spoken lines for a video. te: natural spoken Telugu in English letters. te_script: the same in Telugu script. "
                          "en: English meaning. sources: numbers of the facts used, or an empty list.\nFacts: "
                          + json.dumps([{"number": i + 1, **x} for i, x in enumerate(facts)]) + more, schema=SCRIPT, model="haiku")
    return claude.run("Score this test script for clarity from 1 to 5, with one short reason: " + json.dumps([x["en"] for x in script_of(db, f)["lines"]]), schema=SCORE, model="haiku")


def work(db, f: dict, s: dict) -> dict:
    from luxe.runner import output
    d, rnd = core.folder(f["id"]), s["round"]
    if s["name"] == "voice":
        lines, out = script_of(db, f)["lines"], []
        for i, x in enumerate(lines):
            text = x["en"] if f["language"] == "en" else x["te"]
            sec = round(min(9.0, max(6.0, len(text.split()) * .45)), 2)
            key = hashlib.sha256(f"{text}|{sec}".encode()).hexdigest()[:16]
            p = _cache() / f"voice_{key}.wav"
            if not p.exists():
                t = p.with_suffix(f".{os.getpid()}.part.wav")
                ff.run("-f", "lavfi", "-i", f"sine=f={220 + 40 * i}:d={sec}:r=48000", "-af", "tremolo=f=5:d=0.8,volume=0.5", t)
                t.replace(p)
            out.append({"line": x["id"], "seconds": sec, "file": str(p.relative_to(DATA))})
        return {"lines": out}
    if s["name"] == "shots":
        old = prev(db, f, "final")
        meta = json.loads(old["meta"]) if old else {}
        revs, hit = dict(meta.get("revs", {})), []
        for c in comments(db, f):
            if c["t"] is not None and not c["changes_words"]:
                hit += [x["shot"] for x in meta.get("timeline", []) if x["t0"] <= c["t"] < x["t1"]]
        for n in set(hit):
            revs[str(n)] = revs.get(str(n), 0) + 1
        before = {x["file"] for x in meta.get("timeline", [])}
        shots, made, t0 = [], [], 0.0
        for i, v in enumerate(output(db, f["id"], "voice", rnd)["lines"], 1):
            rev = revs.get(str(i), 0)
            key = hashlib.sha256(f"grey1|{i}|{v['seconds']}|{rev}".encode()).hexdigest()[:16]
            p = _cache() / f"shot_{key}.mp4"
            if not p.exists():
                _shot(p, i, v["seconds"], rev)
            if str(p.relative_to(DATA)) not in before:
                made.append(i)
            shots.append({"shot": i, "t0": t0, "t1": t0 + v["seconds"], "file": str(p.relative_to(DATA)), "sha256": core.sha(p)})
            t0 += v["seconds"]
        kept = [x["shot"] for x in shots if x["shot"] not in made]
        text = "" if not old else (f"Made again: shot {', '.join(map(str, made))}. " if made else "No shot was made again. ") + (f"Kept: shot {', '.join(map(str, kept))}." if kept else "")
        return {"timeline": shots, "revs": revs, "change_plan": text.strip(), "made": made}
    if s["name"] == "edit":
        tl, voice = output(db, f["id"], "shots", rnd)["timeline"], output(db, f["id"], "voice", rnd)["lines"]
        clean, final = d / f"clean_r{rnd}.mp4", d / f"film_r{rnd}_{f['language']}.mp4"
        n = len(tl)
        ins = [a for x in tl for a in ("-i", DATA / x["file"])] + [a for x in voice for a in ("-i", DATA / x["file"])]
        raw, wav, t1, t2 = d / "raw.wav", d / "mix.wav", d / "part1.mp4", d / "part2.mp4"
        ff.run(*ins, "-i", checks.OUTRO, "-filter_complex",
               "".join(f"[{n + i}:a]aresample=48000,aformat=channel_layouts=stereo[s{i}];" for i in range(n)) + f"[{2 * n}:a]aresample=48000,aformat=channel_layouts=stereo[so];"
               + "".join(f"[s{i}]" for i in range(n)) + f"[so]concat=n={n + 1}:v=0:a=1[s]", "-map", "[s]", "-c:a", "pcm_s24le", raw)
        ff.level(raw, wav)
        audio = ["-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart"]
        ff.run(*[a for x in tl for a in ("-i", DATA / x["file"])], "-i", checks.OUTRO, "-i", checks.MARK, "-i", wav, "-filter_complex",
               "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[a0];[{n}:v]format=yuv420p,setsar=1,fps=30[o];[a0][o]concat=n=2:v=1:a=0,split[v1][x];"
               f"[x][{n + 1}:v]overlay=enable='lt(t,{tl[-1]['t1']})',format=yuv420p[v2]",
               "-map", "[v1]", *X264, t1, "-map", "[v2]", "-map", f"{n + 2}:a", *X264, *audio, t2)
        t1.replace(clean)
        t2.replace(final)
        raw.unlink()
        wav.unlink()
        return {"file": str(final.relative_to(DATA)), "clean": str(clean.relative_to(DATA))}
    e = output(db, f["id"], "edit", rnd)
    return {"checks": checks.film(DATA / e["file"], clean=DATA / e["clean"])}


X264 = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30"]


def _cache() -> Path:
    """Finished pieces, named by what is in them. The same shot is never rendered twice."""
    p = DATA / "cache" / "greybox"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _shot(p: Path, n: int, sec: float, rev: int) -> None:
    im = Image.new("RGB", (1080, 1920), (44 + 14 * n, 50 + 14 * n, 52 + 14 * n))
    g = ImageDraw.Draw(im)
    f = ImageFont.load_default(120)
    g.rectangle([0, 1250, 1080, 1920], fill=(30 + 10 * n,) * 3)
    g.text((540, 420), f"Shot {n}", font=f, fill=(225, 230, 228), anchor="mm")
    if rev:
        g.text((540, 560), f"take {rev + 1}", font=ImageFont.load_default(70), fill=(197, 171, 92), anchor="mm")
    still, box = p.with_suffix(f".{os.getpid()}.still.png"), p.with_suffix(f".{os.getpid()}.box.png")
    im.save(still)
    crate = Image.new("RGB", (380, 380), (120, 126, 124))
    mark = Image.open(BRAND / "LUXE_app_icon.png").convert("RGB").resize((180, 180))
    crate.paste(mark, (100, 100))
    crate.save(box)
    t = p.with_suffix(f".{os.getpid()}.part.mp4")
    ff.run("-loop", 1, "-framerate", 30, "-i", still, "-loop", 1, "-framerate", 30, "-i", box, "-filter_complex",
           f"[0][1]overlay=x='80+t*80':y='930+30*sin(3*t)',setsar=1,format=yuv420p", "-t", sec, *X264, t)
    t.replace(p)
    still.unlink()
    box.unlink()


def finish(c, f: dict) -> None:
    rows = {r["name"]: json.loads(r["output"]) for r in c.execute("SELECT name,output FROM steps WHERE film_id=? AND round=?", (f["id"], f["round"]))}
    if f["status"] == "writing":
        lines = rows["script"]["lines"]
        for i, x in enumerate(lines, 1):
            x.update(id=i, factual=bool(x["sources"]))
        facts = json.loads(c.execute("SELECT output FROM steps WHERE film_id=? AND name='research' AND status='done' ORDER BY round DESC LIMIT 1", (f["id"],)).fetchone()[0])["facts"]
        plan = "Script changed from your comments." if f["round"] > 1 else ""
        core.script_ready(c, f["id"], {"lines": lines, "sources": [{"number": i, "title": "Test fact, not checked", "claim": x["claim"], "confidence": "test"} for i, x in enumerate(facts, 1)]}, plan)
    else:
        sh = rows["shots"]
        core.final_ready(c, f["id"], DATA / rows["edit"]["file"], rows["checks"]["checks"],
                         {"timeline": sh["timeline"], "revs": sh["revs"], "score": rows["score"]}, sh["change_plan"])
    c.execute("UPDATE comments SET status='done' WHERE status='open' AND version_id IN(SELECT id FROM versions WHERE film_id=?)", (f["id"],))
