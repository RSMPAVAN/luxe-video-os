"""Installs LUXE so it starts at login and starts again if it stops. `--remove` takes it away. Nothing needs an administrator."""
import os
import plistlib
import subprocess
import sys

from luxe.config import ROOT
from luxe.server import AGENT

me = f"gui/{os.getuid()}"
subprocess.run(["launchctl", "bootout", me, str(AGENT)], capture_output=True)
if "--remove" in sys.argv:
    AGENT.unlink(missing_ok=True)
    print("LUXE does not start at login any more.")
    sys.exit()
logs = os.path.expanduser("~/Library/Logs/LUXE.log")
AGENT.parent.mkdir(exist_ok=True)
AGENT.write_bytes(plistlib.dumps({
    "Label": AGENT.stem, "ProgramArguments": [str(ROOT / ".venv/bin/python"), "-m", "luxe.server"], "WorkingDirectory": str(ROOT),
    "EnvironmentVariables": {"PATH": f"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:{os.path.expanduser('~/.local/bin')}", "LANG": "en_US.UTF-8"},
    "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 10, "ProcessType": "Standard", "StandardOutPath": logs, "StandardErrorPath": logs}))
r = subprocess.run(["launchctl", "bootstrap", me, str(AGENT)], capture_output=True, text=True)
print("LUXE starts at login." if r.returncode == 0 else f"macOS refused: {r.stderr.strip()}")
