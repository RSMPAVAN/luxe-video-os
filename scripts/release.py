"""Makes a new version of the app and switches to it: .venv/bin/python scripts/release.py

1. All checks. 2. A folder of its own in ../releases with exactly the saved (committed) code. 3. It is started on a copy of the data and tried. 4. A backup. 5. The switch.
6. If the app runs by itself (Install LUXE), it is restarted and tried again. When that fails, it goes back to the version before, by itself.

Nothing leaves this Mac. Old versions are kept. The data is never copied into a version: every version works with the same data, so changes to the database may only add things."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import staging  # noqa: E402

HOME = ROOT.parent / "releases"
LINKS = (".env", ".venv", "data", "engines/story3d/three/node_modules")      # these stay in the work copy and are shared
PAGES = ("/healthz", "/", "/api/home", "/api/calendar", "/api/shows", "/api/news", "/api/library", "/api/crew", "/api/health", "/api/settings", "/api/system")


def smoke(port: int, version: str = "") -> list[str]:
    """The pages answer, the version is the right one, and the door is closed for strangers."""
    bad = []
    for p in PAGES:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{p}", timeout=30) as r:
                body = r.read()
                if p == "/" and b'id="root"' not in body:
                    bad.append("the page is empty")
                if p == "/api/system" and version and json.loads(body)["version"] != version:
                    bad.append(f"another version answers: {json.loads(body)['version']}")
        except (OSError, ValueError) as e:
            bad.append(f"{p}: {e}")
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/home", headers={"Origin": "https://evil.example"}), timeout=30)
        bad.append("another website was let in")
    except urllib.error.HTTPError as e:
        bad += [] if e.code == 403 else [f"another website got the answer {e.code}"]
    except OSError as e:
        bad.append(str(e))
    return bad


def build(version: str, root: Path = ROOT, home: Path = HOME) -> Path:
    """The folder of a version: the saved code, the built page and links to what is shared."""
    to = home / version
    to.mkdir(parents=True)
    pack = subprocess.run(["git", "archive", "--format=tar", "HEAD", "."], cwd=root, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-xf", "-", "-C", str(to)], input=pack, check=True)
    shutil.copytree(root / "web" / "dist", to / "web" / "dist", dirs_exist_ok=True)
    for x in LINKS:
        if (root / x).exists() and not (to / x).exists():
            (to / x).parent.mkdir(parents=True, exist_ok=True)
            (to / x).symlink_to(root / x)
    (to / "VERSION").write_text(version + "\n")
    return to


def point(name: str, to: Path, home: Path = HOME) -> None:
    """The switch is one step: there is never a moment without a version."""
    new = home / f".{name}.new"
    new.unlink(missing_ok=True)
    new.symlink_to(to.name)
    os.replace(new, home / name)


def current(home: Path = HOME, name: str = "current") -> Path | None:
    p = home / name
    return p.resolve() if p.exists() else None


def switch(to: Path, home: Path = HOME) -> None:
    old = current(home)
    if old and old != to.resolve():
        point("previous", old, home)
    point("current", to, home)


def restart() -> bool:
    """True if the app runs by itself and was started again. An app that was opened by hand is left alone."""
    from luxe.server import AGENT
    me = f"gui/{os.getuid()}/{AGENT.stem}"
    if subprocess.run(["launchctl", "print", me], capture_output=True).returncode:
        return False
    subprocess.run(["launchctl", "kickstart", "-k", me], capture_output=True, check=True)
    return True


def go_live(to: Path, home: Path = HOME, *, again=restart, look=smoke, up=staging.up, port: int = 8899) -> bool:
    """Switches, tries, and goes back when it does not work."""
    old = current(home)
    switch(to, home)
    try:
        if not again():
            print(f"{to.name} is ready. Close the app and open it again to use it.")
            return True
        bad = look(port, to.name) if up(port) else ["the app does not answer"]
    except Exception as e:  # noqa: BLE001 - whatever happened, the old version must come back
        bad = [f"{type(e).__name__}: {e}"]
    if not bad:
        print(f"{to.name} is running.")
        return True
    print(f"The new version does not work: {'; '.join(bad)}")
    if old:
        point("current", old, home)
        again()
        ok = up(port) and not look(port, old.name)
        print(f"Back to {old.name}. " + ("It works." if ok else "It does not answer yet: open the app and look at data/logs/luxe.jsonl."))
    else:
        (home / "current").unlink()                           # only the link: the app runs from the work copy again
        again()
        print("Back to the work copy.")
    return False


def rehearse(to: Path, version: str, port: int = 8897) -> list[str]:
    base = ROOT.parent / "staging"
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="release-", dir=base) as t:
        staging.copy(Path(t))
        p = staging.start(to, Path(t), port, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            if not staging.up(port) or p.poll() is not None:
                return ["it does not start"]
            return smoke(port, version)
        finally:
            p.terminate()
            p.wait(20)


def main() -> int:
    if subprocess.run(["git", "status", "--porcelain", "."], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip():
        print("There are changes that are not saved in git. A version is made only from saved code.")
        return 1
    import check_all
    if check_all.main([]):
        print("No new version was made.")
        return 1
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    version = f"{time.strftime('%Y-%m-%d_%H%M%S')}_{re.sub(r'[^0-9a-f]', '', sha)}"
    to = build(version)
    if bad := rehearse(to, version):
        print(f"The new version does not work on a copy of the data, so nothing was switched: {'; '.join(bad)}")
        return 1
    from luxe import backup
    from luxe.db import DB
    print(f"Backup made: {backup.run(DB()).name}")
    return 0 if go_live(to) else 1


if __name__ == "__main__":
    sys.exit(main())
