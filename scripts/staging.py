"""A second studio to try things in: .venv/bin/python scripts/staging.py [port]

It works on a copy of your data, on another port, without mail, Claude, news or paid calls, and nothing in it can be marked as posted. Close it with Ctrl+C: the copy is then removed."""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from luxe.config import DATA  # noqa: E402

LEAVE = {"models", "cache", "logs", "backups", "luxe.db", "luxe.db-wal", "luxe.db-shm", ".backup.db"}


def copy(to: Path) -> None:
    """The database is copied safely while the app works. Films are cloned by macOS, which takes no space until one of them changes."""
    to.mkdir(parents=True, exist_ok=True)
    if (DATA / "luxe.db").exists():
        a, b = sqlite3.connect(f"{(DATA / 'luxe.db').resolve().as_uri()}?mode=ro", uri=True), sqlite3.connect(to / "luxe.db")
        try:
            a.backup(b)
        finally:
            a.close()
            b.close()
    for p in DATA.iterdir() if DATA.is_dir() else ():
        if p.name in LEAVE or p.name.startswith(("before restore", ".")):
            continue
        if subprocess.run(["cp", "-cR", str(p), str(to / p.name)], capture_output=True).returncode:
            (shutil.copytree if p.is_dir() else shutil.copy2)(p, to / p.name, **({"dirs_exist_ok": True} if p.is_dir() else {}))


def start(root: Path, data: Path, port: int, **k) -> subprocess.Popen:
    env = {**os.environ, "LUXE_DATA": str(data), "LUXE_PORT": str(port), "LUXE_STAGING": "1", "LUXE_MODE": "local", "LUXE_WORK_COPY": "1"}
    return subprocess.Popen([str(ROOT / ".venv" / "bin" / "python"), "-m", "luxe.server"], cwd=root, env=env, **k)


def up(port: int, seconds: float = 60) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=3) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(.5)
    return False


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8898
    if port == 8899:
        raise SystemExit("8899 is your real studio. Choose another port.")
    base = ROOT.parent / "staging"
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="copy-", dir=base) as t:
        copy(Path(t))
        p = start(ROOT, Path(t), port)
        try:
            print(f"The test copy is open at http://127.0.0.1:{port}. Ctrl+C closes it." if up(port) else "The test copy did not start.", flush=True)
            p.wait()
        except KeyboardInterrupt:
            pass
        finally:
            p.terminate()
            p.wait(20)


if __name__ == "__main__":
    main()
