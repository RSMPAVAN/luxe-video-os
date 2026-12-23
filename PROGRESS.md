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

**Doing now**
- Pictures: FLUX.2 klein 4B on this Mac keeps the owner's dog correct in a new scene (`data/looktest/dog/door.png`, under 2 minutes, free). Next: same look across shots, several animals together, then movement. This replaces modelling characters by hand
- `engines/voice/`, `engines/music/`, `engines/talking/`: voices, sound, subtitles, anchor lips
- `news/`: being finished. The live app logged "cannot import name desk from news": check it when that work ends
- `engines/reference/`: real portraits with free licences, slowed down because Wikimedia limited us. Not verified yet
- Scripts for the five films, one after another

**Next**
- Join the parts: explainer show (M4), then POTTA MAN (M5), bulletin video (N2)
- Agent files written from research, Director and Dialogue Writer first

**Blocked, needs the owner**
- Sign in to Colab (tool installed: `~/.local/bin/colab`)
- POTTA MAN: which of two designs, and his age
- Names of the four animals and the movie reviewer
- Choice of 3D look and of voices, when the samples are ready

**Decided on 24 December**
- Whole system first, then one test film. Explainers are character journeys. The anchor is an invented character. The repository is public
