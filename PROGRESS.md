# Progress

Read this first if a session was lost. Then continue from "Doing now".

**Done**
- Design files updated with the owner's final decisions
- Core: rules inside the database, approvals, versions, comments, budget, release folder, bulletins that expire
- Claude limits: saved steps, 5-hour and weekly waits, order after a reset, usage per item. Limits were simulated; a real one has not been met yet
- Real run with a hard kill in the middle: the film finished, no finished step was repeated
- Server on 127.0.0.1:8899, calendar upload and planner, daily backup, start at login (`scripts/start_at_login.py`, `--remove` to undo)
- All eight screens of the website, running on the real server
- Writing room (`luxe/story.py`): research with web sources, ideas, script, check, for explainers, farm house, POTTA MAN and movie reviews. After the owner's yes, `luxe/production.py` makes the film

**The owner's first films** (`scripts/launch_week.py`): 25 Dec Lord Shiva, 26 Dec Indian Railways, 27 Dec farm house, 28 Dec POTTA MAN on marriage pressure, 29 Dec Dada review. Scripts are being written

- News Desk N1: safe stories only, no approval, ready posts go to `data/release/`. Live in the app. Posting itself is not connected
- Approval by email (`luxe/mailbox.py`), waiting for the owner to run `Connect email.command`
- Kohinoor series (10 episodes), calendar to 3 January; Trend Scout with three more series from 4 January
- Claude's 5-hour limit was met for real on 24 December: paused, showed the reset time, continued by itself

- Production (`luxe/production.py`): plan, voices, characters, shots, movement, edit, checks. Tested with stand-ins; a real trial scene is running
- Movement: Wan 2.2 on Colab works (24 December, A100: 165 s per 5 s clip at 480x832, 9.6 units an hour, about 11 units per film expected). 720p does not fit on a 40 GB card
- POTTA MAN in 3D, front view (`data/characters/potta_man/3d_front.png`). Website as a journey

**Doing now (25 December, evening)**
- The whole system of `docs/00_BIBLE.md` was built side by side: `luxe/wings/`, `luxe/ops/`, all pages in `web/src/wings/`. Contracts in `docs/api/`
- Owner's rules of today: every explainer topic is 3 linked episodes, nothing may look like a dummy, control room with graphics cards
- `scripts/demo.py --check` opens every page with invented examples; `scripts/staging.py` runs a copy of the real data
- Colab ON HOLD until the owner fixed the payment. The app is OFF until he says so. Nothing is posted or pushed
- Not built: people who speak on the screen (Nithya, anchor, guests). Those films stop with a plain message

**Next**
- First real script: ₹1 sachet, episode 1, for the owner's yes
- Back up, then `scripts/new_plan.py` and `scripts/import_characters.py` on the real data (both can be undone or only add)
- Pillow and pytest have known holes: upgrade and run all tests

**Blocked, needs the owner**
- Email: app password through `Connect email.command`
- Accounts for posting: YouTube, Instagram (`news/POSTING.md`)
- Names of the four animals and the movie reviewer
- Choice of 3D look and of voices, when the samples are ready

**Decided on 24 December**
- Whole system first, then one test film. Explainers are character journeys. The anchor is an invented character. The repository is public
