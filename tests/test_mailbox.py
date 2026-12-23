"""Approval by email: what counts as yes, and that nothing else can approve."""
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
                                       ("No.", "reject"), ("no music please", "rework"), ("  ", "")])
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
