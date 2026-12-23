"""The Colab machine is given back however a job ends, and a finished shot is never made twice."""
import hashlib
import json
import subprocess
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
