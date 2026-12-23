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

**Doing now, four processes side by side**
- `engines/story3d/`, `kit/`: look test in Blender and three.js, then the POTTA MAN model
- `engines/voice/`, `engines/music/`, `engines/talking/`: voices, sound, subtitles, anchor lips
- `news/`: feeds, grouping, checking, picture posts
- `engines/reference/`: finds real portraits with free licences for history films; next, a 3D character made from them on this Mac
- Farm house show (cow, buffalo, dog, cat): rules written, calendar allows it daily next to another film; models and voices in progress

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
