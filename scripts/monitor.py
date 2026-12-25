"""Is the studio alive? .venv/bin/python scripts/monitor.py [port]. Ends with 0 when all is well, 1 when the app does not answer or has a problem.

It is not started by anything. It asks only this Mac."""
import json
import sys
import urllib.request

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8899
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/system", timeout=15) as r:
        d = json.load(r)
except (OSError, ValueError):
    raise SystemExit("The app does not answer. Open it again, then look at data/logs/luxe.jsonl.") from None
print(d["sentence"])
for a in d["alerts"]:
    print(f"  {a['what']} {a['do']}")
sys.exit(d["state"] == "problem")
