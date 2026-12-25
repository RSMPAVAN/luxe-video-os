"""The bulletin: what we cover, the anchor check, the copyright check, the time rule and the film. No network, no Claude, no voice model."""
import json
import sqlite3
import subprocess
import time
from datetime import datetime
from pathlib import Path

import pytest
from test_news import NOW, bulletin_claude, desk_db, fill, many  # noqa: F401 - desk_db is a fixture

from luxe import claude, core, ff
from news import anchor, api, bulletin, bulletin_video, channels, db as ndb, desk, rights, safe, spoken

ROOT = Path(__file__).resolve().parents[1]
REFUSED = ROOT / "data" / "voicetest" / "anchor" / "anchor.mp4"      # the clip the owner refused


# -- topics ---------------------------------------------------------------------------------------------------
def kind(title, official=False):
    return safe.subject([title], [], official)[0]


@pytest.mark.parametrize("title", [
    "Cabinet approves new irrigation policy for Andhra Pradesh", "Telangana issues GO on rent for government schools", "CM Revanth launches new bus depot", "Election Commission announces poll dates for Goa",
    "Catherine Pollard appointed interim UN Secretary-General", "Ladakh nominates women to five hill councils", "India, Azerbaijan explore cultural cooperation", "PM Modi arrives in Japan for summit",
    "Lok Sabha passes banking bill", "Google opens AI centre in Visakhapatnam", "1993 చట్టం రద్దుకు తెలంగాణ అసెంబ్లీ తీర్మానం", "ఏపీ కేబినెట్ సమావేశం రేపు", "బీజేపీ రాష్ట్ర అధ్యక్షుడి నియామకం", "కొత్త జీవో జారీ చేసిన ప్రభుత్వం",
    "ఎన్నికల కోసం పాఠశాలలకు సెలవు", "అమెరికా–చైనా వాణిజ్య సంధి పొడిగింపు", "Trump raises tariff"])
def test_neutral_politics_and_world_news_are_covered(title):
    assert kind(title), safe.subject([title], [], False)


@pytest.mark.parametrize("title", [
    "I will call them traitors again: Rahul Gandhi hardens attack on BJP", "KTR hits out at CM Revanth over schemes", "BJP demands report on alleged BRS regime scams", "Exit poll gives Congress 60 seats in assembly", "BJP likely to win Goa election",
    "Who will be the next chief minister of Bihar", "Opinion poll: TDP ahead in assembly election", "Voter list row before assembly election", "Communal tension after minister's speech", "UP to emerge as hub, gold price may rise to 2 lakh",
    "కేసీఆర్ ఫ్యామిలీని నాశనం చేయడానికి హరీశ్ పన్నాగం : ఎమ్మెల్యే బీర్ల అయిలయ్య", "సీఎంపై మండిపడ్డ మంత్రి", "ఎగ్జిట్ పోల్: అసెంబ్లీలో ఎవరికి ఎన్ని సీట్లు", "తదుపరి సీఎం ఎవరు? బీజేపీలో చర్చ", "मुख्यमंत्री पर विपक्ष का पलटवार"])
def test_quarrels_polls_and_guesses_are_not(title):
    assert not kind(title), kind(title)


@pytest.mark.parametrize("title", [
    "Bigg Boss Telugu 10 opens with new technology", "Big Boss house gets AI cameras", "Telugu Indian Idol season 5 dates announced by government", "Shark Tank India startup wins award", "MasterChef winner opens library", "Reality show star appointed tourism ambassador",
    "బిగ్ బాస్ సీజన్ 10 విజేతకు ప్రభుత్వ పురస్కారం", "బిగ్‌బాస్ హౌస్‌మేట్స్‌కు పోలింగ్ సెలవు", "బిగ్‌ బాస్ తెలుగు టెక్నాలజీ", "ఇండియన్ ఐడల్ ఫైనల్ మ్యాచ్", "రియాలిటీ షో టెక్నాలజీ", "बिग बॉस के घर में नई टेक्नोलॉजी technology", "रियलिटी शो पर government notification", "खतरों के खिलाड़ी final"])
def test_reality_shows_never(title):
    assert not kind(title) and safe.never(title)[0] == "a reality show", safe.never(title)


def test_a_reality_show_deep_in_a_report_or_in_our_text_stops_it_too():
    assert not safe.subject(["Metro timings change on Sunday"], ["The change is for the Bigg Boss final."], True)[0]
    assert safe.never("నగరంలో బిగ్ బాస్ వేడుక")[0] and not safe.never("పెద్ద బాస్కెట్‌బాల్ మ్యాచ్, big boost to metro, the boss of BSNL")[0]


@pytest.mark.parametrize("text, what", [
    ("Shocking decision by cabinet", "loud words"), ("A historic decision!", "loud words"), ("సంచలన నిర్ణయం తీసుకున్న ప్రభుత్వం", "loud words"), ("బ్రేకింగ్: కొత్త జీవో", "loud words"), ("सनसनीखेज फैसला", "loud words"), ("ब्रेकिंग न्यूज़: नई नीति", "loud words"),
    ("BJP set to win the election", "a prediction"), ("Gold price may rise next week", "a prediction"), ("The bill is likely to pass", "a prediction"), ("ధర పెరిగే అవకాశం ఉంది", "a prediction"), ("కాంగ్రెస్ గెలుస్తుందని చెప్పారు", "a prediction"), ("कांग्रेस जीतेगी", "a prediction"),
    ("अगला मुख्यमंत्री कौन", "a prediction")])
def test_loud_words_and_guesses_are_found_in_our_own_text(text, what):
    assert safe.own_words(text, "politics")[0] == what


@pytest.mark.parametrize("text", ["The cabinet approved the bill on 24 December", "Viral fever cases fall in the city", "ప్రభుత్వం కొత్త జీవో ఇచ్చింది", "పోలింగ్ జనవరి 12న", "సరికొత్త రైలు జనవరి 1 నుంచి నడుస్తుంది", "सरकार ने नई नीति को मंज़ूरी दी", "The minister won the 2024 election by 4,000 votes", "Ground-breaking ceremony on Friday"])
def test_calm_text_passes(text):
    assert safe.own_words(text, "politics") == ("", "")


def test_only_a_weather_office_may_say_what_is_likely():
    assert safe.own_words("Rain is likely to continue, says IMD", "weather") == ("", "") and safe.own_words("The talks are likely to continue", "politics")[0] == "a prediction"


def test_the_agents_are_told_the_same_rules():
    assert "reality show" in safe.RULES and "GO" in safe.RULES and "politics" in safe.KINDS and "party politics or elections" not in safe.NEVER_NAMES


# -- pictures we may use ----------------------------------------------------------------------------------------
PHOTO = {"kind": "photo", "what": "Charminar", "source": "https://commons.wikimedia.org/wiki/File:C.jpg", "licence": "CC BY-SA 4.0", "credit": "Some One, CC BY-SA 4.0"}


def test_the_copyright_check():
    good = [rights.own("map"), PHOTO, {"kind": "official", "what": "PIB", "source": "https://www.pib.gov.in/x", "credit": "PIB"}]
    assert rights.row(good)["ok"] and rights.row([])["ok"] is False
    for bad, why in (({**PHOTO, "licence": "CC BY-NC 4.0"}, "no free licence"), ({**PHOTO, "licence": ""}, "none given"), ({**PHOTO, "source": ""}, "no source"), ({**PHOTO, "credit": " "}, "not named"), ({**PHOTO, "source": "https://www.eenadu.net/a.jpg"}, "not from Wikimedia"),
                     ({**PHOTO, "source": "https://commons.wikimedia.org.evil.in/a.jpg"}, "not from Wikimedia"), ({"kind": "own", "drawn_as": "found it"}, "who drew it"), ({"kind": "official", "source": "https://a.in", "credit": "x"}, "not from an office"), (None, "without a note"), ({"kind": "web"}, "without a note")):
        r = rights.row([*good, bad])
        assert not r["ok"] and why in r["value"], (bad, r)


# -- the anchor -------------------------------------------------------------------------------------------------
LIVELY = {"seconds": 14, "looked_at": 14, "face_seen": 1, "two_faces": 0, "blinks": 4, "blinks_per_minute": 17, "travel": .2, "turn": .12, "tilt": 2, "brows": .1, "mouth": .1, "body": .02, "hands_seen": 1.6, "hands_share": .4, "gestures": 3}


def test_every_missing_movement_refuses_the_anchor():
    assert anchor.judge(LIVELY) == []
    for change, why in (({"blinks_per_minute": 0}, "blink"), ({"blinks_per_minute": 80}, "too often"), ({"travel": .03}, "head"), ({"turn": .02}, "head"), ({"body": .005}, "body"), ({"hands_share": 0}, "hands do not move"), ({"gestures": 0}, "hands do not move"),
                        ({"hands_seen": 0}, "not in the picture"), ({"face_seen": .3}, "one clear face"), ({"seconds": 4}, "only 4 seconds")):
        assert why in " ".join(anchor.judge({**LIVELY, **change})), change


tools = pytest.mark.skipif(not (anchor.VENV.exists() and anchor.FACE.exists() and REFUSED.exists()), reason="the anchor tools or the test clip are not on this Mac")


@tools
def test_the_clip_the_owner_refused_is_refused(desk_db):
    r = anchor.check(REFUSED)
    assert not r["ok"] and "head hardly" in r["value"] and "hands do not move" in r["value"], r


@tools
def test_made_up_clips(desk_db, tmp_path):
    p = subprocess.run([anchor.VENV, ROOT / "tests" / "anchor_clips.py", REFUSED, tmp_path, "mouth", "zoom", "hands_still", "alive"], capture_output=True, text=True)
    assert not p.returncode, p.stderr[-500:]
    r = {k: anchor.check(tmp_path / f"{k}.mp4") for k in ("mouth", "zoom", "hands_still", "alive")}
    assert r["alive"]["ok"], r["alive"]
    assert all(w in r["mouth"]["value"] for w in ("blink", "head", "body", "hands")), "only the mouth moves"
    assert not r["zoom"]["ok"] and "head" in r["zoom"]["value"], "a moving camera is not a moving person"
    assert r["hands_still"]["value"] == "Refused: the hands do not move"


def test_no_bulletin_without_an_anchor(desk_db, monkeypatch):
    db = desk_db.db
    fill(db, NOW)
    due = desk.next_bulletin(NOW).timestamp()
    assert desk.start_bulletin(db, due - 3600) is None and not db.all("SELECT 1 FROM films WHERE kind='bulletin'"), "no Claude is spent on a script that has no anchor"
    b = api.bulletin(db, NOW)
    assert b["state"] == "stopped" and b["say"] == anchor.NOT_YET and b["anchor_ready"] is False
    with pytest.raises(core.Refused, match="no anchor video yet"):
        anchor.perform(Path("x.wav"), db.path.parent / "none.mp4")
    monkeypatch.setitem(anchor.ENGINES, "", lambda sound, to: None)      # one is there: at 6:30 it starts, not before
    with db.tx() as c:
        c.execute("UPDATE news_stories SET updated=?", (due - 4 * 3600,))
    assert desk.start_bulletin(db, due - 151 * 60) is None and desk.start_bulletin(db, due - 149 * 60)


# -- the time rule ----------------------------------------------------------------------------------------------
OK = [{"check": n, "ok": True, "value": "x"} for n in ("outro", "studio mark", "anchor", "copyright")]
due_in = lambda s: time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + s))      # the database looks at the real clock, so these bulletins have a time that is just over
SCRIPT = {"lines": [{"id": 1, "te": "a", "te_script": "a", "en": "a", "factual": False}], "sources": [], "checks": [{"check": n, "ok": True, "value": ""} for n in core.NEWS_CHECKS]}


def film_file(db, i, n=1):
    p = core.folder(i) / f"b{n}.mp4"
    p.write_bytes(b"film %d" % n)
    return p


@pytest.fixture
def ready(desk_db, monkeypatch):
    """A finished bulletin that was emailed an hour ago and waits. Its time was two minutes ago."""
    real = time.time

    def make(checks=OK, due=None, made=3600):
        due = due or due_in(-120)
        with monkeypatch.context() as m, desk_db.db.tx() as c:
            m.setattr(time, "time", lambda: real() - made)
            i = core.new_film(c, kind="bulletin", show="bulletin", title="B", due=due)
            core.start_round(c, i, "writing", bulletin.WRITING, new_round=False)
            core.script_ready(c, i, SCRIPT)
            core.final_ready(c, i, film_file(desk_db.db, i), checks, {"caption": "words", "editions": {}})
            c.execute("UPDATE steps SET status='done' WHERE film_id=?", (i,))
        return i
    desk_db.make = make
    return desk_db


def test_without_an_answer_it_goes_out_at_its_time_and_not_as_his_yes(ready):
    db, i = ready.db, ready.make()
    assert ready.status(i) == "final_wait", "he gets the hour between email and time"
    assert desk.time_rule(db, time.time() - 300) == [] and ready.status(i) == "final_wait"
    assert desk.time_rule(db, time.time()) == [i] and ready.status(i) == "in_reserve"
    a = db.one("SELECT * FROM approvals WHERE film_id=? AND kind='final'", i)
    assert a["decided_by"] == "time rule" and not db.all("SELECT 1 FROM approvals WHERE decided_by='owner'")
    assert api.how(db, i) == "It went out by the time rule: no answer by its time"
    assert channels.state(ready.status(i)) == "Ready, waiting for accounts" and list((core.DATA / "release").glob(f"*_{i}_te/b1.mp4"))


def test_his_no_and_his_comment_stop_it(ready):
    db, i = ready.db, ready.make()
    core.decide(db, i, ready.ver(i, "final")["id"], "reject")
    j = ready.make(due=due_in(-240))
    core.decide(db, j, ready.ver(j, "final")["id"], "rework", [{"text": "The map is wrong"}])
    assert desk.time_rule(db, time.time()) == [] and (ready.status(i), ready.status(j)) == ("rejected", "producing")
    with db.tx() as c:                                        # the changed film is ready: only his yes sends it out
        core.final_ready(c, j, film_file(db, j, 2), OK, {"caption": "w"})
    assert desk.time_rule(db, time.time() + 3600) == [] and ready.status(j) == "final_wait"
    with pytest.raises(core.Refused, match="needs his yes"):  # another caller does not get around it
        core.by_time(db, j)
    ready.yes(j, "final")
    assert ready.status(j) == "in_reserve" and api.how(db, j) == "You approved it"


@pytest.mark.parametrize("missing", ["anchor", "copyright"])
def test_the_database_refuses_a_bulletin_without_both_checks(ready, missing):
    db, i = ready.db, ready.make([x for x in OK if x["check"] != missing])
    assert desk.time_rule(db, time.time()) == [] and desk.time_rule(db, time.time()) == [] and ready.status(i) == "final_wait"
    assert len(db.all("SELECT 1 FROM events WHERE film_id=? AND what LIKE 'did not go out by itself: %'", i)) == 1, "the reason is written down once"
    with pytest.raises(sqlite3.IntegrityError, match="anchor check and the copyright check"), db.tx() as c:
        c.execute("INSERT INTO approvals(film_id,kind,version_id,decision,words,at,decided_by) VALUES(?,'final',?,'approve','x',?,'checks')", (i, ready.ver(i, "final")["id"], time.time()))
    with pytest.raises(core.Refused, match="anchor check"):
        ready.yes(i, "final")                                 # not even with his yes: he would not know that a check is missing
    j = ready.make([{**x, "ok": x["check"] != missing} for x in OK], due=due_in(-240))
    assert ready.status(j) == "blocked" and missing in ready.film(j)["blocked_why"]


def test_the_database_refuses_it_before_its_time(ready):
    db, i = ready.db, ready.make(due=due_in(3600))
    with pytest.raises(sqlite3.IntegrityError, match="not yet time"), db.tx() as c:
        c.execute("INSERT INTO approvals(film_id,kind,version_id,decision,words,at,decided_by) VALUES(?,'final',?,'approve','x',?,'checks')", (i, ready.ver(i, "final")["id"], time.time()))


def test_a_late_film_waits_half_an_hour_and_an_old_one_stays_home(ready):
    i = ready.make(made=60)
    assert desk.time_rule(ready.db, time.time()) == [] and ready.status(i) == "final_wait"
    with pytest.raises(core.Refused, match="half an hour"):
        core.by_time(ready.db, i)
    j = ready.make(due=due_in(-1800), made=1900)
    assert desk.time_rule(ready.db, time.time()) == [j]
    k = ready.make(due=due_in(-4 * 3600), made=5 * 3600)
    with pytest.raises(core.Refused, match="too late"):
        core.by_time(ready.db, k)
    assert desk.time_rule(ready.db, time.time()) == [] and ready.status(k) == "expired"


# -- what a bulletin covers -------------------------------------------------------------------------------------
def test_no_hour_falls_between_two_bulletins():
    conf, morning, night = ndb.config(), datetime(2026, 12, 26, 9), datetime(2026, 12, 26, 21)
    a, b = desk.covers(morning, conf), desk.covers(night, conf)
    assert a[1] == b[0] and datetime.fromtimestamp(a[1]).hour == 6 and conf["clock"]["email_by"] == 60 and conf["clock"]["next"] == ["09:00", "21:00"]


def test_a_story_is_told_in_one_bulletin_only(ready):
    fill(ready.db, NOW)
    i = ready.make()
    with ready.db.tx() as c:
        c.execute("INSERT INTO news_lineups VALUES(?,1,'main',1,70)", (i,))
        assert 1 not in [x["story"] for x in desk.line_up(c, NOW, 0)]


def test_major_news_after_the_email(ready):
    db, i, now = ready.db, ready.make(due=time.strftime("%Y-%m-%d %H:%M", time.localtime(NOW + 7200))), time.time()
    fill(db, NOW - 9000)
    with db.tx() as c:
        for n, (part, s) in enumerate((("main", 1), ("telangana", 3), ("world", 4)), 1):
            c.execute("INSERT INTO news_lineups VALUES(?,?,?,?,50)", (i, n, part, s))
    many(db, 1, "Cabinet approves new textile policy", ("central",), 70, 500)
    with db.tx() as c:
        c.execute("UPDATE news_stories SET first_at=?, updated=? WHERE score=70", (now + 5, now + 5))
    assert desk.major_news(db, now + 10) is None, "ordinary news waits for the next bulletin"
    with db.tx() as c:
        c.execute("UPDATE news_stories SET score=95 WHERE score=70")
    big = db.one("SELECT id FROM news_stories WHERE score=95")["id"]
    assert desk.major_news(db, now + 2 * 3600) is None, "too late to make the film again"
    assert desk.major_news(db, now + 10) == i and ready.status(i) == "writing"
    assert [(r["part"], r["story_id"]) for r in db.all("SELECT * FROM news_lineups WHERE film_id=? ORDER BY pos", i)] == [("main", big), ("andhra", 1), ("telangana", 3), ("world", 4)]
    due = time.mktime(time.strptime(ready.film(i)["due"], "%Y-%m-%d %H:%M"))
    desk.keep_the_old_one(db, due - 60)
    assert ready.status(i) == "writing"
    desk.keep_the_old_one(db, due + 1)                        # the new version is not ready: the emailed one is used, and the time rule (tested above, on the real clock) sends it out
    assert ready.status(i) == "final_wait" and not db.all("SELECT 1 FROM news_lineups WHERE story_id=?", big), "the big story is free for the next bulletin"


# -- posting ----------------------------------------------------------------------------------------------------
def test_nothing_is_posted_while_no_account_is_connected(ready, monkeypatch):
    db, i = ready.db, ready.make(due=time.strftime("%Y-%m-%d %H:%M", time.localtime(NOW - 60)))
    with pytest.raises(core.Refused, match="not ready"):
        channels.post(db, i, "youtube")
    ready.yes(i, "final")
    for name in ("youtube", "instagram"):
        with pytest.raises(core.Refused, match="not connected yet"):
            channels.post(db, i, name)
    assert ready.status(i) == "in_reserve" and not any(x["connected"] for x in channels.listing())
    monkeypatch.setitem(channels.SENDERS, "youtube", lambda f, v: "")
    with pytest.raises(core.Refused, match="did not confirm"):
        channels.post(db, i, "youtube")
    assert ready.status(i) == "in_reserve", "never called posted without an answer from the platform"
    monkeypatch.setitem(channels.SENDERS, "youtube", lambda f, v: "https://youtu.be/x")
    assert channels.post(db, i, "youtube") and channels.state(ready.status(i)) == "Posted"


def test_the_addresses(ready, monkeypatch):
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient
    app = FastAPI()
    app.add_exception_handler(core.Refused, lambda _, e: JSONResponse({"detail": str(e)}, 400))
    app.include_router(api.router(ready.db), prefix="/api")
    web, i = TestClient(app), ready.make(due=desk.next_bulletin(time.time()).strftime("%Y-%m-%d %H:%M"))
    b = web.get("/api/news/bulletin").json()
    assert b["id"] == i and b["state"] == "final_wait" and "If you do not answer, it goes out at 9:00" in b["next"] and [s["state"] for s in b["steps"]][-2:] == ["now", "next"]
    assert web.get("/api/news/posts").json()["today"] == [] and len(web.get("/api/news/channels").json()["channels"]) == 2
    assert web.post(f"/api/news/{i}/post/instagram").status_code == 400 and web.post(f"/api/news/{i}/open").json()["detail"] == "This item has no ready folder yet."
    opened = []
    monkeypatch.setattr(api.subprocess, "run", lambda a, **k: opened.append(a))
    ready.yes(i, "final")
    assert web.post(f"/api/news/{i}/open").json()["ok"] and opened[0][1].endswith(f"_{i}_te")


# -- the voice --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("written, said", [
    ("2047 నాటికి 100 గిగావాట్ల గురి", "రెండు వేల నలభై ఏడు నాటికి వంద గిగావాట్ల గురి"), ("రూ.5,194 కోట్లు ఇచ్చారు", "ఐదు వేల నూట తొంభై నాలుగు కోట్ల రూపాయలు ఇచ్చారు"), ("200 మంది, 1 గంట", "రెండు వందల మంది, ఒక గంట"), ("4.5% పెరిగింది", "నాలుగు పాయింట్ ఐదు శాతం పెరిగింది"),
    ("26–28 వరకు", "ఇరవై ఆరు నుంచి ఇరవై ఎనిమిది వరకు"), ("BSNL కొత్త సేవ", "బీఎస్ఎన్ఎల్ కొత్త సేవ"), ("1,25,432 ఇళ్లు", "లక్ష ఇరవై ఐదు వేల నాలుగు వందల ముప్పై రెండు ఇళ్లు"), ("మొత్తం 300", "మొత్తం మూడు వందలు"), ("2 కోట్ల మంది", "రెండు కోట్ల మంది")])
def test_numbers_are_said_in_words(written, said):
    assert spoken.say(written) == said and not spoken.problem(written)


def test_what_the_voice_can_not_say_goes_back_to_the_writer():
    assert spoken.problem("Microsoft కొత్త కేంద్రం") == "Microsoft"
    d = {"lines": [{"part": "main", "story": 1, "te_script": "Microsoft సంచలన నిర్ణయం", "en": "x", "factual": False, "claims": []}]}
    bad = " ".join(x["what"] for x in bulletin.script_problems(d, {"stories": []}, [], {}))
    assert "can not say: Microsoft" in bad and "loud words" in bad


# -- the film ---------------------------------------------------------------------------------------------------
def test_the_whole_bulletin_with_any_anchor(desk_db, monkeypatch):
    """Script to finished film with a made-up voice and a moving test picture as the anchor. The anchor's numbers are given, the rest is really made and measured."""
    db, tmp = desk_db.db, desk_db.db.path.parent
    fill(db, NOW)
    with db.tx() as c:
        c.execute("UPDATE news_items SET title='Rain in Vijayawada' WHERE story_id=1")
    monkeypatch.setattr(claude, "run", bulletin_claude())
    monkeypatch.setattr(bulletin, "script_problems", lambda *a: [])

    def voice(script, folder):
        one = tmp / "tone.wav"
        ff.run("-f", "lavfi", "-i", "sine=frequency=300:duration=0.9", "-af", "tremolo=f=6:d=0.7", one)
        return {**bulletin_video.join([(x["id"], one) for x in script["lines"]][:99], folder / "voice.wav"), "voice": "test", "credit": "Test voice", "listen": []}

    def engine(sound, to):
        ff.run("-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=25", "-t", ff.info(sound)["seconds"], "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", to)
    monkeypatch.setattr(bulletin_video, "voice", voice)
    monkeypatch.setattr(bulletin_video, "config", lambda: {**ndb.config(), "tall": False})
    monkeypatch.setattr(bulletin, "config", lambda: {**ndb.config(), "tall": False})
    monkeypatch.setitem(anchor.ENGINES, "", engine)
    monkeypatch.setattr(anchor, "DATA", tmp / "numbers")     # "cache" is shared by all test runs: made-up numbers must not stay there
    monkeypatch.setattr(anchor, "measure", lambda clip: LIVELY)
    i = desk.start_bulletin(db, NOW, force=True)
    desk_db.drain(desk_db.runner())
    v = desk_db.ver(i, "final")
    assert v, (desk_db.film(i)["blocked_why"], db.all("SELECT name,status,error FROM steps WHERE film_id=?", i))
    rows = {x["check"]: x for x in json.loads(v["checks"])}
    assert not [x for x in rows.values() if not x["ok"]] and desk_db.status(i) == "final_wait", "it waits for his answer, although all checks passed"
    assert {"anchor", "copyright", "outro", "studio mark", "story pictures", "AI label"} <= set(rows) and not core.NEWS_CHECKS & set(rows)
    meta = json.loads(v["meta"])
    assert "AI" in meta["caption"] and "Test voice" in meta["caption"] and meta["editions"]["16:9"] == v["path"] and any(r.get("drawn_as") == "map" for r in meta["rights"])
    b = api.bulletin(db, NOW)
    assert b["video"]["16:9"].startswith("/files/films/") and b["checks"]
    # the same bulletin with an anchor in which only the mouth moves
    monkeypatch.setattr(anchor, "measure", lambda clip: {**LIVELY, "hands_share": 0, "travel": .02})
    later = desk.next_bulletin(NOW).timestamp() + 60
    fill_again(db, later)
    j = desk.start_bulletin(db, later, force=True)
    for p in (tmp / "numbers" / "cache" / "anchor").glob("*.json"):
        p.unlink()
    desk_db.drain(desk_db.runner())
    assert desk_db.status(j) == "blocked" and "stopped by the anchor check" in desk_db.film(j)["blocked_why"] and not desk_db.ver(j, "final")


def fill_again(db, at):
    """Fresh stories: those of the first bulletin are not told twice."""
    with db.tx() as c:
        for n, area in enumerate(("andhra", "telangana", "world"), 11):
            c.execute("INSERT INTO news_stories(id,title,area,score,status,first_at,updated) VALUES(?,?,?,?,'verified',?,?)", (n, f"story {n}", area, 90, at, at))
            for feed in ("uni", "vaartha"):
                c.execute("INSERT INTO news_items(feed,guid,title,link,summary,at,got,story_id) VALUES(?,?,?,?,'',?,?,?)", (feed, f"{n}{feed}", f"{feed} {n} rain report", f"https://example.in/{n}{feed}", at, at, n))
