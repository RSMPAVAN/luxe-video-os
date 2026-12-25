"""Everything that must be right before a release: .venv/bin/python scripts/check_all.py [--fast] [--no-web] [--offline]

--fast leaves out the tests that render films. Only the names and versions of packages go out, to osv.dev and the npm registry, to ask for known holes. --offline leaves that out."""
import json
import re
import subprocess
import sys
import time
import urllib.request
from importlib.metadata import distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SLOW = ("test_flow.py", "test_production.py", "test_motion.py", "test_editions.py")
KEYS = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----\n|\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{24,}|\bAIza[\w-]{35}\b|\bgh[pousr]_[A-Za-z0-9]{36,}|\bgithub_pat_\w{40,}|\bAKIA[A-Z0-9]{16}\b|\bxox[abprs]-[\w-]{20,}|"
                  r"\bGOCSPX-[\w-]{20,}|\b(?:hf|rpa)_[A-Za-z0-9]{30,}|(?:PASSWORD|SECRET|API_KEY|TOKEN)[\"']?\s*[=:]\s*[\"'][A-Za-z0-9+/_-]{16,}[\"']")
# a known hole without a repaired version, that this program cannot reach. Looked at again after the date
SEEN = {"GHSA-rr9w-vmjp-9cg9": "2027-01-31"}       # Pillow 13.0.0, only in its picture arithmetic, which nothing here uses
PRIVATE = re.compile(r"(^|/)(\.env(\.|$)|data/|.*\.(?:db|sqlite|pem|key|p12)$)")


def secrets() -> list[str]:
    """In every file that would be pushed. Only the place is shown, never the key."""
    files = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "."], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
    bad = []
    for f in filter(None, files):
        p = ROOT / f
        if PRIVATE.search(f):
            bad.append(f"{f} must not be in the repository")
        elif p.is_file() and p.stat().st_size < 3_000_000:
            text = p.read_bytes().decode("utf-8", "ignore")
            bad += [f"{f}, line {text[:m.start()].count(chr(10)) + 1} looks like a key" for m in KEYS.finditer(text)]
    return bad


def python_packages() -> list[str]:
    have = sorted({(d.metadata["Name"], d.version) for d in distributions() if d.metadata["Name"] and d.metadata["Name"] != "luxe-video-os"})
    q = json.dumps({"queries": [{"package": {"name": n, "ecosystem": "PyPI"}, "version": v} for n, v in have]}).encode()
    with urllib.request.urlopen(urllib.request.Request("https://api.osv.dev/v1/querybatch", q, {"Content-Type": "application/json"}), timeout=60) as r:
        got = json.load(r)["results"]
    if len(got) != len(have):
        return ["osv.dev did not answer for every package"]
    if uses := subprocess.run(["git", "grep", "-l", "Image" + "Math", "--", "*.py"], cwd=ROOT, capture_output=True, text=True).stdout.split():
        return [f"{x} uses the part of Pillow that has a known hole" for x in uses]
    new = lambda g: [x["id"] for x in g.get("vulns", []) if time.strftime("%Y-%m-%d") > SEEN.get(x["id"], "")]
    return [f"{n} {v}: {', '.join(bad)}" for (n, v), g in zip(have, got) if (bad := new(g))]


def command(*c: str, cwd: Path = ROOT, most: int = 1800):
    def go() -> list[str]:
        p = subprocess.run(c, cwd=cwd, capture_output=True, text=True, timeout=most)
        return [] if p.returncode == 0 else (p.stdout + p.stderr).strip().splitlines()[-25:]
    return go


def jobs(fast: bool, web: bool, online: bool) -> list[tuple]:
    py, w = sys.executable, ROOT / "web"
    out = [("No keys and no private files", secrets), ("Samples for every rule", command(py, "scripts/evals.py")),
           ("Python tests", command(py, "-m", "pytest", "-q", "-n", "4", *(f"--ignore=tests/{t}" for t in SLOW if fast)))]
    if web:
        out += [("Web: types", command("npx", "tsc", "--noEmit", cwd=w)), ("Web: tests", command("npm", "test", cwd=w)), ("Web: build", command("npm", "run", "build", cwd=w)),
                ("Every page, on a computer and a phone", command(py, "scripts/demo.py", "--check"))]
    if online:
        out += [("Python packages without known holes", python_packages), ("Web packages without known holes", command("pnpm", "audit", "--audit-level", "high", cwd=w))]
    return out


def main(args: list[str]) -> int:
    bad = 0
    for name, job in jobs("--fast" in args, "--no-web" not in args, "--offline" not in args):
        t = time.time()
        try:
            wrong = job()
        except Exception as e:  # noqa: BLE001 - a check that cannot run has not passed
            wrong = [f"could not run: {type(e).__name__}: {e}"]
        print(f"{'BAD ' if wrong else 'ok  '} {name} ({time.time() - t:.0f} s)", flush=True)
        for x in wrong:
            print(f"       {x}")
        bad += bool(wrong)
    print("Everything is right." if not bad else f"{bad} check(s) did not pass.")
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
