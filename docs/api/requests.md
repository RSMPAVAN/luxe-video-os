# Request details

Every film has details. They can change at any time, and the work starts again only from the first step the change touches. Refusals are status 400 with `{"detail": "one plain sentence"}`. Show the sentence as it is. Times (`since`, `at`, `posted_at`) are Unix seconds, dates are `YYYY-MM-DD`, some with ` HH:MM`. File paths open under `/files/<path>`. In the examples long lists are cut to two entries, and `"..."` stands for more.

`journey` is the same everywhere: `sentence` (where it stands), `needs` (what the owner does now, empty if nothing), `then` (what comes next and when), `stages` with state `done`, `now`, `queued`, `next`, `waiting`, `ready`, `blocked`, `later`, `skipped` or `ended`.

## GET /api/request/<film id>
```json
{
 "what": "The details of this film. Change them at any time; the work starts again only from the step a change touches.",
 "film": {
  "id": 2,
  "title": "Rain in Hyderabad",
  "show": "grey",
  "status": "script_wait",
  "due": "2026-12-30",
  "kind": "film"
 },
 "journey": "see above",
 "can_change": true,
 "why_not": "",
 "fields": [
  {
   "id": "title",
   "name": "Title",
   "value": "Rain in Hyderabad",
   "touches": "names",
   "help": "Only the name changes.",
   "list": false
  },
  {
   "id": "date",
   "name": "Date",
   "value": "2026-12-30",
   "touches": "calendar",
   "help": "Only the calendar changes.",
   "list": false
  }
 ],
 "usual_length": "30 to 60 seconds",
 "shows": [
  {
   "id": "grey",
   "name": "Explainers"
  }
 ],
 "history": [],
 "versions": [
  {
   "id": 3,
   "kind": "script",
   "number": 1,
   "path": "films/2/script_v1.json",
   "change_plan": "",
   "made_at": 1798199967.526465
  }
 ]
}
```

`fields` always has all eleven: `title`, `date`, `picture_notes`, `language`, `length`, `mood`, `notes`, `must_say`, `never_say`, `topic`, `show`. `touches` is the first step it restarts; `list` means one entry per line.
If `can_change` is false, show `why_not` and no form. `history` entries: `{"at": 1798199967.5, "restarted_from": "script", "changed": ["mood"]}`.

## POST /api/request/<film id>/check
Says beforehand what will be done again. Changes nothing. Send only the changed fields: `{"details": {"mood": "funny"}}`. List fields take a list, or one text with a line for each entry.
```json
{
 "changed": [
  {
   "id": "mood",
   "name": "Mood",
   "before": "",
   "after": "funny",
   "touches": "script"
  }
 ],
 "restarts_from": "script",
 "again": [
  "writing the script"
 ],
 "needs_script_approval": true,
 "needs_film_approval": true,
 "versions_kept": 1,
 "sentence": "The script is written again. The research is kept. You approve the new script before anything is filmed."
}
```

## POST /api/request/<film id>
`{"details": {"mood": "funny"}, "confirm": "script"}`. `confirm` is the `restarts_from` he saw; it is not needed when that was `none`. If the film moved on in between, the answer is 400 with the new sentence: call check again. The answer has the same shape as check.

## restarts_from
| Value | Sentence |
| --- | --- |
| `none` | Nothing has to be made again. |
| `voice` | The voices, subtitles and edit are made again. |
| `pictures` | The pictures are planned again. Every shot that does not change is used again. |
| `script` | The script is written again. The research is kept. A new script yes is needed. |
| `research` | The work starts again from the research. A new script yes is needed. |

## Closed films
An explainer is one of three linked parts: its topic cannot change alone, and its date must stay between its neighbours. Posted, stopped and expired films, news, and other language versions cannot change. Films are in Telugu only for now. Films of numbered shows, movies, The Encounter and brands cannot move to another show.

## What the owner decides
The new details, and yes to what will be made again.
