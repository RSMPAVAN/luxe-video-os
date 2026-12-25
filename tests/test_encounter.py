"""The Encounter: the week, the script rules, and that nothing is made or released for a living guest without a valid yes."""
import json
import sqlite3
import time
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from luxe import claude, core, server
from luxe.wings import encounter as enc
from luxe.wings import encounter_permit as permit
from luxe.wings import encounter_rules as rules

MON = enc.monday(date.today()) + timedelta(days=7)
WEEK, SUN = MON.isoformat(), (MON + timedelta(days=6)).isoformat()
at = lambda day, hour=8: datetime(MON.year, MON.month, MON.day) + timedelta(days=day, hours=hour)
FIELDS = ["science", "sport", "literature", "cinema and theatre", "medicine"]


def person(n, name, dead=True):
    return {"name": name, "field": FIELDS[n], "who": "someone", "why": "strong", "state": "dead" if dead else "living", "died": "1945-08-18" if dead else "",
            "died_source": "https://archive.org/a" if dead else "", "sacred": False,
            "topics": [{"title": f"Topic {i}", "question": "Why?", "sources": [{"title": "Letters", "link": "https://archive.org/b", "kind": "letter"}]} for i in range(5)]}


def five():
    return [person(0, "Living One", False), person(1, "Old Two"), person(2, "Old Three"), person(3, "Living Four", False), person(4, "Old Five")]


def facts():
    return [{"topic": t, "claim": "c", "words": "w", "title": "T", "link": "https://archive.org/x", "kind": "letter", "confidence": "certain"} for t in range(1, 6) for _ in range(3)]


def line(part, speaker, kind, text, topic=0, **k):
    return {"part": part, "topic": topic, "speaker": speaker, "kind": kind, "te": text, "te_script": text, "en": text, "factual": False, "sources": [], "feeling": "calm",
            "action": "both look at each other", "camera": "wide", "picture": "", "sound": "", "key_words": "", "seconds": 0, **k}


def say(tag, n):
    return " ".join(f"{tag}w{i}" for i in range(n))


def episode():
    best = say("best", 6)
    out = [line("hook", "Guest", "statement", best), line("entry", "Nithya", "greeting", "namaste andi"), line("entry", "Guest", "greeting", "namaste")]
    for t in range(1, 6):
        out += [line("topic", "Nithya", "question", say(f"q{t}", 12), t), line("topic", "Guest", "answer", (best + " " if t == 1 else "") + say(f"a{t}", 45), t, sources=[t * 3]),
                line("topic", "Nithya", "reaction", "avunaa", t), line("topic", "Guest", "pause", "", t, seconds=1.5), line("topic", "Nithya", "follow_up", say(f"f{t}", 10), t),
                line("topic", "Guest", "interruption" if t == 1 else "answer", "aagandi" if t == 1 else say(f"b{t}", 45), t, sources=[] if t == 1 else [t * 3 - 1])]
    out += [line("final_question", "Nithya", "question", "x", en="If you were alive today, what would you do in this Indian situation: traffic?", te=say("fq", 12), te_script=say("fq", 12)),
            line("final_answer", "Guest", "answer", say("fa", 60)), line("closing", "Guest", "statement", say("end", 8))]
    hook = lambda t: {"te": t, "te_script": t, "en": t, "why": "strong"}
    return {"title": "T", "hooks": [hook(best), hook(say("a2", 5)), hook(say("a3", 5))], "best_hook": 0, "lines": out, "post": {"title": "t", "summary": "s", "hashtags": ["a", "b", "c"]},
            "changed": [], "careful": "", "neutral": True, "neutral_why": ""}


LOOK = {"face": {"age": "45", "notes": "n", "references": [{"what": "portrait", "link": "https://commons.wikimedia.org/x", "licence": "Public domain", "free": True}] * 2},
        "outfit": {"guest": "uniform", "why": "worn", "nithya": "saree"},
        "voice": {"recording": {"found": True, "title": "r", "link": "https://archive.org/r", "licence": "", "free": True, "clear": True},
                  "designed": {"age": "45", "region": "Bengal", "way_of_speaking": "firm", "description": "deep"}, "why": "w"}, "careful": ""}


class Desk:
    def __init__(self, studio, monkeypatch):
        self.studio, self.db, self.answers, self.prompts = studio, studio.db, {}, []
        monkeypatch.setattr(claude, "run", self.run)
        self.r = studio.runner()

    def run(self, prompt, *, schema=None, **k):
        self.prompts.append(prompt)
        normal = {id(rules.GUESTS): {"guests": five()}, id(rules.FACTS): {"facts": facts(), "careful": ""}, id(rules.SCRIPT): episode(), id(rules.CHECKED): episode(), id(rules.LOOK): LOOK,
                  id(rules.RECHECKED): {"lines": [], "new_facts": []}}[id(schema)]
        d = self.answers.get(id(schema))
        d = d.pop(0) if isinstance(d, list) and d else d or normal
        return claude.Reply(ok=True, data=json.loads(json.dumps(d)))

    def jobs(self):
        for _ in range(5):
            for j in self.db.all("SELECT id FROM encounter_jobs WHERE status='queued'"):
                enc.run_job(self.db, j["id"])

    def id(self, name):
        return self.db.one("SELECT id FROM encounter_guests WHERE name=?", name)["id"]

    def film(self, name):
        return self.db.one("SELECT f.* FROM films f JOIN encounter_guests g ON g.film_id=f.id WHERE g.name=?", name)

    def begin(self, name):
        enc.prepare(self.db, WEEK, now=at(0))
        self.jobs()
        enc.pick(self.db, WEEK, self.id(name), now=at(0, 20))
        self.studio.drain(self.r)
        return self.film(name)["id"]

    def script_yes(self, name):
        i = self.begin(name)
        self.studio.yes(i, "script")
        self.studio.drain(self.r)
        return i

    def ask(self, name="Living One", sender="office@guest.org", **more):
        g = self.id(name)
        permit.save(self.db, g, {"email": "office@guest.org", "valid_until": "none",
                                 "agreed": {"face": True, "voice": True, "script": True, "rereleases": False, "platforms": ["youtube"], **more}})
        permit.asked(self.db, g)
        return g, permit.upload(self.db, g, "reply.eml", mail(sender))

    def yes(self, **k):
        g, e = self.ask(**k)
        permit.approve(self.db, g, {"evidence_id": e, "clear_yes": True})
        return g

    def look_yes(self, now=None):
        enc.clock(self.db, now or at(1, 22))
        self.jobs()
        enc.decide_look(self.db, WEEK, {"look_id": self.db.one("SELECT MAX(id) i FROM encounter_looks")["i"], "decision": "approve"})


def mail(sender, text="Yes, I agree"):
    return f"From: Office <{sender}>\r\nTo: luxe@example.com\r\nDate: Mon, 28 Dec 2026 10:00:00 +0530\r\nSubject: Re: permission\r\n\r\n{text}\r\n".encode()


@pytest.fixture
def desk(studio, monkeypatch):
    """core.py belongs to somebody else. Until the change asked for in the report is there, approving a script is not held back by the guest's permission."""
    real = getattr(core, "blocked_by", None)
    if real:
        monkeypatch.setattr(core, "blocked_by", lambda db, f, what: "" if what == "script" and f.get("format") == "podcasts" else real(db, f, what))
    return Desk(studio, monkeypatch)


# -- choosing ---------------------------------------------------------------------------------------------------
def test_monday_brings_five_people_with_five_sourced_topics_and_he_picks_one(desk):
    enc.clock(desk.db, at(0))
    desk.jobs()
    w = enc.week(desk.db, WEEK, at(0))
    assert len(w["guests"]) == 5 and all(len(g["topics"]) == 5 and g["topics"][0]["sources"] for g in w["guests"]) and "Pick one" in w["needs"]["what"]
    enc.pick(desk.db, WEEK, desk.id("Old Two"), at(0, 20))
    f = desk.film("Old Two")
    assert (f["status"], f["due"]) == ("writing", SUN)
    enc.clock(desk.db, at(0, 21))
    assert len(desk.db.all("SELECT * FROM encounter_weeks")) == 1


def test_a_week_is_not_started_when_no_time_is_left(desk):
    with pytest.raises(core.Refused, match="too late to start"):
        enc.prepare(desk.db, WEEK, now=at(3))
    enc.clock(desk.db, at(3))
    assert not desk.db.all("SELECT * FROM encounter_weeks") and enc.weeks(desk.db, at(4))["can_prepare"] == [(MON + timedelta(days=7)).isoformat()]


@pytest.mark.parametrize("spoil,said", [
    (lambda g: g[0]["topics"].pop(), "five different topics"), (lambda g: g[0]["topics"][0]["sources"][0].update(link="archive"), "full link"),
    (lambda g: g[0]["topics"][0]["sources"][0].update(kind="other"), "no speech, letter, book or interview"),
    (lambda g: g[1].update(name="Living One"), "five different people"), (lambda g: [x.update(field="sport") for x in g], "four different fields"),
    (lambda g: [x.update(died="") for x in g], "At least two people must be historical"), (lambda g: g[1].update(name="Mahatma Gandhi"), "on hold"),
    (lambda g: g[1].update(sacred=True), "never pictured")])
def test_a_bad_list_of_guests_is_refused(spoil, said):
    g = five()
    spoil(g)
    assert said in " ".join(rules.guest_problems(g, set(), date.today()))


def test_a_refused_list_is_searched_again_with_the_reason(desk):
    bad = five()
    bad[0]["topics"].pop()
    desk.answers[id(rules.GUESTS)] = [{"guests": bad}, {"guests": five()}]
    enc.prepare(desk.db, WEEK, now=at(0))
    desk.jobs()
    assert len(enc.week(desk.db, WEEK, at(0))["guests"]) == 5 and "Living One needs five different topics" in desk.prompts[1]


def test_after_three_failures_he_can_try_again(desk):
    bad = five()
    bad[0]["topics"].pop()
    desk.answers[id(rules.GUESTS)] = {"guests": bad}
    enc.prepare(desk.db, WEEK, now=at(0))
    desk.jobs()
    w = enc.week(desk.db, WEEK, at(0))
    assert w["can_retry"] and "failed three times" in w["now"]
    del desk.answers[id(rules.GUESTS)]
    enc.retry(desk.db, WEEK)
    desk.jobs()
    assert len(enc.week(desk.db, WEEK, at(0))["guests"]) == 5


def test_nobody_comes_twice(desk):
    desk.begin("Old Two")
    assert "Old Two was already a guest." in rules.guest_problems(five(), {rules.key("Dr. Old  Two")}, date.today())
    with desk.db.tx() as c:
        c.execute("INSERT INTO encounter_weeks(id,sunday,at) VALUES('2030-01-07','2030-01-13',0)")
        assert "oldtwo" in enc._used(c)
    with pytest.raises(core.Refused, match="Nobody comes twice"):
        enc.pick(desk.db, "2030-01-07", desk.id("Old Two"), at(0))
    with pytest.raises(sqlite3.IntegrityError), desk.db.tx() as c:
        c.execute("UPDATE encounter_weeks SET guest_id=? WHERE id='2030-01-07'", (desk.id("Old Two"),))


@pytest.mark.parametrize("change", [{"state": "unknown"}, {"died": ""}, {"died": "long ago"}, {"died": "2999-01-01"}, {"died_source": "a book"}])
def test_not_proven_dead_means_living(change):
    assert not rules.is_living(person(1, "A"), date.today()) and rules.is_living({**person(1, "A"), **change}, date.today())


def test_living_can_never_become_historical(desk):
    desk.begin("Living One")
    with pytest.raises(sqlite3.IntegrityError, match="stays living"), desk.db.tx() as c:
        c.execute("UPDATE encounter_guests SET living=0, died='1945', died_source='https://a.b/c' WHERE name='Living One'")


# -- the script ----------------------------------------------------------------------------------------------------
def good():
    s = {**episode(), "sources": enc._sources(facts())}
    s["lines"] = [{"id": i, **x} for i, x in enumerate(s["lines"], 1)]
    return rules.mark(s)


def test_a_good_script_passes_and_the_last_answer_is_marked():
    s = good()
    assert rules.script_problems(s) == [] and 300 <= s["length_seconds"] <= 600
    assert [x["on_screen"] for x in s["lines"] if x["part"] == "final_answer"] == ["Imagined answer. AI recreation"] and all("AI recreation" in x["on_screen"] for x in s["lines"])
    assert s["lines"][0]["sources"] == [3]                         # the hook carries the source of the line it comes from


def nth(s, part, kind):
    return next(x for x in s["lines"] if (x["part"], x["kind"]) == (part, kind))


@pytest.mark.parametrize("spoil,said", [
    (lambda s: nth(s, "topic", "answer").update(sources=[]), "without a real speech"),
    (lambda s: nth(s, "topic", "answer").update(sources=[], kind="reaction"), "without a real speech"),
    (lambda s: [x.update(kind="other") for x in s["sources"]], "without a real speech"),
    (lambda s: nth(s, "topic", "answer").update(sources=[99]), "does not exist"),
    (lambda s: s["lines"].reverse(), "The order must be"),
    (lambda s: s.update(lines=[x for x in s["lines"] if x["topic"] != 3]), "five topics must come"),
    (lambda s: s.update(lines=[x for x in s["lines"] if x["kind"] != "follow_up"]), "a follow-up by Nithya"),
    (lambda s: s.update(lines=[x for x in s["lines"] if x["kind"] != "pause"]), "three pauses"),
    (lambda s: nth(s, "final_question", "question").update(en="What is your view?"), "final question must be"),
    (lambda s: nth(s, "final_answer", "answer").update(en="I would win the election"), "stay away from politics"),
    (lambda s: nth(s, "final_answer", "answer").update(te_script="మోదీ garu"), "stay away from politics"),
    (lambda s: s.update(lines=[x for x in s["lines"] if x["part"] != "topic" or x["kind"] != "answer"]), "5 to 10"),
    (lambda s: s["hooks"][1].update(te_script="never said in the film"), "really spoken later"),
    (lambda s: s.update(best_hook=1), "open with the best hook"),
    (lambda s: s["lines"][3].update(action=" "), "needs an action")])
def test_a_script_that_breaks_a_rule_is_refused(spoil, said):
    s = good()
    spoil(s)
    assert said in " ".join(rules.script_problems(s))


def test_the_checked_script_must_pass_or_is_written_again_with_the_reason(desk):
    bad = episode()
    nth(bad, "topic", "answer")["sources"] = []
    desk.answers[id(rules.CHECKED)] = [bad, episode()]
    i = desk.begin("Old Two")
    assert desk.studio.status(i) == "script_wait" and "without a real speech" in desk.prompts[-1]
    assert "less than 100 years" in desk.studio.film(i)["careful"]


def edit(desk, i, part, kind, text, answer):
    v = desk.studio.ver(i, "script")
    s = json.loads((core.DATA / v["path"]).read_text())
    x = next(x for x in s["lines"] if (x["part"], x["kind"]) == (part, kind))
    desk.answers[id(rules.RECHECKED)] = {"lines": [{"id": x["id"], "note": "Nothing says this.", **answer}], "new_facts": []}
    core.edit_lines(desk.db, i, v["id"], [{"id": x["id"], "te": text, "te_script": text}])
    desk.studio.drain(desk.r)
    v = desk.studio.ver(i, "script")
    return next(y for y in json.loads((core.DATA / v["path"]).read_text())["lines"] if y["id"] == x["id"])["te"], v["change_plan"]


def test_his_own_words_stay_but_not_a_fact_without_a_source_or_politics(desk):
    i = desk.begin("Old Two")
    assert edit(desk, i, "closing", "statement", "gurtu pettukondi", {"supported": True, "factual": False, "sources": []})[0] == "gurtu pettukondi"
    te, plan = edit(desk, i, "topic", "answer", "kotta maata", {"supported": False, "factual": True, "sources": []})
    assert te != "kotta maata" and "put back" in plan
    te, plan = edit(desk, i, "closing", "statement", "election lo gelavandi", {"supported": True, "factual": False, "sources": []})
    assert te == "gurtu pettukondi" and "politics" in plan


def test_he_can_approve_the_script_before_the_guest_is_asked(studio, monkeypatch):
    """The script he approved goes to the guest with the request. Without any help from a test: this needs the change in core.blocked_by."""
    desk = Desk(studio, monkeypatch)
    assert desk.script_yes("Living One") and enc.permission_page(studio.db, desk.id("Living One"))["email_ready"]


# -- production stops honestly ------------------------------------------------------------------------------------------
def test_after_the_script_a_historical_film_stops_and_makes_nothing(desk):
    i = desk.script_yes("Old Two")
    assert desk.studio.status(i) == "blocked" and "not approved yet" in desk.studio.film(i)["blocked_why"]
    desk.look_yes()
    desk.studio.drain(desk.r)
    f = desk.studio.film(i)
    assert f["status"] == "blocked" and "not built yet" in f["blocked_why"] and enc.allowed(desk.db, i) == ""
    assert {s["name"] for s in desk.db.all("SELECT name FROM steps WHERE film_id=?", i)} == {"research", "script", "check", "gate"} and not desk.studio.ver(i, "final")
    assert "not built yet" in enc.week(desk.db, WEEK, at(3))["now"]


def test_without_a_licence_the_voice_is_designed_and_a_rework_plans_again(desk):
    desk.script_yes("Old Two")
    enc.clock(desk.db, at(1, 22))
    desk.jobs()
    look = enc.week(desk.db, WEEK, at(2))["look"]
    assert look["voice"]["use"] == "designed" and look["status"] == "waiting" and "less than 100 years" in look["careful"]
    enc.decide_look(desk.db, WEEK, {"look_id": look["id"], "decision": "rework", "comment": "older face"})
    desk.jobs()
    assert "older face" in desk.prompts[-1] and enc.week(desk.db, WEEK, at(2))["look"]["id"] > look["id"]
    with pytest.raises(sqlite3.IntegrityError), desk.db.tx() as c:
        c.execute("INSERT INTO encounter_looks(guest_id,plan,at,status) VALUES(?,'{}',0,'approved')", (desk.id("Old Two"),))


def make(desk, i, name="voice"):
    with desk.db.tx() as c:
        c.execute("INSERT INTO steps(film_id,round,name,kind) VALUES(?,99,?,'work')", (i, name))
        c.execute("UPDATE steps SET status='running' WHERE film_id=? AND name=?", (i, name))


@pytest.mark.parametrize("step", ["voice", "looks", "pictures", "motion", "some new step"])
def test_the_database_refuses_every_making_step_without_a_yes(desk, step):
    i = desk.script_yes("Living One")
    with pytest.raises(sqlite3.IntegrityError, match="has not given a valid yes"):
        make(desk, i, step)
    with pytest.raises(sqlite3.IntegrityError, match="has not given a valid yes"), desk.db.tx() as c:
        c.execute("INSERT INTO steps(film_id,round,name,kind,status) VALUES(?,9,?,'work','done')", (i, step))


def test_a_making_step_also_needs_the_approved_look(desk):
    i = desk.script_yes("Old Two")
    with pytest.raises(sqlite3.IntegrityError, match="face, outfit and voice"):
        make(desk, i)
    desk.look_yes()
    make(desk, i)


def test_a_podcast_without_a_guest_on_record_is_blocked(desk):
    with desk.db.tx() as c:
        c.execute("INSERT INTO shows(id,name,format) VALUES('talk','Talk','podcasts')")
        i = core.new_film(c, kind="film", show="talk", title="x")
        g = core.new_film(c, kind="film", show="grey", title="x")
    assert "No guest is on record" in enc.allowed(desk.db, i) and enc.allowed(desk.db, g) == ""
    with pytest.raises(sqlite3.IntegrityError, match="valid yes"):
        make(desk, i)


# -- the permission -----------------------------------------------------------------------------------------------------------
def test_a_yes_opens_the_way_and_the_history_keeps_every_change(desk):
    i = desk.script_yes("Living One")
    assert "has not been asked" in enc.allowed(desk.db, i)
    g = desk.yes()
    assert enc.allowed(desk.db, i) == "" and enc.platforms(desk.db, i) == ["youtube"]
    assert "re-releases" in enc.allowed(desk.db, i, "rerelease")
    h = desk.db.all("SELECT * FROM encounter_permission_history WHERE guest_id=? ORDER BY id", g)
    assert [json.loads(x["after"] or "{}").get("status") for x in h] == ["not_asked", "not_asked", "waiting", None, "approved"] and h[-1]["by"] == "owner"
    with pytest.raises(sqlite3.IntegrityError), desk.db.tx() as c:
        c.execute("DELETE FROM encounter_permission_history")


def test_the_email_must_come_from_the_official_address(desk):
    desk.script_yes("Living One")
    g, e = desk.ask(sender="fan@gmail.com")
    with pytest.raises(core.Refused, match="fan@gmail.com"):
        permit.approve(desk.db, g, {"evidence_id": e, "clear_yes": True})
    with pytest.raises(sqlite3.IntegrityError, match="only the owner"), desk.db.tx() as c:
        c.execute("UPDATE encounter_permissions SET status='approved', changed_by='owner', evidence_id=? WHERE guest_id=?", (e, g))


def test_no_approval_without_upload_or_a_clear_yes_or_by_the_program(desk):
    desk.script_yes("Living One")
    g, e = desk.ask()
    with pytest.raises(core.Refused, match="Sounds interesting"):
        permit.approve(desk.db, g, {"evidence_id": e})
    with pytest.raises(core.Refused, match="Upload"):
        permit.approve(desk.db, g, {"clear_yes": True})
    for new in ("status='approved', changed_by='owner'", f"status='approved', changed_by='system', evidence_id={e}"):
        with pytest.raises(sqlite3.IntegrityError, match="only the owner"), desk.db.tx() as c:
            c.execute(f"UPDATE encounter_permissions SET {new} WHERE guest_id=?", (g,))


@pytest.mark.parametrize("lacks,said", [({"voice": False}, "voice"), ({"face": False}, "face"), ({"script": False}, "script"), ({"platforms": []}, "platforms")])
def test_every_use_must_be_agreed(desk, lacks, said):
    i = desk.script_yes("Living One")
    desk.yes(**lacks)
    assert f"has not agreed to: {said}" in enc.allowed(desk.db, i)
    with pytest.raises(sqlite3.IntegrityError, match="valid yes"):
        make(desk, i)


def test_an_approved_permission_cannot_be_widened_and_an_edit_takes_it_back(desk):
    i = desk.script_yes("Living One")
    g = desk.yes()
    with pytest.raises(sqlite3.IntegrityError, match="new approval"), desk.db.tx() as c:
        c.execute("UPDATE encounter_permissions SET rereleases=1 WHERE guest_id=?", (g,))
    permit.save(desk.db, g, {"agreed": {"rereleases": True}})
    assert "has not said yes yet" in enc.allowed(desk.db, i)


def test_a_date_that_has_passed_blocks(desk):
    i = desk.script_yes("Living One")
    g, e = desk.ask()
    soon = date.today().isoformat()
    permit.save(desk.db, g, {"valid_until": soon})
    permit.approve(desk.db, g, {"evidence_id": e, "clear_yes": True})
    assert "before this episode goes out" in enc.allowed(desk.db, i)
    with desk.db.tx() as c:                                         # as if days had gone by: the rule in the database looks at today's date
        c.execute("DROP TRIGGER encounter_yes_fixed")
        c.execute("UPDATE encounter_permissions SET valid_until='2020-01-01'")
    assert "ended on 2020-01-01" in enc.allowed(desk.db, i)
    with pytest.raises(sqlite3.IntegrityError, match="valid yes"):
        make(desk, i)


def test_a_changed_or_missing_file_blocks(desk):
    i = desk.script_yes("Living One")
    desk.yes()
    p = core.DATA / desk.db.one("SELECT path FROM encounter_evidence")["path"]
    p.write_bytes(b"something else")
    assert "missing or was changed" in enc.allowed(desk.db, i)


def test_withdrawing_stops_everything_and_the_old_mail_does_not_count_again(desk):
    i = desk.script_yes("Living One")
    g = desk.yes()
    desk.look_yes()
    with desk.db.tx() as c:                                         # a step is running in this moment
        c.execute("UPDATE films SET status='producing' WHERE id=?", (i,))
        c.execute("UPDATE encounter_guests SET paused_from='' WHERE id=?", (g,))
    make(desk, i)
    permit.stop(desk.db, g, "changed my mind", took_back=True)
    assert desk.studio.status(i) == "blocked" and "stopped" in desk.studio.film(i)["blocked_why"]
    assert not desk.db.one("SELECT 1 x FROM steps WHERE status='running'") and not desk.r.tick("work")
    with pytest.raises(sqlite3.IntegrityError, match="valid yes"):
        make(desk, i, "motion")
    permit.asked(desk.db, g)
    with pytest.raises(core.Refused, match="old reply"):
        permit.upload(desk.db, g, "reply.eml", mail("office@guest.org"))
    old = desk.db.one("SELECT id FROM encounter_evidence")["id"]
    with pytest.raises(core.Refused, match="Only the owner can mark"):
        permit.approve(desk.db, g, {"evidence_id": old, "clear_yes": True})
    e = permit.upload(desk.db, g, "reply.eml", mail("office@guest.org", "Yes again"))
    permit.approve(desk.db, g, {"evidence_id": e, "clear_yes": True})
    assert enc.allowed(desk.db, i) == ""


def rewrite(desk, i, spoil):
    s = json.loads((core.DATA / desk.studio.ver(i, "script")["path"]).read_text())
    spoil(s)
    with desk.db.tx() as c:
        core.script_ready(c, i, s)


def test_a_small_change_keeps_the_yes_and_a_large_one_needs_a_new_one(desk):
    i = desk.script_yes("Living One")
    g = desk.yes()
    rewrite(desk, i, lambda s: s["lines"][1].update(te_script="namaste andi baagunnaara"))
    assert "changed a lot" in enc.allowed(desk.db, i)              # not compared yet: closed until it is
    enc.clock(desk.db, at(1))
    assert enc.allowed(desk.db, i) == ""
    rewrite(desk, i, lambda s: [x.update(te_script=say(f"new{x['id']}", 45)) for x in s["lines"] if x["speaker"] == "Guest" and x["kind"] == "answer"])
    enc.clock(desk.db, at(1))
    assert "asked for permission for the present script" in enc.allowed(desk.db, i)
    p = desk.db.one("SELECT * FROM encounter_permissions WHERE guest_id=?", g)
    assert p["status"] == "not_asked" and "new yes is needed" in p["what"]
    with pytest.raises(core.Refused, match="Approve the script first"):
        permit.asked(desk.db, g)


def test_small_steps_add_up(desk):
    a = good()
    b = json.loads(json.dumps(a))
    answers = [x for x in b["lines"] if x["speaker"] == "Guest" and x["kind"] == "answer"]
    answers[0]["te_script"] = say("zz", 20) + " " + " ".join(rules.words(answers[0]["te_script"])[20:])
    once = rules.change(a, b)
    answers[1]["te_script"] = say("yy", 45)
    twice = rules.change(a, b)
    assert once[1] < permit.MAY_CHANGE_GUEST < twice[1] and rules.change(a, a) == (0, 0)


def test_the_database_blocks_a_new_script_nobody_compared(desk):
    i = desk.script_yes("Living One")
    desk.yes()
    desk.look_yes()
    rewrite(desk, i, lambda s: [x.update(te_script=say("n", 45)) for x in s["lines"]])
    with pytest.raises(sqlite3.IntegrityError, match="valid yes"):
        make(desk, i)


# -- Wednesday ------------------------------------------------------------------------------------------------------------------
def test_no_yes_by_wednesday_uses_a_person_of_history_and_tells_him(desk):
    i = desk.script_yes("Living One")
    enc.clock(desk.db, at(2, 8))
    assert enc.week(desk.db, WEEK, at(2, 8))["guest"]["name"] == "Living One"
    enc.clock(desk.db, at(2, 9))
    w = enc.week(desk.db, WEEK, at(2, 9))
    assert w["guest"]["name"] == "Old Two" and "this week uses Old Two" in w["note"] and desk.film("Old Two")["status"] == "writing"
    assert "Put aside" in desk.studio.film(i)["blocked_why"] and any("Old Two" in x["what"] for x in enc.waiting(desk.db))
    with pytest.raises(core.Refused, match="too late in the week"):
        enc.pick(desk.db, WEEK, desk.id("Living One"), at(2, 10))
    desk.yes()                                                      # the yes comes late: he may still choose the living guest again
    enc.pick(desk.db, WEEK, desk.id("Living One"), at(2, 21))
    assert "face, outfit and voice" in desk.studio.film(i)["blocked_why"].lower() and "Put aside" in desk.film("Old Two")["blocked_why"]


def test_a_yes_in_time_keeps_the_living_guest(desk):
    desk.script_yes("Living One")
    desk.yes()
    enc.clock(desk.db, at(2, 12))
    assert enc.week(desk.db, WEEK, at(2, 12))["guest"]["name"] == "Living One"


# -- the finished film ------------------------------------------------------------------------------------------------------------
@pytest.fixture
def final(desk, monkeypatch):
    """As if the engine existed: a finished file waits for the owner. core.release holds a film back as asked for in the report."""
    monkeypatch.setattr(permit, "ENGINE_READY", True)
    real = core.release
    monkeypatch.setattr(core, "release", lambda c, i: None if enc.hold(c, i) else real(c, i))
    i = desk.script_yes("Living One")
    g = desk.yes()
    desk.look_yes()
    p = core.folder(i) / "film.mp4"
    p.write_bytes(b"film")
    with desk.db.tx() as c:
        core.final_ready(c, i, p, [{"check": x, "ok": True} for x in ("outro", "studio mark")], {})
    return desk, i, g


def test_the_guest_has_a_last_look_before_release(final):
    desk, i, g = final
    with pytest.raises(core.Refused, match="First you approve"):
        permit.last_look(desk.db, g, {"answer": "yes", "words": "fine", "version_id": 1})
    desk.studio.yes(i, "final")
    assert desk.studio.status(i) == "approved"
    with pytest.raises(sqlite3.IntegrityError, match="last look"), desk.db.tx() as c:
        c.execute("UPDATE films SET status='in_reserve' WHERE id=?", (i,))
    v = desk.studio.ver(i, "final")["id"]
    permit.last_look(desk.db, g, {"answer": "changes", "words": "please cut one line", "version_id": v})
    assert desk.studio.status(i) == "final_wait"
    desk.studio.yes(i, "final")
    permit.last_look(desk.db, g, {"answer": "yes", "words": "good", "version_id": v})
    assert desk.studio.status(i) == "in_reserve" and len(list((core.DATA / "release").iterdir())) == 1
    permit.stop(desk.db, g, took_back=True)
    assert desk.studio.status(i) == "blocked" and not list((core.DATA / "release").iterdir()) and list((core.DATA / "withdrawn").iterdir())
    with pytest.raises(core.Refused):
        core.mark_released(desk.db, i)


def test_an_expired_permission_stops_a_film_that_waits(final):
    desk, i, g = final
    with desk.db.tx() as c:
        c.execute("DROP TRIGGER encounter_yes_fixed")
        c.execute("UPDATE encounter_permissions SET valid_until='2020-01-01'")
    enc.clock(desk.db, at(1, 23))
    assert desk.studio.status(i) == "blocked"
    with pytest.raises(core.Refused, match="ended on"):
        desk.studio.yes(i, "final")
    with pytest.raises(sqlite3.IntegrityError, match="valid yes"), desk.db.tx() as c:
        c.execute("UPDATE films SET status='approved' WHERE id=?", (i,))


# -- files and addresses ------------------------------------------------------------------------------------------------------------
def test_only_real_small_mail_pdf_and_pictures_are_taken(desk):
    desk.script_yes("Living One")
    g = desk.id("Living One")
    for name, data, said in (("a.exe", b"x", "eml"), ("a.pdf", b"<script>", "not a real pdf"), ("a.png", b"%PDF-", "not a real png"), ("a.eml", b"hello", "not a real eml"),
                             ("a.pdf", b"%PDF-" + b"x" * permit.MAX_FILE, "15 MB")):
        with pytest.raises(core.Refused, match=said):
            permit.upload(desk.db, g, name, data, "office@guest.org")
    with pytest.raises(core.Refused, match="address the reply came from"):
        permit.upload(desk.db, g, "a.pdf", b"%PDF-1", "")
    e = permit.upload(desk.db, g, "../../../a b.pdf", b"%PDF-1", "Office@Guest.org")
    r = desk.db.one("SELECT * FROM encounter_evidence WHERE id=?", e)
    assert r["path"] == f"permissions/{g}/{r['sha256']}.pdf" and r["name"] == "a b.pdf" and r["sender"] == "office@guest.org"
    e = permit.upload(desk.db, g, "a.eml", mail("fan@gmail.com"), "office@guest.org")
    assert desk.db.one("SELECT sender FROM encounter_evidence WHERE id=?", e)["sender"] == "fan@gmail.com"      # read from the mail, not typed


def test_the_addresses(desk):
    desk.script_yes("Living One")
    web, g = TestClient(server.create(desk.db, background=False)), desk.id("Living One")
    a = web.get("/api/encounter").json()
    assert a["weeks"][0]["id"] == WEEK
    w = web.get(f"/api/encounter/{WEEK}").json()
    assert [s["state"] for s in w["steps"][:5]] == ["done"] * 4 + ["now"] and w["permission"]["status_text"] == "Not asked" and w["next"]
    p = web.post(f"/api/permission/{g}", json={"email": "office@guest.org", "valid_until": "none", "agreed": {"face": True, "voice": True, "script": True, "platforms": ["youtube"]}}).json()
    assert p["needs"].startswith("Read the email") and p["email_ready"]
    d = web.get(f"/api/permission/{g}/email").json()
    assert d["to"] == "office@guest.org" and "Nithya:" in d["body"] and "does not send" in d["note"]
    assert web.post(f"/api/permission/{g}/asked").json()["status"] == "waiting"
    p = web.post(f"/api/permission/{g}/upload", files={"file": ("r.eml", mail("office@guest.org", "<script>bad()</script>Yes"))}).json()
    e = p["evidence"][0]
    got = web.get(e["url"])
    assert e["matches"] and got.headers["content-disposition"].startswith("attachment") and "sandbox" in got.headers["content-security-policy"]
    assert web.get(e["url"] + "/text").json()["from"].endswith("<office@guest.org>")
    p = web.post(f"/api/permission/{g}/approve", json={"evidence_id": e["id"], "clear_yes": True}).json()
    assert p["status_text"] == "Approved" and p["blocked"] == "" and web.get("/api/permission").json()["guests"][0]["status"] == "approved"
    assert web.post(f"/api/permission/{g}/withdraw", json={"words": "no"}).json()["status"] == "rejected"
    assert web.get("/api/encounter/1999-01-04").json()["detail"] == "There is no such week."
    assert web.post(f"/api/encounter/{WEEK}/prepare", json={}).status_code == 400
    assert web.get("/api/permission/9999").status_code == 400


def test_he_can_say_that_a_person_is_alive(desk):
    i = desk.script_yes("Old Two")
    web = TestClient(server.create(desk.db, background=False))
    web.post(f"/api/encounter/{WEEK}/living", json={"guest_id": desk.id("Old Two")})
    assert "has not been asked" in enc.allowed(desk.db, i) and "has not been asked" in desk.studio.film(i)["blocked_why"]


def test_a_stop_of_the_program_loses_no_job(desk):
    enc.prepare(desk.db, WEEK, now=at(0))
    with desk.db.tx() as c:
        c.execute("UPDATE encounter_jobs SET status='running', tries=1")
    enc._work_on(desk.db)
    for _ in range(100):
        if desk.db.one("SELECT status FROM encounter_jobs")["status"] == "done":
            break
        time.sleep(.05)
    assert desk.db.one("SELECT status FROM encounter_jobs")["status"] == "done"
