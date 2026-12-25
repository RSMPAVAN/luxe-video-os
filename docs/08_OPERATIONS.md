# Running LUXE every day

Commands start in the project folder. All of them are free.

| I want to | Command |
| --- | --- |
| see if all is well | the System page, or `.venv/bin/python scripts/monitor.py` |
| check everything before a release | `.venv/bin/python scripts/check_all.py` (`--fast`, `--no-web`, `--offline`) |
| check only the rules | `.venv/bin/python scripts/evals.py` |
| try something without risk | `.venv/bin/python scripts/staging.py`, then open http://127.0.0.1:8898 |
| make and use a new version | `.venv/bin/python scripts/release.py` |
| go back to the version before | `.venv/bin/python scripts/rollback.py` (`--list` shows all) |
| prove that the backup works | `.venv/bin/python scripts/restore.py --test` |
| bring a backup back | close the app, then `scripts/restore.py --live --yes-replace-my-studio` |

## Where things are
- `data/logs/luxe.jsonl`: the log, one JSON line for each thing. Nine files of 5 MB at most. Keys, addresses, phone numbers and the name of the Mac user are taken out before writing.
- `../backups`: one file a day, the last 14. A second place: `backup_second_folder` in `config/limits.yaml`. A backup holds the database, all scripts and the settings. **The films are not in it**: they are only in `data/films` and `data/release`.
- `../releases`: one folder for each version, `current` points to the one in use, `previous` to the one before. Versions share one `data` folder and one `.env`.
- `../staging`: only while a test copy is open.

## Numbers you can change: config/limits.yaml
Money (`film_limit_usd`, `day_limit_usd`, `month_limit_usd`), alerts, requests in a minute, sizes. The money limits are rules in the database and are checked before each paid call. A change counts after a restart. The film limit was written into the database when it was made and does not follow the file.

## What happens when
- **Claude is at its limit:** the step goes back in the queue and starts again two minutes after the reset. No account is switched, nothing is bought.
- **Claude is down, slow or signed out:** the step keeps its tries. A small question goes out after 1, 2, 5, 15 and then every 30 minutes. When it is answered, the work goes on. Only a step that took too long counts a try, because the task itself may be too big.
- **A task is too long:** `claude.fit()` shortens history first (the oldest first), then outside material, then notes. Never the rules, the script or the owner's comments. What still does not fit is refused with a sentence.
- **A wing breaks:** the fault is kept once with a count, the other wings go on.
- **A release fails:** the app goes back to the version before by itself.

## Releases
Only saved (committed) code becomes a version. It is tried on a copy of the data before the switch, and again after it. After the first release the app always starts the version in `../releases/current`, also from the work copy. To run the work copy: `LUXE_WORK_COPY=1 .venv/bin/python -m luxe.server`. Changes to the database may only add tables and columns, so that an older version still opens it.

## Text from strangers
News, web pages, uploads and comments go to an agent only through `luxe.ops.untrusted.wrap()`, and an answer that may hold links passes `untrusted.guard()`. An agent has either the web or files, never both, and never a command line. The owner's yes is a rule in the database, so no text can give it.

## Later, on a server
`LUXE_MODE=online` with `LUXE_OWNER`, `LUXE_IAP_AUDIENCE` and `LUXE_HOST` lets in only requests signed by Google's Identity-Aware Proxy for that one address. It needs the package `cryptography`, which is not installed, and the app refuses to start without it. `GET /healthz` is the only open address. Behind the proxy the app listens where `LUXE_BIND` says. This was tested with made-up signatures, never behind a real Google proxy.
