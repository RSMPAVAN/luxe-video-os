"""Approval by email: what counts as yes, and that nothing else can approve."""
from datetime import datetime
from email.message import EmailMessage

import pytest

from luxe import core, mailbox

ME = "owner@example.org"


class Box:
    def __init__(self):
        self.sent, self.inbox = [], []

    def send(self, m):
        self.sent.append(m)

    def answers(self, codes):
        return [m for m in self.sent + self.inbox if any(c in str(m["Subject"]) for c in codes)]

    def answer(self, text, to, sender=ME, n=[0]):
        n[0] += 1
        m = EmailMessage()
        m["From"], m["Subject"], m["Message-ID"] = sender, "Re: " + str(to["Subject"]), f"<{n[0]}@x>"
        m.set_content(text + "\n\nOn Thu, 24 Dec 2026 at 10:00, LUXE STUDIOS wrote:\n> yes approve it\n")
        self.inbox.append(m)


@pytest.fixture
def waiting(studio):
    i, box = studio.begin(), Box()
    studio.drain(studio.runner())
    mailbox.tick(studio.db, box, ME)
    return studio, i, box


@pytest.mark.parametrize("text,want", [("Yes", "approve"), ("ok!", "approve"), ("Yes, approved.", "approve"), ("yes but change line 3", "rework"), ("not ok", "rework"),
                                       ("No.", "ask"), ("Reject", "ask"), ("Reject: the ending is weak", "rework"), ("stop", "reject"), ("don't stop here", "rework"), ("no music please", "rework"), ("  ", "")])
def test_meaning(text, want):
    assert mailbox.meaning(text)[0] == want


def test_times_become_moments_in_the_film():
    assert mailbox.meaning("0:12 too loud\n1:05 - wrong face\nnice end")[1] == [{"t": 12, "text": "too loud"}, {"t": 65, "text": "wrong face"}, {"t": None, "text": "nice end"}]


def test_each_version_is_sent_once_and_only_to_him(waiting):
    s, i, box = waiting
    mailbox.tick(s.db, box, ME)
    assert len(box.sent) == 1 and box.sent[0]["To"] == ME and s.status(i) == "script_wait"


def test_yes_starts_production_and_is_written_down(waiting):
    s, i, box = waiting
    box.answer("Yes", box.sent[0])
    mailbox.tick(s.db, box, ME)
    mailbox.tick(s.db, box, ME)
    a = s.db.all("SELECT * FROM approvals WHERE film_id=?", i)
    assert s.status(i) == "producing" and len(a) == 1 and a[0]["words"].startswith("by email") and len(box.sent) == 2


def test_comments_bring_a_new_version_by_email(waiting):
    s, i, box = waiting
    box.answer("Make it funnier", box.sent[0])
    mailbox.tick(s.db, box, ME)
    s.drain(s.runner())
    mailbox.tick(s.db, box, ME)
    assert s.status(i) == "script_wait" and "version 2" in box.sent[-1].get_body().get_content()


def test_a_stranger_or_a_wrong_code_changes_nothing(waiting):
    s, i, box = waiting
    box.answer("yes", box.sent[0], sender="someone@example.org")
    m = EmailMessage()
    m["From"], m["Subject"], m["Message-ID"] = ME, "Re: x [LUXE 0000000000000000]", "<z@x>"
    m.set_content("yes")
    box.inbox.append(m)
    mailbox.tick(s.db, box, ME)
    assert s.status(i) == "script_wait" and len(box.sent) == 1


def test_an_old_yes_never_approves_a_newer_version(waiting):
    s, i, box = waiting
    core.decide(s.db, i, s.ver(i, "script")["id"], "rework", [{"t": None, "text": "change"}])
    s.drain(s.runner())
    box.answer("yes", box.sent[0])
    mailbox.tick(s.db, box, ME)
    assert s.status(i) == "script_wait" and any("was not used" in m.get_body().get_content() for m in box.sent)


def test_a_failed_send_is_tried_again(studio):
    i, box = studio.begin(), Box()
    studio.drain(studio.runner())
    box.send = lambda m: (_ for _ in ()).throw(OSError("no internet"))
    with pytest.raises(OSError):
        mailbox.tick(studio.db, box, ME)
    del box.send
    mailbox.tick(studio.db, box, ME)
    assert len(box.sent) == 1


def test_a_finished_film_comes_as_a_small_attachment(studio):
    i, _ = studio.to_final()
    box = Box()
    mailbox.tick(studio.db, box, ME)
    a = next(box.sent[0].iter_attachments())
    assert a.get_content_type() == "video/mp4" and 10_000 < len(a.get_content()) < mailbox.MOST


def test_a_bare_no_asks_what_to_change_and_throws_nothing_away(waiting):
    s, i, box = waiting
    box.answer("No", box.sent[0])
    mailbox.tick(s.db, box, ME)
    assert s.status(i) == "script_wait" and "what should change" in box.sent[-1].get_body().get_content()
    box.answer("stop", box.sent[0])
    mailbox.tick(s.db, box, ME)
    assert s.status(i) == "rejected"


def test_a_big_film_is_named_by_its_place(studio, monkeypatch):
    import small
    i = small.written(studio)
    studio.yes(i, "script")
    small.finish(studio, i)
    monkeypatch.setattr(mailbox, "MOST", 10)
    box = Box()
    mailbox.tick(studio.db, box, ME)
    assert not list(box.sent[0].iter_attachments()) and "film_r1.mp4" in box.sent[0].get_content()


# -- the message at 9 in the morning
def at(clock):
    return datetime.strptime(f"2027-01-15 {clock}", "%Y-%m-%d %H:%M").timestamp()


@pytest.fixture
def two(studio, monkeypatch):
    import small
    from luxe.wings import daily
    ids = [small.written(studio, title=t) for t in ("Animal story 3", "Potta Man 3")]
    monkeypatch.setattr(daily, "morning", lambda db, day=None: {"ready": [{"film_id": i} for i in ids], "missing": []})
    return studio, ids, Box()


def test_both_screenplays_come_in_one_mail_at_nine(two):
    s, ids, box = two
    mailbox.tick(s.db, box, ME, at("08:50"))
    assert not box.sent
    for t in ("09:00", "09:01", "12:00"):
        mailbox.tick(s.db, box, ME, at(t))
    text = box.sent[0].get_content()
    assert len(box.sent) == 1 and "1. Animal story 3" in text and "2. Potta Man 3" in text and text.count("Kukka tondaraga lechindi") == 4


def test_each_film_has_its_own_answer(two):
    s, (a, b), box = two
    mailbox.tick(s.db, box, ME, at("09:00"))
    box.answer("1 yes\n2. the ending is weak\nmake it louder", box.sent[0])
    mailbox.tick(s.db, box, ME, at("09:10"))
    assert s.status(a) == "producing" and s.status(b) == "writing" and s.db.one("SELECT text FROM comments")["text"] == "the ending is weak\nmake it louder"


@pytest.mark.parametrize("text", ["yes", "yes to both", "good ones\n1 yes", "3 yes"])
def test_an_answer_without_a_number_approves_nothing(two, text):
    s, (a, b), box = two
    mailbox.tick(s.db, box, ME, at("09:00"))
    box.answer(text, box.sent[0])
    mailbox.tick(s.db, box, ME, at("09:10"))
    assert s.status(a) == s.status(b) == "script_wait" and "could not tell" in box.sent[-1].get_content()


def test_the_second_answer_can_come_later_and_strangers_never_count(two):
    s, (a, b), box = two
    mailbox.tick(s.db, box, ME, at("09:00"))
    box.answer("1 yes\n2 yes", box.sent[0], sender="other@example.org")
    mailbox.tick(s.db, box, ME, at("09:05"))
    assert s.status(a) == s.status(b) == "script_wait"
    box.answer("2 yes", box.sent[0])
    mailbox.tick(s.db, box, ME, at("09:10"))
    assert (s.status(a), s.status(b)) == ("script_wait", "producing")
    box.answer("1 stop", box.sent[0])
    mailbox.tick(s.db, box, ME, at("09:20"))
    assert s.status(a) == "rejected" and s.status(b) == "producing"


def test_a_late_screenplay_is_waited_for_until_half_past_nine(two):
    s, (a, b), box = two
    with s.db.tx() as c:
        c.execute("UPDATE films SET status='writing' WHERE id=?", (b,))
    mailbox.tick(s.db, box, ME, at("09:10"))
    assert not box.sent
    mailbox.tick(s.db, box, ME, at("09:30"))
    with s.db.tx() as c:
        c.execute("UPDATE films SET status='script_wait' WHERE id=?", (b,))
    mailbox.tick(s.db, box, ME, at("10:00"))
    assert len(box.sent) == 2 and "2. Potta" not in box.sent[0].get_content() and "Potta Man 3" in str(box.sent[1]["Subject"])


def test_a_bulletin_says_when_it_goes_out(waiting, monkeypatch):
    monkeypatch.setattr(mailbox, "_preview", lambda v: None)     # there is no film here, only its words matter
    studio, i, _ = waiting
    v = studio.db.one("SELECT * FROM versions WHERE film_id=?", i)
    f = {**studio.film(i), "kind": "bulletin", "due": "2026-12-26 09:00", "careful": ""}
    say = lambda **more: mailbox.compose(studio.db, {**f, **more}, {**v, "kind": "final"}, "C", ME).get_content()
    assert "goes out at 09:00" in say()
    assert "only after your yes" in say(careful="Look at line 2")
    with studio.db.tx() as c:
        c.execute("INSERT INTO approvals(film_id,version_id,kind,decision,words,at) VALUES(?,?,'script','rework','too long',1)", (i, v["id"]))
    assert "only after your yes" in say() and "goes out at" not in say()
