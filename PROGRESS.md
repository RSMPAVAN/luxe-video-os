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

**Doing now**
- Trial scene of the four animals: all 12 pictures done, whole edit works (24 s, camera moves only, `python scripts/trial.py camera`). Real movement still to do: `python scripts/trial.py`
- Colab ON HOLD: no card was free 07:55 to 10:38, and the balance went from 597.61 (07:33) to exactly 200.00 (10:42) without any machine of ours (all 144 requests refused, 503). The owner checks the account first
- Subtitles can cover the mouth in close-ups, and the last words of a line can stay on screen into the next shot: to fix
- News format of 25 December: own look approved, one package per story in Telugu, Hindi and English (wide, tall, text to paste). Built and tested on 3 real stories on a copy of the database. Samples in `LUXE Pictures/4 News posts/three languages (samples)` wait for the owner's review. Not posted, app off
- Gemini voices approved by the owner on 25 December. Not connected yet: he will give rules for them first
- Voices: Svara refused too (24 December): sounds like AI, "కదా" said with a hard sound. New strict letter check in `data/voicetest3/ear.py`. One voice per character, best of up to 6 tries, in `LUXE Pictures/9 Character voices`, waiting for the owner. Better way: Gemini TTS with the owner's own free key, `Connect voice.command` makes all 8 characters
- News pictures: new look, 16:9, one free Wikimedia photo (`news/photo.py`), small letters. Samples in `LUXE Pictures/4 News posts/new style`, waiting for his yes
- After the voices: the owner assigns the kinds of work, then the plan is updated. 16 reference videos were studied: explainers go problem, "కానీ", "అందుకే మీరు"; animal stories have almost no talking

**Next**
- Put the chosen voices into `packs/*/look.yaml`
- News bulletin video (N2)

**Blocked, needs the owner**
- Email: app password through `Connect email.command`
- Accounts for posting: YouTube, Instagram (`news/POSTING.md`)
- Names of the four animals and the movie reviewer
- Choice of 3D look and of voices, when the samples are ready

**Decided on 24 December**
- Whole system first, then one test film. Explainers are character journeys. The anchor is an invented character. The repository is public
