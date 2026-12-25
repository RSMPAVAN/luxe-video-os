# The page of the system

What it is: one place that says whether the studio works, what it costs, how good the work is and what is slow. The owner decides nothing here that touches a film. He can start the free checks, and he reads what to do when something is wrong. Times are Unix seconds. An unknown value is `null`: show "not known", never 0.

## GET /api/system?days=7
`days` is 1 to 90 and counts for the costs, speeds and faults.

```json
{"state": "watch", "sentence": "$8.10 of $10.00 is spent today.", "since": 1798195200.0, "version": "2026-12-25_210000_44e5a99", "mode": "local",
 "alerts": [{"id": 4, "level": "watch", "what": "$8.10 of $10.00 is spent today.", "do": "Paid work stops at the limit. Free work goes on.", "since": 1798200000.0}],
 "claude": {"paused": false, "kind": null, "sentence": "", "next_try": null},
 "jobs": [{"name": "News collection", "ok": true, "last": 1798200100.0, "next": 1798200120.0, "note": ""}],
 "queue": {"agent": 2, "work": 1, "waiting": 3, "failed": 0},
 "cost": {"today": 8.1, "month": 21.4, "day_cap": 10.0, "month_cap": 60.0, "film_cap": 5.0,
  "days": [{"day": "2026-12-25", "usd": 8.1, "tokens": 812000}],
  "by_show": [{"show": "Animal Stories", "usd": 8.1, "tokens": 640000, "films": 3}],
  "services": [{"name": "Claude plan", "used": 36.0, "limit": 100, "unit": "percent of 5 hours", "note": "Seen 25 Dec 17:10."},
   {"name": "Colab", "used": 12.5, "limit": null, "unit": "units this month", "note": "At most this much, from our own log. What is left is shown only by Google."}],
  "dear": [{"film_id": 12, "title": "The missing milk", "usd": 4.2, "tokens": 310000, "seconds": 5400.0}]},
 "gpu": {"mac": {"name": "Apple M5", "busy": 82, "memory_gb": 2.2, "of_gb": 16, "mac_memory_free": 27},
  "colab": {"state": "working", "sentence": "3 of 12 shots are made.", "machine": "A100", "job": "film12", "since": 1798199000.0, "made": 3, "total": 12, "units_now": 2.1, "units_most": 25, "limit_film": 25,
   "runs": [{"at": 1798190000.0, "job": "film11", "machine": "A100", "units": 9.6, "ended": "done", "given_back": true}]}},
 "quality": {"ran": 1798190000.0, "running": false, "passed": 82, "total": 82,
  "groups": [{"name": "Telugu", "passed": 10, "total": 10, "note": "", "wrong": []}],
  "history": [{"at": 1798190000.0, "passed": 82, "total": 82}],
  "owner": {"approved_first_time": 4, "decided": 6, "sent_back": 2, "reasons": [{"text": "Too long", "n": 2}]}},
 "speed": [{"name": "Step: script", "n": 6, "p50": 92.0, "p95": 160.0, "errors": 1}, {"name": "GET /api/films/{id}", "n": 210, "p50": 0.012, "p95": 0.05, "errors": 0}],
 "faults": [{"id": 1, "where": "Movies", "what": "RuntimeError: no picture", "n": 3, "first": 1798100000.0, "last": 1798190000.0, "film_id": null}],
 "health": [{"name": "Free disk space", "ok": true, "value": "210 GB", "help": ""}],
 "backup": {"last": 1798140000.0, "copies": 2, "restore_tested": 1798150000.0}}
```

| Field | Meaning |
| --- | --- |
| `state` | `good`: everything works. `watch`: it works, look at it when you have time. `problem`: something does not work, the alert says what to do. |
| `sentence` | the most important thing, ready to show |
| `version` | name of the release, or "work copy" when no release was made |
| `mode` | `local`, `online`, or `test copy` |
| `jobs[].ok` | `true` the last run was good, `false` it failed and `note` says why, `null` it has not run yet |
| `jobs[].next` | about when it runs again, `null` if it only runs when there is work, or while the app has no background work |
| `gpu.mac` | `busy` in percent now, `mac_memory_free` in percent. null when macOS does not tell |
| `gpu.colab.state` | `working`, `lost` (no sign of life for 3 minutes), `check` (it was not confirmed that the last machine was given back), `off`, `never`. `lost` and `check` are also alerts, because the machine may cost units |
| `usd` | money really paid. Claude Code runs on the owner's plan and costs nothing extra, so it is counted in `tokens` |
| `by_show[].films`, `dear` | a film and its English version count as one |
| `quality.total` | 0 with `ran: null`: the checks were never started |
| `groups[].wrong` | `{sample, should: "pass" or "be refused", why}` |
| `owner.approved_first_time` of `decided` | scripts and films he approved at the first look, of all he decided. Samples do not count |
| `speed` | the slowest first, at most 40. "Step: ..." is work of the crew, the others are addresses |

Empty states: no alerts "Nothing needs you." No faults "No faults in these days." Never ran "The rules were not checked yet." No decisions "You have not decided on a film yet."

## GET /api/system/film/{id}
```json
{"spans": [{"name": "script", "agent": "Dialogue Writer", "kind": "agent", "round": 1, "started": 1798190000.0, "ended": 1798190092.0, "status": "done", "tokens": 51000, "usd": 0, "model": "opus", "tries": 1, "error": ""}]}
```
`status`: `queued` waits its turn, `running` works now, `done`, `failed` was stopped or replaced. `model` is empty when it is not known (steps from before 25 December 2026, and steps without Claude). `kind`: `agent` asks Claude, `work` runs on the Mac. `started` and `ended` are of the last try. An unknown film: 400 "There is no such item."

## POST /api/system/evals
No body. `{"started": true}`, or `{"started": false}` while a run is going on. It takes a few seconds, is free and asks no agent. Ask `GET /api/system` until `quality.running` is `false`.

## POST /api/system/fault
Faults of the page itself. `{"what": "x is undefined", "where": "#/film/12", "detail": "stack"}` gives `{"ok": true}`. At most 8000 characters and 30 in a minute: send each fault once. Do not send what the owner typed.

## GET /healthz
`{"ok": true}` when the app and its database answer. The only address without sign-in in the online mode.

## Answers any address can give
| Code | Sentence |
| --- | --- |
| 403 | "This app answers only on this Mac." or "This request did not come from the app." |
| 413 | "This is too large. The most is 45 MB." |
| 429 | "Too many requests in one minute. Wait a moment and try again." |
| 500 | "Something went wrong here. It is written down with the number 3f9a…. Try again." The number is also in the header `x-request-id` and in the log. |

`GET /api/home` now has `claude.sentence`: one sentence when Claude pauses, empty when it works. `claude.kind` can also be `down`, `slow` or `signed_out`.
