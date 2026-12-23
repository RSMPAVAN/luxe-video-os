# Progress

Read this first if a session was lost. Then continue from "Doing now".

**Done**
- Design files updated with the owner's final decisions
- Core: rules inside the database, approvals, versions, comments, budget, release folder, bulletins that expire
- Claude limits: saved steps, 5-hour and weekly waits, order after a reset, usage per item. Limits were simulated; a real one has not been met yet
- Real run with a hard kill in the middle: the film finished, no finished step was repeated
- Server on 127.0.0.1:8899, calendar upload and planner, daily backup, start at login (`scripts/start_at_login.py`, `--remove` to undo)
- All eight screens of the website, running on the real server
- Writing room (`luxe/story.py`): research with web sources, ideas, script, check, for explainers, farm house, POTTA MAN and movie reviews. An approved script then waits: pictures are not joined yet

**The owner's first films** (`scripts/launch_week.py`): 25 Dec Lord Shiva, 26 Dec Indian Railways, 27 Dec farm house, 28 Dec POTTA MAN on marriage pressure, 29 Dec Dada review. Scripts are being written

- News Desk N1: safe stories only, no approval, ready posts go to `data/release/`. Live in the app. Posting itself is not connected
- Approval by email (`luxe/mailbox.py`), waiting for the owner to run `Connect email.command`
- Kohinoor series (10 episodes), calendar to 3 January; Trend Scout with three more series from 4 January
- Claude's 5-hour limit was met for real on 24 December: paused, showed the reset time, continued by itself

**Doing now**
- Pictures: FLUX.2 klein 4B on this Mac, references kept across shots, automatic gate for wrong ears, tails, colours (`engines/story3d/pictures.py`)
- Movement: Wan 2.2 on Colab (`engines/motion/`), hard stop at 15 units per test. No A100 was free on 24 December at 02:30, a loop keeps asking
- Website redesign: each film as a journey through its stages
- Voices: owner to choose

**Next**
- Join the parts: explainer show (M4), then POTTA MAN (M5), bulletin video (N2)
- Agent files written from research, Director and Dialogue Writer first

**Blocked, needs the owner**
- Email: app password through `Connect email.command`
- Accounts for posting: YouTube, Instagram (`news/POSTING.md`)
- Names of the four animals and the movie reviewer
- Choice of 3D look and of voices, when the samples are ready

**Decided on 24 December**
- Whole system first, then one test film. Explainers are character journeys. The anchor is an invented character. The repository is public
