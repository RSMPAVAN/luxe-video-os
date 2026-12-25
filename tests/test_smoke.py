"""The real app as its own program, on a spare port and an empty folder: it starts, answers, writes its log and closes."""
import json
import socket
import sys

from luxe import config

sys.path.insert(0, str(config.ROOT / "scripts"))
import release  # noqa: E402
import staging  # noqa: E402


def test_the_app_starts_answers_and_stops(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = staging.start(config.ROOT, tmp_path, port)
    try:
        assert staging.up(port, 90) and p.poll() is None
        bad = release.smoke(port, config.version())
        if not (config.ROOT / "web" / "dist" / "index.html").exists():
            bad = [x for x in bad if not x.startswith("/:")]
        assert bad == []
    finally:
        p.terminate()
        p.wait(20)
    first = json.loads((tmp_path / "logs" / "luxe.jsonl").read_text().splitlines()[0])
    assert first["what"].startswith("started")
