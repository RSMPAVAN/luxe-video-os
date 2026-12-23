"""The five-minute bulletin, as an engine for the core. Built here: story order, lengths, facts checked, anchor script with sources for every line.
The video part comes with the anchor (milestone N2): fill in make_video()."""
from __future__ import annotations

import json

from luxe import claude, core
from luxe.config import DATA
from luxe.db import event
from news import grouping, safe
from news.db import config, feeds
from news.desk import CLOSE, OPENING
from news.post import today, check_research, for_claude, notes, output, reader_prompt, reader_row, reports, subject_row, text_of
from news.telugu import latin
from news.words import DATA_RULE, READER, SAFETY, SCRIPT, STANDARDS, STYLE, VERIFY_MANY, copied, judge, merge_careful, unsourced_numbers, wrap

WRITING = [["research", "agent", "Verifier"], ["write", "agent", "Bulletin Producer"], ["standards", "agent", "Standards Editor"], ["reader", "agent", "Second Reader"]]
FACT_CHECK = [["standards", "agent", "Standards Editor"]]         # after the owner changed words by hand
PRODUCTION = [["video", "work", "Bulletin Producer"], ["checks", "work", "Bulletin Producer"]]
WORDS_PER_SECOND = 1.7                                             # calm Telugu news reading. A guess until the voice is chosen: measure it in N2
AUTO_ROUNDS = 2


def line_up(db, film_id: int) -> list[dict]:
    return db.all("SELECT l.*, s.title, s.area, s.political FROM news_lineups l JOIN news_stories s ON s.id=l.story_id WHERE l.film_id=? ORDER BY pos", film_id)


def seconds(lines: list[dict]) -> float:
    return round(sum(len(x["te_script"].split()) for x in lines) / WORDS_PER_SECOND, 1)


def targets(line: list[dict]) -> dict[str, int]:
    out = {"opening": OPENING}
    for x in line:
        out[x["part"]] = out.get(x["part"], 0) + x["seconds"]
    return {**out, "close": CLOSE}


def script_problems(d: dict, research: dict, line: list[dict], items: dict[int, dict]) -> list[dict]:
    claims = {c["number"]: c for s in research["stories"] for c in s["claims"]}
    texts = [t for r in items.values() for t in (r["title"], r["summary"]) if t]
    out = []
    for n, x in enumerate(d["lines"], 1):
        if x["factual"] and not set(x["claims"]) & set(claims):
            out.append({"where": f"line {n}", "what": "A fact without a claim number", "fix": "Name the claims it stands on, or cut the line."})
        if run := copied(x["te_script"], texts):
            out.append({"where": f"line {n}", "what": f"These words are taken from a report: {run}", "fix": "Say it in your own words."})
        if bad := unsourced_numbers(x["te_script"], *[c["claim"] for c in claims.values()], *map(text_of, items.values())):
            if x["part"] not in ("opening", "close"):
                out.append({"where": f"line {n}", "what": f"Numbers that are in no report: {', '.join(bad)}", "fix": "Use only numbers from the claims."})
    order = ["opening", *dict.fromkeys(x["part"] for x in line), "close"]
    got = list(dict.fromkeys(x["part"] for x in d["lines"]))
    if got != order:
        out.append({"where": "order", "what": f"The parts are {', '.join(got)}", "fix": f"Keep exactly this order: {', '.join(order)}"})
    want, have = sum(targets(line).values()), seconds(d["lines"])
    if not .75 * want <= have <= 1.15 * want:
        out.append({"where": "length", "what": f"About {have:.0f} seconds, planned {want}", "fix": f"Use about {want * WORDS_PER_SECOND:.0f} words in all."})
    return out


def _items(db, research: dict) -> dict[int, dict]:
    return {r["id"]: r for s in research["stories"] for i in s["items"] for r in db.all("SELECT * FROM news_items WHERE id=?", i)}


def numbered(db, good: dict, by_id: dict) -> list[dict]:
    """Every report behind the script, with one numbering, for the Second Reader."""
    rows = [r for x in good.values() for n, i in enumerate(x["items"], 1) if n in x["same_event"] for r in db.all("SELECT * FROM news_items WHERE id=?", i)]
    return [{**r, "number": n, "outlet": by_id.get(r["feed"], {}).get("outlet", r["feed"]), "official": bool(by_id.get(r["feed"], {}).get("official"))} for n, r in enumerate(rows, 1)]


def edited(f: dict) -> dict | None:
    p = core.folder(f["id"]) / "edited.json"
    return json.loads(p.read_text()) if p.exists() else None


def agent(db, f: dict, s: dict) -> claude.Reply:
    line, m, by_id = line_up(db, f["id"]), config()["models"], {x["id"]: x for x in feeds()}
    if s["name"] == "research":
        rs = {x["story_id"]: reports(db, x["story_id"], by_id, 8) for x in line}
        political = [x["story_id"] for x in line if x["political"]]
        r = claude.run(f"""You are the Verifier of a small Telugu news desk. Check each story below on its own and give one answer for each. You have only these reports: no other knowledge, no guessing.
{today()}
{DATA_RULE}

{safe.RULES}
For each story: subject = the safe subject it is about, or "none" (then hold). same_event = the reports about exactly the same event. claims = every fact the bulletin may use, plain English, one fact each, with its reports, and with whose words it is.
When reports differ, list it in conflicts and write the claim with its source. confirmed_by = the official who confirmed a death, accident or crime, or "". careful = every item that fits.
verdict "hold" if the main fact stands on one report that is not official, is a rumour, or if the reports contradict each other on it. Political stories: {political}. They need two different media groups for the main fact.
{wrap("reports", [{"story": k, "title": next(x["title"] for x in line if x["story_id"] == k), "reports": for_claude(v)} for k, v in rs.items()])}""",
                       schema=VERIFY_MANY, model=m["verify"], timeout=900)
        if r.ok:
            out, n = [], 0
            for x in r.data["stories"]:
                if x["story"] not in rs:
                    continue
                y = check_research(x, rs[x["story"]], x["story"] in political)
                for c in y["claims"]:
                    n += 1
                    c["number"] = n                           # one numbering for the whole script
                out.append({**y, "items": [i["id"] for i in rs[x["story"]]]})
            r.data = {"stories": out}
        return r
    research = output(db, f, "research")
    good = {x["story"]: x for x in research["stories"] if x["ok"]}
    line = [x for x in line if x["story_id"] in good]
    if len(line) < 3:
        return claude.Reply(error="Fewer than three stories passed the Verifier")
    if s["name"] == "reader":
        if not output(db, f, "standards")["ok"]:              # it goes back to the writer, there is nothing finished to read
            return claude.Reply(ok=True, data={"skipped": True})
        r = claude.run(reader_prompt([{k: x[k] for k in ("part", "te_script", "on_screen")} for x in output(db, f, "write")["lines"]], numbered(db, good, by_id)),
                       schema=READER, model=m["reader"], timeout=900)
        return r
    if s["name"] == "write":
        t = targets(line)
        old, last, more = output(db, f, "write"), output(db, f, "standards"), ""
        if old:
            more = "\nYour last version:\n" + json.dumps(old, ensure_ascii=False)
            if last and not last["ok"]:
                more += "\nIt was sent back. Fix exactly these problems:\n" + json.dumps(last["problems"], ensure_ascii=False)
            if n := notes(db, f):
                more += "\nThe owner's comments. Change only what they ask for:\n" + json.dumps(n, ensure_ascii=False)
        wrong = db.all("SELECT note_te FROM news_corrections WHERE said_in IS NULL AND note_te<>'' AND film_id IN(SELECT id FROM films WHERE status IN('in_reserve','released'))")
        if wrong:
            more += "\nSay these corrections calmly at the start of the close part:\n" + json.dumps([w["note_te"] for w in wrong], ensure_ascii=False)
        return claude.run(f"""You are the Bulletin Producer of a small Telugu news desk. Write what the anchor says, from the checked claims only.
{today()} Say on which day a thing happened. What is over is told in the past tense.
{DATA_RULE}

{STYLE}

{SAFETY}

Parts in this exact order, with length in seconds and about how many Telugu words: {", ".join(f"{k} {v} s ({v * WORDS_PER_SECOND:.0f} words)" for k, v in t.items())}.
- opening: greeting, then the three main headlines in one short sentence each. close: what to watch next, only if the claims say it, then goodbye.
- one line is one spoken sentence, at most 16 words. te_script in Telugu script, en its plain English meaning.
- factual true for every line that states anything about the world, with the claim numbers it stands on. story: the story's number, 0 for greeting and goodbye.
- on_screen: for the graphics team, in English, short: "anchor", "map: Kurnool", "number: 12 trains", "chart: ...", "headline card". Anchor only in opening, the first line of main, and close. Never a photo of the event.
{wrap("stories", [{"part": x["part"], "story": x["story_id"], "claims": [{k: c[k] for k in ("number", "claim")} for c in good[x["story_id"]]["claims"]],
                   "differences": good[x["story_id"]]["conflicts"], "not_known": good[x["story_id"]]["not_known"]} for x in line])}
{more}""", schema=SCRIPT, model=m["bulletin"], timeout=1200)
    e = edited(f) if [p[0] for p in json.loads(f["plan"])] == ["standards"] else None
    if e:                                                     # the owner's own words: only compared with the sources, never sent back
        d = {"lines": e["script"]["lines"]}
        claims = [{"number": x["number"], "claim": x["claim"]} for x in e["script"]["sources"]]
    else:
        d, items = output(db, f, "write"), _items(db, research)
        if bad := script_problems(d, research, line, items):
            return claude.Reply(ok=True, data={"ok": False, "problems": bad, "careful": []})
        claims = [{"number": c["number"], "claim": c["claim"]} for x in good.values() for c in x["claims"]]
    r = claude.run(f"""You are the Standards Editor of a small Telugu news desk. You did not write this script and you see it for the first time. Compare every line with the claims before the owner sees it.
{DATA_RULE}

{SAFETY}

ok is false if a line says more than its claims, tells one side's words as a fact, breaks a safety rule, or is unclear or wrong Telugu. List each problem with where (the line number), what and fix. serious is true for all of these except small matters of language. No matters of taste.
{wrap("script", [{"line": n, **{k: x.get(k) for k in ("te_script", "en")}, "claims": x.get("claims", x.get("sources"))} for n, x in enumerate(d["lines"], 1)])}
{wrap("claims", claims)}""", schema=STANDARDS, model=m["standards"], timeout=900)
    if r.ok:
        r.data = judge(r.data)
    return r


def make_video(db, f: dict, script: dict) -> dict:
    """N2 fills this in. It gets the approved script and returns {"file": path inside DATA, "timeline": [{"shot","t0","t1"}]}.

    What it needs is already in the script: every line has part, seconds, on_screen and sources."""
    raise RuntimeError("The anchor and the bulletin video are not built yet. The script is approved and kept.")


def work(db, f: dict, s: dict) -> dict:
    if s["name"] == "video":
        v = db.one("SELECT path FROM versions WHERE film_id=? AND kind='script' ORDER BY number DESC LIMIT 1", f["id"])
        return make_video(db, f, json.loads((DATA / v["path"]).read_text()))
    from luxe import checks
    e = output(db, f, "video")
    v = db.one("SELECT path FROM versions WHERE film_id=? AND kind='script' ORDER BY number DESC LIMIT 1", f["id"])
    # the film says the script and nothing else, so the script's two news checks are also the film's. Without them it waits for the owner
    return {"checks": checks.film(DATA / e["file"], clean=DATA / e["clean"]) + json.loads((DATA / v["path"]).read_text()).get("checks", [])}


def finish(c, f: dict) -> None:
    rows = {r["name"]: json.loads(r["output"]) for r in c.execute("SELECT name,output FROM steps WHERE film_id=? AND round=?", (f["id"], f["round"]))}
    if f["status"] == "producing":
        v = rows["video"]
        core.final_ready(c, f["id"], DATA / v["file"], rows["checks"]["checks"], {"timeline": v["timeline"]})
        return
    s = rows["standards"]
    c.execute("UPDATE films SET careful=? WHERE id=?", (merge_careful(f["careful"], s["careful"]), f["id"]))
    if "write" not in rows:                                   # words the owner changed himself
        e = edited(f)
        plan = e["note"] + ("" if s["ok"] else " Please look again: " + "; ".join(f"{p['where']}: {p['what']}" for p in s["problems"]))
        core.script_ready(c, f["id"], e["script"], plan[:900])
        return
    last = lambda name: json.loads(c.execute("SELECT output FROM steps WHERE film_id=? AND name=? AND status='done' ORDER BY round DESC LIMIT 1", (f["id"], name)).fetchone()[0])
    if not s["ok"]:
        n = 0
        for r in c.execute("SELECT output FROM steps WHERE film_id=? AND name='standards' AND status='done' ORDER BY round DESC", (f["id"],)):
            if json.loads(r["output"])["ok"]:
                break
            n += 1
        why = "; ".join(f"{p['where']}: {p['what']}" for p in s["problems"])[:300]
        if n <= AUTO_ROUNDS:
            event(c, f["id"], "The Standards Editor sent it back: " + why)
            core.start_round(c, f["id"], "writing", WRITING[1:])
        else:
            core.set_status(c, f["id"], "blocked", "The Standards Editor did not accept it: " + why)
        return
    research = last("research")
    by_id = {x["id"]: x for x in feeds()}
    good = {x["story"]: x for x in research["stories"] if x["ok"]}
    text = " \n ".join(f"{x['te_script']} {x['on_screen']}" for x in rows["write"]["lines"])
    now = [[dict(r) for r in c.execute("SELECT * FROM news_items WHERE story_id=?", (k,))] for k in good]
    rs = [{**dict(r), "outlet": by_id.get(r["feed"], {}).get("outlet", r["feed"])} for x in good.values() for n, i in enumerate(x["items"], 1) if n in x["same_event"]
          for r in c.execute("SELECT * FROM news_items WHERE id=?", (i,))]
    news = [subject_row([rows["reader"]["subject"], *[x["subject"] for x in good.values()]], now, text), reader_row(rows["reader"], [{**r, "number": n} for n, r in enumerate(rs, 1)])]
    if bad := [x for x in news if not x["ok"]]:               # in doubt nothing goes out
        core.set_status(c, f["id"], "expired", "Left out. " + "; ".join(f"{x['check']}: {x['value']}" for x in bad)[:300])
        return
    lines = [{"id": n, "te": " ".join(latin(w) if grouping.TE.search(w) else w for w in x["te_script"].split()), "te_script": x["te_script"], "en": x["en"], "factual": x["factual"],
              "sources": x["claims"], "part": x["part"], "story": x["story"], "on_screen": x["on_screen"], "seconds": seconds([x])} for n, x in enumerate(rows["write"]["lines"], 1)]
    used, sources = {n for x in lines for n in x["sources"]}, []
    for st in research["stories"]:
        for x in st["claims"]:
            if x["number"] in used:
                item = c.execute("SELECT * FROM news_items WHERE id=?", (st["items"][x["reports"][0] - 1],)).fetchone()
                sources.append({"number": x["number"], "title": f"{by_id.get(item['feed'], {}).get('outlet', item['feed'])}: {item['title']}", "link": item["link"], "claim": x["claim"],
                                "confidence": f"{len(x['reports'])} report(s)"})
    core.script_ready(c, f["id"], {"lines": lines, "sources": sources, "seconds": seconds(lines), "checks": news}, "Script changed." if f["round"] > 1 else "")
    c.execute("UPDATE comments SET status='done', change_made='Script changed.' WHERE status='open' AND version_id IN(SELECT id FROM versions WHERE film_id=?)", (f["id"],))
    c.execute("UPDATE news_corrections SET said_in=? WHERE said_in IS NULL AND note_te<>'' AND film_id IN(SELECT id FROM films WHERE status IN('in_reserve','released'))", (f["id"],))
    # an older script he never approved is old news now. One that is approved keeps going until a newer bulletin is finished: the core does that
    for o in c.execute("SELECT id FROM films WHERE kind='bulletin' AND due<? AND status IN('planned','writing','script_wait')", (f["due"],)).fetchall():
        core.set_status(c, o["id"], "expired", "A newer bulletin is ready")
        c.execute("UPDATE steps SET status='failed', error='expired' WHERE film_id=? AND status IN('queued','running')", (o["id"],))
