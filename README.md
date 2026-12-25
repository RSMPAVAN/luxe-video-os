# LUXE Video OS

A private studio in a web page. It finds topics, writes scripts in Telugu and English, makes short films and gets them ready to post. It runs on one Mac, for one owner. Nothing is made without his yes to the script, and no film goes out without his yes to the film. News has its own checks instead.

It does not post anything. It puts finished files and texts in a folder, and you post them by hand.

## Start and stop
- **Start:** open Terminal in this folder and run `.venv/bin/python -m luxe.server`. Then open http://127.0.0.1:8899. Only this Mac can open it.
- **Start by itself at login:** `.venv/bin/python scripts/start_at_login.py`. Take it away with `--remove`.
- **Stop:** press Ctrl+C in that window. Work that was going on continues at the next start.

## First time
You need macOS, Python 3.11, Node 22 with pnpm, ffmpeg, and Claude Code signed in with your own plan.
```
python3.11 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
cd web && pnpm install && pnpm build
```
Keys, if you use any, are only in the file `.env`. It never leaves the Mac.

## Where things are
| Folder | What |
| --- | --- |
| `luxe/` | the program. `core.py` has the rules, `runner.py` does the work, `wings/` has the shows and pages |
| `luxe/ops/` | logs, alerts, limits, access and checks |
| `news/` | the news desk |
| `engines/` | voices, pictures, movement and music |
| `packs/` | the rules of each show, in plain words |
| `config/` | limits, prices, calendar, spelling |
| `web/` | the pages |
| `data/` | your films and the database. Not in this repository |
| `docs/` | start with `00_BIBLE.md`, daily work is in `08_OPERATIONS.md` |

## When something breaks
1. Open the System page. It says what is wrong and what you can do.
2. The page does not open? Start the app again.
3. It broke after a new version? `.venv/bin/python scripts/rollback.py`
4. Claude is signed out? Open Terminal, type `claude`, press Return and sign in. The work goes on by itself.
5. Data is lost? Close the app and follow "bring a backup back" in `docs/08_OPERATIONS.md`. Your present data is moved aside, not deleted.
6. Still broken? Open Claude Code in this folder, tell it what you see, and point it to `data/logs/luxe.jsonl`.

## Before you change something
Run `.venv/bin/python scripts/check_all.py`. To try things on a copy of your data: `.venv/bin/python scripts/staging.py`.
