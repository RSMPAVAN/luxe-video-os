import json
import os
import tempfile

os.environ["LUXE_DATA"] = tempfile.mkdtemp(prefix="luxe-test-")

import pytest  # noqa: E402

from luxe import claude, config, core, greybox, wings  # noqa: E402
from luxe.db import DB  # noqa: E402
from luxe.runner import Runner  # noqa: E402

LINES = [{"te": f"line {i} okati rendu", "te_script": "x", "en": f"line {i} one two", "sources": [1] if i == 0 else []} for i in range(5)]


class FakeClaude:
    """Answers like Claude Code. `first` can hold replies to give before the normal ones."""

    def __init__(self):
        self.calls, self.first = [], []

    def __call__(self, prompt, *, schema=None, **k):
        self.calls.append(prompt)
        if self.first:
            return self.first.pop(0)
        n = len(self.calls)
        data = ({"facts": [{"claim": "a"}, {"claim": "b"}]} if schema is greybox.FACTS else
                {"lines": json.loads(json.dumps(LINES))} if schema is greybox.SCRIPT else {"clarity": 4, "reason": "ok"})
        return claude.Reply(ok=True, data=data, usd=.01, tokens=100, windows={"five_hour": {"utilization": .01 * n}, "seven_day": {"utilization": .001 * n}})


class Studio:
    def __init__(self, db, fake):
        self.db, self.fake, self.t = db, fake, 1_800_000_000.0

    def runner(self):
        return Runner(self.db, now=lambda: self.t, probe=lambda: self.fake("probe"))

    def begin(self, kind="film", due="2027-01-15", row=None, title="Test"):
        with self.db.tx() as c:
            i = core.new_film(c, kind=kind, show="grey", title=title, due=due, row_id=row)
            core.start_round(c, i, "writing", greybox.WRITING, new_round=False)
        return i

    def drain(self, r):
        for _ in range(80):
            if not (r.tick("agent") or r.tick("work")):
                return
        raise AssertionError("never finished")

    def film(self, i):
        return self.db.one("SELECT * FROM films WHERE id=?", i)

    def status(self, i):
        return self.film(i)["status"]

    def ver(self, i, kind):
        return self.db.one("SELECT * FROM versions WHERE film_id=? AND kind=? ORDER BY number DESC LIMIT 1", i, kind)

    def yes(self, i, kind):
        return core.decide(self.db, i, self.ver(i, kind)["id"], "approve")

    def to_final(self, **k):
        i, r = self.begin(**k), self.runner()
        self.drain(r)
        self.yes(i, "script")
        self.drain(r)
        assert self.status(i) == "final_wait", (self.film(i), self.ver(i, "final"))
        return i, r


@pytest.fixture(autouse=True)
def no_real_colab(monkeypatch):
    """A test must never rent a machine, whatever the settings say."""
    from luxe import production
    production._tools()
    import colab
    monkeypatch.setattr(colab, "EXE", "/usr/bin/false")
    monkeypatch.setitem(config.LIMITS, "motion", "camera")


@pytest.fixture
def studio(tmp_path, monkeypatch, tmp_path_factory):
    shared = tmp_path_factory.getbasetemp().parent / "shots"      # real shots, rendered once for all tests
    shared.mkdir(exist_ok=True)
    (tmp_path / "cache").symlink_to(shared)
    for m in ("config", "core", "greybox", "story", "mailbox", "production", "db"):
        monkeypatch.setattr(f"luxe.{m}.DATA", tmp_path)
    for m in wings.modules():
        if hasattr(m, "DATA"):
            monkeypatch.setattr(m, "DATA", tmp_path)
    fake = FakeClaude()
    monkeypatch.setattr(claude, "run", fake)
    db = DB(tmp_path / "luxe.db")
    with db.tx() as c:
        c.execute("INSERT INTO shows(id,name,format) VALUES('grey','Grey','greybox')")
    return Studio(db, fake)
