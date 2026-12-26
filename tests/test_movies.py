"""Movie reviews: the week, the public talk, the owner's own review, the four levels, and what must never be said."""
import io
import json
import sqlite3
import subprocess
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from luxe import claude, core, server, story
from luxe.wings import movies
from luxe.wings import movies_rules as rules
from luxe.wings import movies_talk as talk
from luxe.wings import movies_voice as voice

at = lambda s: datetime.fromisoformat(s).timestamp()
MON, FRI, SUN = "2027-01-04 09:00", "2027-01-08 08:31", "2027-01-10"
FACT = {"claim": "x", "title": "Page", "link": "https://example.org/a", "confidence": "certain"}
REVIEW = "The first half is a superb laugh riot. The second half drags a little.\nThaman's music lifts the climax."


def line(en, te="ఈ మాట చెప్పడానికి నేను ఇవాళ మీ ముందుకు వచ్చాను రా బాబు", **k):
    return {"speaker": "Reviewer", "te": "ee maata cheppadaniki nenu ivala mee mundhuku vachanu ra babu", "te_script": te, "en": en, "factual": False, "sources": [], "picture": "desk", "feeling": "happy", **k}


def script(mode="public", level="good"):
    lv = rules.LEVELS[level]
    first = line("The talk is that families are laughing.", "టాక్ ఏంటంటే ఫ్యామిలీస్ నవ్వుతున్నారు", factual=True, sources=[5]) if mode == "public" else line("I watched it, and here’s what I felt.", "నేను చూశాను, నాకేమనిపించిందంటే")
    return {"title": "Bujji", "lines": [first, line("The first half is a laugh riot."), line("Hello, friends."), line("The second half drags."), line("The music lifts the climax."), line("Pass the popcorn."),
                                        line(f"On the Eela Meter: {lv[0]}!", f"ఈల మీటర్ మీద {lv[1]}!")]}


def source(n, verdict="good", **k):
    return {"name": f"Paper {n}", "kind": "site", "link": f"https://site{n}.example/review", "verdict": verdict, "words": f"alpha{n} beta{n} gamma{n} delta{n} epsilon{n} zeta{n} eta{n}", **k}


def heard(n=5, points=None, verdict="good"):
    return {"sources": [source(i, verdict) for i in range(1, n + 1)], "failed": ["x.com needs a login"], "removed": ["fan wars"],
            "points": points or [{"group": "story", "point": "The jokes land", "tone": "good", "sources": [1, 2, 3]}, {"group": "music", "point": "The songs are loud", "tone": "bad", "sources": [1, 2]}]}


def found(*titles, date="2027-01-08"):
    return {"movies": [{"title": t, "title_te": "బుజ్జి", "language": "te", "release_date": date, "director": "A Director", "actors": "One Actor", "runtime": "", "about": "A man and his car.",
                        "links": [{"title": "Page", "link": "https://example.org/m"}]} for t in titles]}


@pytest.fixture
def desk(studio, monkeypatch):
    s = studio
    s.calls, s.replies = [], {}
    s.data = {"talk": heard(), "week": found("Bujji", "Kranti"), "script": script(), "trace": None}

    def trace(prompt):
        his = json.loads(prompt.split("His sentences:\n")[1].split("\n\nThe script:")[0])
        say = {"The first half is a laugh riot.": (1, "laugh riot"), "The second half drags.": (2, "second half drags"), "The music lifts the climax.": (3, "lifts the climax")}
        out = []
        for x in json.loads(prompt.split("The script:\n")[1].split("\n\nReturn every id")[0]):
            n, w = say.get(x["en"], (0, ""))
            out.append({"id": x["id"], "kind": "opinion" if n else "plain", "sentence": n, "words": w})
        assert his[0]["sentence"] == 1
        return {"lines": out}

    def run(prompt, *, schema=None, tools="", **k):
        name = {id(talk.TALK): "talk", id(movies.WEEK): "week", id(movies.TRACE): "trace", id(story.FACTS): "facts", id(story.IDEAS): "ideas", id(story.SCRIPT): "script", id(story.CHECKED): "check"}[id(schema)]
        s.calls.append((name, prompt))
        if q := s.replies.get(name):
            return q.pop(0)
        d = {"facts": {"facts": [FACT] * 4, "careful": ""}, "ideas": {"options": [{}] * 3, "pick": 1, "why": "w"}, "check": {**s.data["script"], "changed": [], "careful": ""},
             "trace": s.data["trace"] or (name == "trace" and trace(prompt))}.get(name) or s.data[name]
        return claude.Reply(ok=True, data=json.loads(json.dumps(d)))
    monkeypatch.setattr(claude, "run", run)
    monkeypatch.setattr(movies, "_listen", lambda db, wait=False: None)
    s.r = s.runner()
    s.web = TestClient(server.create(s.db, background=False))

    def go():
        while s.r.tick("agent"):
            pass
    s.go = go
    s.find = lambda now=MON: movies._work(s.db, at(now), wait=True)
    s.movie = lambda t="Bujji": s.db.one("SELECT * FROM movies WHERE title=?", t)
    s.films = lambda: s.db.all("SELECT l.*, f.status, f.careful, f.due, f.title FROM movies_films l JOIN films f ON f.id=l.film_id ORDER BY film_id")
    s.text = lambda i: json.loads((core.DATA / s.ver(i, "script")["path"]).read_text())
    s.submit = lambda i, level="good", text=REVIEW, **k: s.web.post(f"/api/reviews/{i}/submit", json={"text": text, "level": level, **k})
    return s


# -- the week ----------------------------------------------------------------------------------------------------
def test_the_week_is_searched_from_monday_and_the_script_is_written_on_friday(desk):
    desk.data["script"] = script(level="full")
    movies._start_due(desk.db, at(MON))
    assert desk.find() and not desk.find() and [c[0] for c in desk.calls] == ["week"]
    movies._start_due(desk.db, at("2027-01-08 08:00"))
    assert not [x for x in desk.films() if x["mode"] == "public"]
    movies._start_due(desk.db, at(FRI))
    movies._start_due(desk.db, at(FRI))
    f = [x for x in desk.films() if x["mode"] == "public"]
    assert len(f) == 1 and f[0]["movie_id"] == desk.movie()["id"] and f[0]["due"] == "2027-01-08" and f[0]["release_at"] == at("2027-01-08 14:00")
    desk.go()
    assert desk.status(f[0]["film_id"]) == "script_wait"


def test_nothing_starts_alone_before_the_launch(desk):
    assert not movies._jobs(desk.db, at("2026-12-21 10:00"))
    movies._start_due(desk.db, at("2026-12-25 12:00"))
    assert not desk.films() and desk.movie("Baahubali")["day"] == "2027-01-03"


def test_a_release_without_a_page_or_outside_the_week_is_left_out(desk):
    desk.data["week"] = found("Late", date="2027-02-01")
    desk.data["week"]["movies"] += found("Good One")["movies"] + [{**found("No Page")["movies"][0], "links": [{"title": "", "link": "my memory"}]}]
    desk.find()
    assert [m["title"] for m in desk.db.all("SELECT title FROM movies WHERE kind='friday'")] == ["Good One"]


def test_a_claude_limit_loses_nothing(desk):
    desk.replies["week"] = [claude.Reply(error="limit", limited=True, resets_at=at("2027-01-04 12:00"))]
    desk.find()
    r = desk.db.one("SELECT * FROM movies_jobs")
    assert (r["done"], r["tries"]) == (0, 0) and not desk.find("2027-01-04 11:00")
    assert desk.find("2027-01-04 12:10") and desk.movie()


def test_search_by_hand_says_when_claude_is_at_its_limit(desk):
    with desk.db.tx() as c:
        c.execute("UPDATE claude_limit SET paused=1, resets_at=?, next_try=? WHERE id=1", (4e9, 4e9))
    r = desk.web.post("/api/movies/find")
    assert r.status_code == 400 and "Claude is at its limit" in r.json()["detail"]


def test_the_first_sunday_special_is_baahubali(desk):
    movies._start_due(desk.db, at("2026-12-30 23:00"))
    assert not desk.films()
    movies._start_due(desk.db, at("2026-12-31 08:31"))
    f = desk.films()
    assert [(x["mode"], x["due"], x["release_at"]) for x in f] == [("sunday", "2027-01-03", at("2027-01-03 18:00"))]
    assert "How one question kept a whole country waiting" in movies.brief(desk.db, desk.film(f[0]["film_id"]))
    movies._start_due(desk.db, at("2027-01-07 08:31"))
    assert desk.movie("RRR")["day"] == SUN


def test_the_talk_is_looked_at_once_more_before_two(desk):
    desk.data["script"] = script(level="full")
    desk.find()
    movies._start_due(desk.db, at(FRI))
    desk.go()
    f = next(x["film_id"] for x in desk.films() if x["mode"] == "public")
    assert not movies._jobs(desk.db, at("2027-01-08 11:30"))
    desk.data["talk"] = heard(6, verdict="bad")
    assert movies._work(desk.db, at("2027-01-08 12:20"), wait=True) and not movies._jobs(desk.db, at("2027-01-08 12:40"))
    two = movies.second_look(desk.db, f)
    assert not two["same"] and "changed from Full theatre whistles to Whistle not found" in two["sentence"]
    assert desk.db.one("SELECT level FROM movies_films WHERE film_id=?", f)["level"] == "full"      # nothing changes by itself
    assert any(w["title"] == "Bujji" for w in movies.waiting(desk.db))
    desk.data["script"] = script(level="not_found")
    assert desk.web.post(f"/api/movies/{desk.movie()['id']}/new_talk").status_code == 200
    desk.go()
    assert desk.status(f) == "script_wait" and movies.second_look(desk.db, f)["same"]
    assert rules.levels_in(desk.text(f)["lines"][-1]) == {"not_found"}


# -- the public talk ---------------------------------------------------------------------------------------------
def test_a_point_needs_three_different_sources():
    d = heard(3)
    d["sources"] += [source(4, link="https://www.site1.example/other"), source(5, words=source(2)["words"]), source(6, link="a page I remember")]
    d["points"] = [{"group": "story", "point": "same paper twice, a copy, and no link", "tone": "good", "sources": [1, 4, 2, 5, 6]}, {"group": "acting", "point": "three", "tone": "good", "sources": [1, 2, 3]}]
    t = talk.clean(d)
    assert len(t["sources"]) == 3 and [p["kept"] for p in t["points"]] == [False, True]


def test_the_database_refuses_a_point_with_two_sources(desk):
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    f = desk.web.post(f"/api/movies/{i}/start").json()["films"][0]["id"]
    with desk.db.tx() as c:
        talk.save(c, f, i, talk.clean(heard()), 1, 1.0, True)
    p = desk.db.one("SELECT id FROM movies_points WHERE kept=0")["id"]
    with pytest.raises(sqlite3.IntegrityError, match="three different"), desk.db.tx() as c:
        c.execute("UPDATE movies_points SET kept=1 WHERE id=?", (p,))


@pytest.mark.parametrize("good,mixed,bad,level", [(9, 1, 0, "full"), (6, 2, 2, "good"), (3, 2, 5, "one_uncle"), (1, 1, 8, "not_found")])
def test_the_level_comes_from_the_share_of_sources(good, mixed, bad, level):
    assert talk.level([{"verdict": v} for v, n in (("good", good), ("mixed", mixed), ("bad", bad)) for _ in range(n)]) == level


def test_too_little_talk_waits_and_loses_no_try(desk):
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    f = desk.web.post(f"/api/movies/{i}/start").json()["films"][0]["id"]
    desk.data["talk"] = heard(2, points=[])
    desk.go()
    s = desk.db.one("SELECT * FROM steps WHERE film_id=? AND name='talk'", f)
    assert (s["status"], s["tries"]) == ("queued", 0) and "At least 3" in desk.web.get(f"/api/movies/{i}").json()["sentence"]


def public(desk):
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    return i, desk.web.post(f"/api/movies/{i}/start").json()["films"][0]["id"]


def test_public_talk_reaches_the_owner_with_its_sources(desk):
    desk.data["script"] = script(level="full")
    i, f = public(desk)
    desk.go()
    assert desk.status(f) == "script_wait" and [c[0] for c in desk.calls] == ["talk", "facts", "ideas", "script", "check"]
    assert "Public talk: Paper 1" in desk.text(f)["sources"][4]["title"] and "3 different sources" in desk.text(f)["sources"][4]["claim"]
    b = movies.brief(desk.db, desk.film(f))
    assert "The jokes land" in b and "The songs are loud" not in b and "alpha1" not in b
    c = desk.web.get(f"/api/movies/{i}").json()
    assert c["state"] == "script_wait" and [s["state"] for s in c["steps"]] == ["done", "done", "now", "next", "next", "next", "next"] and "posts" not in c["talk"]


def test_a_script_against_the_rules_never_reaches_him(desk):
    desk.data["script"] = script(level="full")
    desk.data["script"]["lines"][1]["en"] = "I give it 4 out of 5."
    _, f = public(desk)
    desk.go()
    assert desk.status(f) == "blocked" and not desk.ver(f, "script") and "star rating" in desk.film(f)["blocked_why"]


@pytest.mark.parametrize("en,why", [("It gets four stars.", "star rating"), ("Box office is on fire.", "box office"), ("This is a fan war.", "fan war"), ("One fan said it is great.", "quotes somebody"),
                                    ('People shout "best film of the year" outside.', "quotes somebody"), ("It is alpha1 beta1 gamma1 delta1 epsilon1 zeta1 indeed.", "word for word"),
                                    ("One uncle whistled.", "another Eela Meter level"), ("I watched it twice.", "watched")])
def test_forbidden_lines(en, why):
    x = script()
    assert not rules.problems(x, "public", "good", [source(1)["words"]])
    x["lines"][2]["en"] = en
    assert any(why in p for p in rules.problems(x, "public", "good", [source(1)["words"]])), en


def test_a_public_script_must_say_the_talk_is_and_its_level():
    x = script()
    x["lines"][0]["en"], x["lines"][-1]["en"] = "People are laughing.", "Go and see."
    p = " ".join(rules.problems(x, "public", "good"))
    assert "The talk is" in p and "No line gives the Eela Meter level" in p


def test_a_list_of_actors_is_not_copying():
    names = "Prabhas Rana Daggubati Anushka Shetty Tamannaah Bhatia"
    assert rules.copied(f"With {names} on screen", [f"Starring {names} and more"], names) == ""


# -- my review ---------------------------------------------------------------------------------------------------
def test_his_review_becomes_the_film_with_his_level(desk):
    desk.data["script"] = script("mine", "one_uncle")
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    r = desk.submit(i, "one_uncle", taps={"music": "good", "who": "families"}).json()
    desk.go()
    f = r["film_id"]
    assert desk.status(f) == "script_wait" and [c[0] for c in desk.calls] == ["facts", "script", "check", "trace"]      # no talk, no invented ideas
    b = movies.brief(desk.db, desk.film(f))
    assert "The second half drags a little." in b and "Music: good" in b and "One uncle whistled" in b


def test_an_opinion_he_did_not_give_is_refused(desk):
    desk.data["script"] = script("mine")
    desk.data["script"]["lines"].insert(3, line("The hero is a genius."))
    real = json.loads(json.dumps(desk.data["script"]))
    desk.data["trace"] = {"lines": [{"id": f"Line {n}", "kind": "opinion", "sentence": s, "words": w} if s is not None else {"id": f"Line {n}", "kind": "plain", "sentence": 0, "words": ""}
                                    for n, (s, w) in enumerate([(None, ""), (1, "laugh riot"), (None, ""), (1, "hero is a genius"), (2, "drags"), (3, "lifts the climax"), (None, ""), (None, "")], 1)]}
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    f = desk.submit(i).json()["film_id"]
    desk.go()
    said = [x["en"] for x in desk.text(f)["lines"]]
    assert "The hero is a genius." not in said and len(said) == len(real["lines"]) - 1
    assert "The hero is a genius." in desk.film(f)["careful"]


def test_hooks_and_the_post_text_follow_the_same_rule(desk):
    x = desk.data["script"] = script("mine")
    x["hooks"] = [line("The hero is a genius."), dict(x["lines"][0]), line("Hello, friends.")]
    x.update(best_hook=1, post={"title": "Bujji", "summary": "The best film of the year", "hashtags": ["#Bujji"]})
    ids = [f"Line {n}" for n in range(1, 8)] + ["Hook 2", "Hook 3"]
    desk.data["trace"] = {"lines": [{"id": i, "kind": "plain", "sentence": 0, "words": ""} for i in ids] + [{"id": i, "kind": "opinion", "sentence": 0, "words": ""} for i in ("Hook 1", "The post text")]}
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    f = desk.submit(i).json()["film_id"]
    desk.go()
    s = desk.text(f)
    assert [h["en"] for h in s["hooks"]] == [x["lines"][0]["en"], "Hello, friends."] and s["best_hook"] == 0 and s["post"]["summary"] == "" and len(s["lines"]) == 7


def test_a_silent_line_needs_no_proof():
    s = {"lines": [{"te": "", "te_script": "", "en": "", "seconds": 2}, line("Hi.")]}
    assert [n for n, _ in rules.said(s)] == ["Line 2"]


def test_a_line_nobody_checked_and_an_extra_claim_are_refused():
    items = [("Line 1", {}), ("Line 2", {}), ("Line 3", {})]
    t = [{"id": "Line 1", "kind": "opinion", "sentence": 9, "words": "x"}, {"id": "Line 2", "kind": "other", "sentence": 0, "words": ""}]
    assert set(rules.untraced(items, t, ["He is good."])) == {"Line 1", "Line 2", "Line 3"}


def test_his_level_never_changes(desk):
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    f = desk.submit(i, "one_uncle").json()["film_id"]
    for sql in ("UPDATE movies_films SET level='full'", "UPDATE movies_reviews SET level='full'", "DELETE FROM movies_reviews"):
        with pytest.raises(sqlite3.IntegrityError), desk.db.tx() as c:
            c.execute(sql)
    desk.data["script"] = script("mine", "full")              # the writer gives another level
    desk.go()
    assert desk.status(f) == "blocked" and "level" in desk.film(f)["blocked_why"]


def test_a_level_changed_by_hand_in_a_line_is_put_back(desk, monkeypatch):
    desk.data["script"] = script("mine")
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    f = desk.submit(i).json()["film_id"]
    desk.go()
    v = desk.ver(f, "script")
    core.edit_lines(desk.db, f, v["id"], [{"id": 7, "en": "Full theatre whistles!"}, {"id": 6, "en": "Pass the samosa."}])
    movies._keep_level(desk.db, desk.film(f), movies.link(desk.db, f))
    e = json.loads((core.folder(f) / "edited.json").read_text())
    assert e["changed"] == [6] and "Good whistles" in e["script"]["lines"][6]["en"] and "put back" in e["note"]


def test_a_review_before_the_script_replaces_the_public_talk(desk):
    i, f = public(desk)
    desk.r.tick("agent")                                      # the talk is collected, no script yet
    r = desk.submit(i, "one_uncle").json()
    assert r["film_id"] == f and len(desk.films()) == 1
    desk.data["script"] = script("mine", "one_uncle")
    desk.go()
    assert desk.status(f) == "script_wait" and desk.films()[0]["mode"] == "mine" and desk.films()[0]["title"] == "Bujji: my review"


def test_a_review_after_the_script_becomes_a_second_film(desk):
    desk.data["script"] = script(level="full")
    i, f = public(desk)
    desk.go()
    r = desk.submit(i, "one_uncle").json()
    assert r["film_id"] != f and "second video" in r["message"] and [x["mode"] for x in desk.films()] == ["public", "mine"]
    again = desk.submit(i, "good").json()                     # he changed his mind before its script was made
    assert again["film_id"] == r["film_id"] and desk.films()[1]["level"] == "good"
    desk.data["script"] = script("mine")
    desk.go()
    assert desk.status(r["film_id"]) == "script_wait" and desk.submit(i, "full").status_code == 400


def test_submit_needs_words_and_a_level(desk):
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    a, b = desk.web.post(f"/api/reviews/{i}/submit", json={"level": "good"}), desk.web.post(f"/api/reviews/{i}/submit", json={"text": REVIEW})
    assert a.status_code == b.status_code == 400 and "level" in b.json()["detail"] and not desk.films()
    assert desk.web.post(f"/api/reviews/{i}", json={"level": "five stars"}).status_code == 400
    assert desk.web.post(f"/api/reviews/{i}", json={"text": "half", "taps": {"music": "good"}}).json()["review"]["text"] == "half"


def test_my_review_waits_for_him_on_friday(desk):
    desk.find()
    i = desk.movie()["id"]
    assert desk.web.post(f"/api/movies/{i}", json={"mode": "mine", "picked": True}).json()["state"] == "needs_review"
    movies._start_due(desk.db, at(FRI))
    assert not [x for x in desk.films() if x["mode"] != "sunday"]


# -- the voice note ----------------------------------------------------------------------------------------------
def note(tmp_path, ext="wav"):
    p = tmp_path / f"n.{ext}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=1", p], check=True)
    return p.read_bytes()


def test_a_voice_note_becomes_text_he_reads_before_the_script(desk, tmp_path, monkeypatch):
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    monkeypatch.setattr(voice, "ready", lambda: True)
    monkeypatch.setattr(voice, "listen", lambda p, lang: "సినిమా బాగుంది")
    r = desk.web.post(f"/api/reviews/{i}/voice", files={"file": ("n.webm", note(tmp_path, "webm"))})
    assert r.status_code == 200 and r.json()["review"]["voice_state"] == "queued" and r.json()["review"]["voice"].endswith(".mp3")
    assert "still being turned into text" in desk.web.post(f"/api/reviews/{i}/submit", json={"level": "good"}).json()["detail"]
    LISTEN(desk.db, wait=True)
    c = desk.web.get(f"/api/reviews/{i}").json()
    assert c["review"]["text"] == "సినిమా బాగుంది" and not desk.films()


def test_without_the_tool_the_note_is_kept_and_he_types(desk, tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "ready", lambda: False)
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    r = desk.web.post(f"/api/reviews/{i}/voice", files={"file": ("n.mp3", note(tmp_path, "mp3"))}).json()["review"]
    assert (core.DATA / r["voice"]).exists() and "Please type your review" in r["voice_sentence"] and desk.submit(i).status_code == 200


@pytest.mark.parametrize("name,data", [("n.exe", b"x"), ("n.wav", b"no sound here")])
def test_other_files_are_refused(desk, name, data):
    i = desk.web.post("/api/movies", json={"title": "Bujji"}).json()["id"]
    assert desk.web.post(f"/api/reviews/{i}/voice", files={"file": (name, data)}).status_code == 400


def test_a_long_note_is_cut_where_he_breathes():
    assert voice.cuts(30, [5, 11, 14, 22.5]) == [(0.0, 11), (11, 22.5), (22.5, 30)] and voice.cuts(4, []) == [(0.0, 4)]


# -- pictures and the re-release ---------------------------------------------------------------------------------
def test_a_poster_needs_its_credit_and_its_page(desk):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (20, 30)).save(b, "PNG")
    i, f = public(desk)
    send = lambda **k: desk.web.post(f"/api/movies/{i}/pictures", files={"file": ("p.png", b.getvalue())}, data=k)
    assert movies.pictures(desk.db, f) == [] and send(kind="poster").status_code == 400 and send(kind="clip", credit="A", source="https://a.example/p").status_code == 400
    assert send(kind="poster", credit="Poster: A Studio", source="https://a.example/p").status_code == 200
    assert [p["credit"] for p in movies.pictures(desk.db, f)] == ["Poster: A Studio"]


@pytest.mark.parametrize("text", ["Releasing this Friday!", "It hits theatres tomorrow.", "Book your tickets.", "ఈ శుక్రవారం థియేటర్లలో", "రిలీజ్ అవుతోంది", "రేపు విడుదల", "ee shukravaram", "repu release", "Now in cinemas"])
def test_words_of_the_release_week_are_found(text):
    assert movies.stale(text)


@pytest.mark.parametrize("text", ["The talk is good.", "He lost everything that day.", "రేపు వస్తా అన్నాడు", "One Friday night in Vizag", "Wait for OTT"])
def test_other_words_stay(text):
    assert movies.stale(text) == []


def test_the_list_page_answers(desk):
    desk.find()
    r = desk.web.get("/api/movies").json()
    assert len(r["levels"]) == 4 and r["sunday"]["movie"]["title"] == "Baahubali" and {"what", "link"} == set((r["movies"] or [{"needs": {"what": 1, "link": 1}}])[0]["needs"] or {"what": 1, "link": 1})
    assert desk.web.post("/api/movies", json={"title": " "}).status_code == 400


LISTEN = movies._listen
