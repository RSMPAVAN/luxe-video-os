# Approvals

One list of everything that waits for the owner. Refusals are status 400 with `{"detail": "one plain sentence"}`. Show the sentence as it is. Times (`since`, `at`, `posted_at`) are Unix seconds, dates are `YYYY-MM-DD`, some with ` HH:MM`. File paths open under `/files/<path>`. In the examples long lists are cut to two entries, and `"..."` stands for more.

`journey` is the same everywhere: `sentence` (where it stands), `needs` (what the owner does now, empty if nothing), `then` (what comes next and when), `stages` with state `done`, `now`, `queued`, `next`, `waiting`, `ready`, `blocked`, `later`, `skipped` or `ended`.

## GET /api/approvals
```json
{
 "what": "Everything that waits for you.",
 "count": 1,
 "sentence": "1 to decide, 0 other things.",
 "actions": {
  "approve": "Approve",
  "reject": "Reject with a comment. Only that part is changed and sent back.",
  "edit": "Edit it yourself. Your version is used as it is.",
  "stop": "Stop this film for good. Nothing more is made. The files are kept."
 },
 "films": [
  {
   "film_id": 2,
   "version_id": 3,
   "version": 1,
   "kind": "script",
   "title": "Rain in Hyderabad",
   "show": "grey",
   "show_name": "Explainers",
   "language": "te",
   "sample": false,
   "what": "Script",
   "why_it_waits": "Nothing is filmed before you approve the script.",
   "yes_starts": "The film is made: voices, pictures, movement, edit. You see it again before it goes out.",
   "due": "2026-12-30",
   "since": 1798199967.5267808,
   "changed": "",
   "look_first": [],
   "blocked_by": "",
   "can_edit": true,
   "actions": [
    "approve",
    "reject"
   ],
   "video": null,
   "editions": {},
   "cover": null,
   "journey": {
    "here": "yes_script",
    "sentence": "Waiting for you: read the script.",
    "needs": "Read the script and answer.",
    "then": "After your yes the film is made. It is planned for 2026-12-30.",
    "stages": [
     {
      "id": "idea",
      "name": "Idea",
      "state": "done"
     },
     "..."
    ]
   },
   "link": "#/film/2"
  }
 ],
 "other": []
}
```

- `look_first`: things to read before a yes, for example words he asked never to say. May be empty.
- `second_look`, `release_at`: only for movie reviews. `second_look` is `{"at", "same", "level", "level_name", "sentence"}` or `null`; when `same` is false its sentence is also in `look_first`. `release_at` is the hour it should go out, in Unix seconds, or `null`.
- `blocked_by`: why a yes is not possible yet, for example a guest without permission. Then `approve` is not in `actions`. Show the reason in place of the button.
- `actions`: any of `approve`, `reject`, `edit`, `stop`. (The example is cut to two.)
- `kind`: `script`, `final` or `idea`. `video` and `editions` are filled for a finished film.
- `other`: things that are not films: `{"wing": "rerelease", "title": "…", "what": "Ready. Post it by hand, then press Posted.", "link": "#/releases", "since": 1798199967.5, "due": "2027-01-04"}`. `link` can be empty, `due` can be missing.

## GET /api/approvals/<film id>
The same entry with everything needed to decide.
```json
{
 "film_id": 2,
 "version_id": 3,
 "version": 1,
 "kind": "script",
 "title": "Rain in Hyderabad",
 "show": "grey",
 "show_name": "Explainers",
 "language": "te",
 "sample": false,
 "what": "Script",
 "why_it_waits": "Nothing is filmed before you approve the script.",
 "yes_starts": "The film is made: voices, pictures, movement, edit. You see it again before it goes out.",
 "due": "2026-12-30",
 "since": 1798199967.5267808,
 "changed": "",
 "look_first": [],
 "blocked_by": "",
 "can_edit": true,
 "actions": [
  "approve",
  "reject"
 ],
 "video": null,
 "editions": {},
 "cover": null,
 "journey": "see above",
 "link": "#/film/2",
 "action_help": {
  "approve": "Approve",
  "reject": "Reject with a comment. Only that part is changed and sent back.",
  "edit": "Edit it yourself. Your version is used as it is.",
  "stop": "Stop this film for good. Nothing more is made. The files are kept."
 },
 "script": {
  "title": "Kukka",
  "lines": [
   {
    "id": 1,
    "te": "Rendu rupayala sachet lo shampoo enduku vastundi?",
    "te_script": "రెండు రూపాయల సాచెట్‌లో షాంపూ ఎందుకు వస్తుంది?",
    "en": "Why does shampoo come in a two rupee sachet?",
    "factual": false,
    "sources": []
   },
   {
    "id": 2,
    "te": "Oka bottle konali ante chala mandiki kashtam",
    "te_script": "ఒక బాటిల్ కొనాలంటే చాలా మందికి కష్టం",
    "en": "Buying a whole bottle is hard for many people",
    "factual": false,
    "sources": []
   }
  ],
  "sources": [],
  "hooks": [
   {
    "te": "Rendu rupayala sachet lo shampoo enduku vastundi?",
    "te_script": "రెండు రూపాయల సాచెట్‌లో షాంపూ ఎందుకు వస్తుంది?",
    "en": "Why does shampoo come in a two rupee sachet?",
    "why": "It asks about something at home."
   },
   {
    "te": "Shop lo adi danda laga vellaadutundi",
    "te_script": "షాప్‌లో అది దండలా వేలాడుతుంది",
    "en": "In the shop it hangs like a garland",
    "why": "It asks about something at home."
   }
  ],
  "best_hook": 0
 },
 "script_version_id": 3,
 "details": {},
 "checks": [],
 "timeline": [],
 "versions": [
  {
   "id": 3,
   "kind": "script",
   "number": 1,
   "path": "films/2/script_v1.json",
   "change_plan": "",
   "made_at": 1798199967.526465,
   "decisions": [],
   "comments": []
  }
 ]
}
```

`checks` and `timeline` are filled for a finished film. `versions` holds every version with its decisions (`decision`, `words`, `at`, `decided_by`) and comments (`t`, `text`, `status`). `decided_by` is `owner`, `checks` (news) or `time rule` (a bulletin). 400 if it is not waiting any more.

## POST /api/approvals/<film id>
| Answer | Request |
| --- | --- |
| Approve | `{"action": "approve", "version_id": 3}` |
| Reject with a comment | `{"action": "reject", "version_id": 3, "comments": [{"line": 2, "text": "make it funnier", "part": "words"}, {"t": 12.5, "text": "too dark", "part": "picture"}]}` |
| Edit | `{"action": "edit", "version_id": 3, "lines": [{"id": 2, "te": "…", "te_script": "…", "en": "…", "camera": "close"}]}` |
| Stop for good | `{"action": "stop", "version_id": 3, "confirm": true}` |

- Reject without a comment is refused. `part: "words"` on a finished film sends it back to the script, which then needs a new yes. Without it only the shot at `t` is made again.
- Edit: only the changed fields. Allowed: `te`, `te_script`, `en`, `speaker`, `picture`, `feeling`, `action`, `sound`, `camera`, `scene`. If `te` changes, `te_script` must come too, because the voice reads it. For a finished film use `script_version_id` as `version_id`. Changed words are compared with their sources first; a line with no source is put back, and the change note says so. After an edit he still presses Approve.
- Stop for good must look different from Reject and needs a second click (`confirm`).

Answer:
```json
{
 "said": "Sent back. Only what you wrote about is changed, and it comes back to you.",
 "status": "writing",
 "journey": "see above"
}
```

## States
| Status | Sentence |
| --- | --- |
| `script_wait` | Waiting for you: read the script. |
| `final_wait` | Waiting for you: watch the film. A bulletin goes on at its time without an answer, if the anchor and copyright checks passed. |

The older address `POST /api/films/<id>/decision` still works with `approve`, `rework` and `reject` (reject there means stop for good).

## What the owner decides
Approve, reject with a comment, edit, or stop for good.

## By email (built, not connected)
At 9:00 one mail holds both daily screenplays. He answers `1 yes` and `2 the ending is weak`, each with its number. A late screenplay is waited for until 9:30, then it comes in its own mail. A single `no` changes nothing and asks what should change; `stop` ends the film.
