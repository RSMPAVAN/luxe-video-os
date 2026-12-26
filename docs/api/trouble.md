# When a film stands still

Code: `luxe/trouble.py` (the three kinds), `luxe/runner.py` `_wrong` (the one place that decides), `luxe/core.py` `try_again`.

Every film in the lists and in `GET /api/films/{id}` (there in `item`) has `trouble`. It is `null` while the film works or waits for the owner's yes.
```json
"trouble": {"class": "fix", "stopped": true, "step": "looks", "reason": "3 different tries did not work. No good picture of Malli: the plait is loose",
            "question": "Shall the crew try new ways? Press Try again.", "can_try_again": true, "next_try_at": null, "waiting_since": null, "told": false}
```
| field | meaning |
|---|---|
| `class` | `wait`: it passes by itself. `fix`: three different tries did not work. `owner`: only the owner can go on |
| `stopped` | `false` for `wait`: the film is still in work, status `writing` or `producing`. `true`: status `blocked` |
| `reason` | what is wrong, in one or two plain sentences. Show it as it is |
| `question` | what the owner should do, or empty. Show it as it is |
| `can_try_again` | show the button Try again only if this is `true` |
| `next_try_at` | Unix seconds, only for `wait`. The time may be in the past when the Mac slept or another film works first: then show "soon" |
| `waiting_since`, `told` | only for `wait`. `told` is `true` after 12 hours: show it like something that needs a look. The studio goes on asking |
| `step` | name of the step, or `null` |

## POST /api/films/{id}/try_again
No body. Answers with the film like `GET /api/films/{id}` gives in `item`. If it is not possible: `400 {"detail": "one plain sentence"}`.
Only the step that failed starts again, and it does not repeat an old try. Approvals, the cost limit and the Colab units of the film stay as they are.
A finished film that failed "properly animated" or "every picture is wide" is made again from that step.

## A script that is too long for its voices
There is no button for this one. The film goes back to the writing room by itself (`status` `writing`, step `shorten`) and then waits as `script_wait` with a new script version.
`change_plan` of that version says how long it was and which lines are shorter. The version he approved before is kept. Nothing more is made before he approves the new one.
`POST /api/films/{id}/lines` refuses words that the voices cannot say in time, with `400` and the number of words that fit.
