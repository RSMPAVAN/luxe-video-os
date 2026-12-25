"""Goes back to the version before: .venv/bin/python scripts/rollback.py [name of a version]. --list shows them all. The data stays as it is."""
import sys

import release


def main() -> int:
    have = sorted((p for p in release.HOME.glob("*") if p.is_dir() and not p.is_symlink() and (p / "VERSION").is_file()), reverse=True)
    now, before = release.current(), release.current(name="previous")
    if "--list" in sys.argv:
        for p in have:
            print(p.name, "(in use)" if p.resolve() == now else "(the one before)" if p.resolve() == before else "")
        return 0
    want = next((p for p in have if p.name == sys.argv[1]), None) if len(sys.argv) > 1 else before
    if not want:
        print("There is no such version." if len(sys.argv) > 1 else "There is no version before this one.")
        return 1
    return 0 if release.go_live(want) else 1


if __name__ == "__main__":
    sys.exit(main())
