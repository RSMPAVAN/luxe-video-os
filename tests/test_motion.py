"""The Colab machine is given back however a job ends, and a finished shot is never made twice."""
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

import pytest

from engines.motion import colab as motion


@pytest.mark.parametrize("how", ["good", "no machine", "upload fails"])
def test_the_machine_is_always_given_back(tmp_path, how):
    f = tmp_path / "job1"
    (f / "in").mkdir(parents=True)
    (f / "in/a.png").write_bytes(b"p")
    (f / "job.json").write_text(json.dumps({"items": [{"id": "a"}]}))
    calls = []

    def call(*a, **k):
        calls.append(a[0])
        bad = (how, a[0]) in (("no machine", "new"), ("upload fails", "upload"))
        if a[0] == "download":
            Path(a[4]).write_bytes({"run.log": b"x", "exit.txt": b"exit 0", "a.mp4": b"film", "a.json": json.dumps({"sha256": hashlib.sha256(b"film").hexdigest()}).encode()}[Path(a[3]).name])
        return subprocess.CompletedProcess(a, int(bad), "Usage rate: 7.5/hr", "no")
    r = motion.run(f, 15, call=call, sleep=lambda s: None, say=lambda *_: None)
    assert calls[-1] in ("stop", "sessions") and "stop" in calls and r["stop_confirmed"] and r["made"] == (how == "good")
    if how == "no machine":
        assert calls.count("new") == len(motion.MACHINES) and r["units_at_most"] == 0
    if how == "good":
        n = len(calls)
        assert motion.run(f, 15, call=call)["ended"] == "nothing to do" and len(calls) == n


def job(tmp_path, **k):
    f = tmp_path / "job1"
    (f / "in").mkdir(parents=True)
    (f / "in/a.png").write_bytes(b"p")
    (f / "job.json").write_text(json.dumps({"items": [{"id": "a"}], **k}))
    return f


def test_a_machine_that_was_left_running_is_given_back_and_its_units_count(tmp_path):
    f, calls = job(tmp_path), []
    live = tmp_path / "live.json"
    live.write_text(json.dumps({"seen": 0, "since": time.time() - 2 * 3600, "name": "old-one", "machine": "T4", "job": "job1", "rate": 7.5, "most": 20, "total": 1, "made": 0}))

    def call(*a, **k):
        calls.append(a)
        return subprocess.CompletedProcess(a, 1, "", "no")
    r = motion.run(f, 18, call=call, sleep=lambda s: None, say=lambda *_: None)
    assert calls == [("stop", "-s", "old-one")] and r["ended"] == "the units for this film are used", "15 of 18 units are gone, so no new machine starts"
    row = json.loads((tmp_path / "units.jsonl").read_text().splitlines()[0])
    assert row["units_at_most"] == pytest.approx(15, abs=.1) and row["job"] == "job1" and not live.exists()


def test_a_machine_of_another_running_program_is_left_alone(tmp_path):
    f, live = job(tmp_path), tmp_path / "live.json"
    live.write_text(json.dumps({"since": time.time(), "name": "theirs", "pid": os.getppid(), "machine": "T4", "job": "job2", "rate": 7.5, "most": 20}))
    r = motion.run(f, 18, call=lambda *a, **k: pytest.fail(str(a)), sleep=lambda s: None, say=lambda *_: None)
    assert r["machine"] is None and "another job" in r["ended"] and live.exists() and not (tmp_path / "units.jsonl").exists()


def test_after_a_try_without_a_clip_another_kind_of_machine_comes_first(tmp_path):
    asked = []

    def call(*a, **k):
        if a[0] == "new":
            asked.append(a[3:])
        return subprocess.CompletedProcess(a, 1, "", "no")
    motion.run(job(tmp_path, skip=1), 15, call=call, sleep=lambda s: None, say=lambda *_: None)
    assert asked == [tuple(m) for m in motion.MACHINES[1:] + motion.MACHINES[:1]]


def test_no_card_is_told_plainly_and_a_card_given_too_late_is_noticed(tmp_path):
    import subprocess as sp
    (tmp_path / "film1" / "in").mkdir(parents=True)
    (tmp_path / "film1" / "in" / "a.png").write_bytes(b"x")
    (tmp_path / "film1" / "job.json").write_text('{"items": [{"id": "a"}]}')
    for active, seen in ((0, False), (1, True)):
        call = lambda *a, **k: sp.CompletedProcess(a, 1 if a[0] == "new" else 0, f"Active assignments: {active}" if a[0] == "usage" else "", "503")
        r = motion.run(tmp_path / "film1", 25, call=call, sleep=lambda s: None, say=lambda *a: None)
        assert r["machine"] is None and r["units_at_most"] == 0 and "no graphics card is free" in r["ended"] and ("MAY STILL RUN" in r["ended"]) == seen
