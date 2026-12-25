# Shows, memory and the daily plan

Code: `luxe/wings/daily.py`, `luxe/wings/memory.py`. All dates are India time, `YYYY-MM-DD`. Errors come as `400 {"detail": "one plain sentence"}`.
What the owner decides here: nothing on these addresses themselves. Every yes, comment and rejection is given on the film (`link`). The one button here is Undo for the plan.

## GET /api/rooms
The three shows at a glance. No request body.
```json
{"plan": {"running": true, "first_day": "2026-12-29", "on_hold": {"films": 10, "days": 47}, "can_undo": true, "sentence": "The daily plan starts on 2026-12-29."},
 "rooms": [{"show": "animals", "name": "Animal stories", "what": "A new one-minute story every day about a dog, a cat, a cow and a buffalo in one house.",
   "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], "ready_at": "09:00", "next": {"...": "an episode, see below"},
   "needed": [{"episode": 1, "title": "The dung incident", "what": "Read the screenplay, then approve it, comment on it or reject it.", "link": "#/film/48"}],
   "then": "The next screenplays are written while these wait for you.",
   "progress": {"by": "type", "target": 300, "made": 0, "in_work": 1, "planned": 3, "groups": [{"name": "Daily chaos", "target": 90, "made": 0, "in_work": 0, "planned": 1}]}}],
 "festivals": [{"date": "2027-01-14", "name": "Bhogi", "faith": "Hindu", "moon": false, "festival_story": true, "note": "", "sentence": "Bhogi is on 2027-01-14."}]}
```
- `made`: you approved the finished film. `in_work`: from writing to waiting for the film's yes. `planned`: has a date, not begun. Rejected and held ones do not count.
- `target` is `null` for explainers: they have equal shares by area and no fixed number.
- `next` is `null` when nothing is planned.

## GET /api/rooms/{show}?q=
`show`: `animals`, `potta_man`, `explainers`. `q` searches all words of the used stories. Everything above for one show, and:
- `stories`: all episodes, the newest number first. `stories_total`: how many there are without the search.
- `festivals`: for `animals`, the next six. Empty for the others.
- `formats`: only for `explainers`: `[{"id": "before_after", "name": "Before and after", "shape": "...", "needs": ""}]`

An episode:
```json
{"episode": 2, "date": "2027-01-02", "title": "How the ₹1 sachet changed what India buys", "type": "", "area": "Economics", "lead": "₹1 sachet", "place": "", "problem": "", "twist": "", "ending": "", "punchline": "",
 "festival": "", "topic": "How the ₹1 sachet changed what India buys", "part": 2, "parts": 3, "format": "Before and after", "film_id": null, "state": "planned",
 "sentence": "Planned for 2027-01-02. The writing starts by itself.", "needed": "", "link": "",
 "steps": [{"id": "planned", "name": "Planned", "state": "done"}, {"id": "written", "name": "Screenplay written", "state": "next"}, {"id": "yes_script", "name": "Your yes to the screenplay", "state": "next"},
           {"id": "made", "name": "Film made", "state": "next"}, {"id": "yes_final", "name": "Your yes to the film", "state": "next"}, {"id": "posted", "name": "Posted", "state": "next"}]}
```
`topic`, `part` and `parts` exist only for explainers. Show the three episodes of a topic together.

| state | sentence |
| --- | --- |
| `named` | You named this story. It has no date yet. (Explainers: Episode of a topic that comes later. It has no date yet.) |
| `planned` | Planned for {date}. The writing starts by itself. |
| `writing` | The crew is writing the screenplay. |
| `script_wait` | The screenplay is ready and waits for you. |
| `producing` | You approved the screenplay. The film is being made. |
| `final_wait` | The film is ready and waits for you. |
| `ready` | Ready in the release folder. It is not posted: no account is connected yet. |
| `posted` | Posted. |
| `blocked` | Stopped. {why} |
| `rejected` | You rejected this story. It stays in the memory and does not count. |
| `on_hold` | On hold. |

## GET /api/week
```json
{"week": [{"when": "Daily 9 am", "what": "Animal story and Potta Man screenplays arrive in one message"}], "festivals": [], "plan": {}}
```
`festivals` has all of them until the end of 2027. `moon: true` means that the date can move by a day; the sentence says so.

## GET /api/morning?day=
What goes into the 9 am message. Without `day`: today.
```json
{"date": "2026-12-29", "at": "09:00", "subject": "Screenplays for today: Animal stories 1 and Potta Man 1", "complete": true, "missing": [],
 "ready": [{"show": "animals", "show_name": "Animal stories", "film_id": 48, "version_id": 90, "episode": 1, "title": "The dung incident", "kind": "Fights and teasing", "lead": "Cat", "festival": "",
            "needs_yes": true, "status": "script_wait", "link": "#/film/48", "script": {"...": "the whole screenplay"}}]}
```
`missing`: `[{"show": "potta_man", "show_name": "Potta Man", "film_id": 49, "episode": 1, "why": "It is still being written."}]`

## POST /api/plan/undo
No body. Brings the old plan back as it was. New films already begun stay. Ask before calling it.
```json
{"films_back": 10, "rows_back": 47, "new_days_set_aside": 5}
```
Refusal: "The daily plan is not running, so there is nothing to undo."
Starting the plan is a command, not a button: `scripts/new_plan.py 2026-12-29`.

## In the script file
Besides `docs/06_WINGS.md`: `episode`, `characters`, `next_hook`, `story.punchline`, `story.format`, and for explainers `topic`, `part`, `parts`.
