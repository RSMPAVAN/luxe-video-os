# API: The Encounter and guest permission

Every address starts with `/api`. A refusal is status 400 with `{"detail": "one plain sentence"}`. All `POST` addresses below answer with the fresh page of the same week or guest, so a page never has to load again.
Times: `at` and `since` are Unix seconds. Dates are `YYYY-MM-DD`. Links start with `#/`. "Studio" means the program, "you" means the owner.

## The Encounter: `#/encounter`
**What it is:** one episode a week, Nithya with one famous person, 5 to 10 minutes, Sunday 10 am.
**What the owner decides:** which guest (Monday), the script (Tuesday, on the film page), face, outfit and voice (Wednesday), the finished film (Saturday, on the film page).

### `GET /encounter`
```json
{"this_week": "2026-12-28", "can_prepare": ["2027-01-04"],
 "weeks": [{"id": "2026-12-28", "sunday": "2027-01-03", "release_at": "2027-01-03 10:00", "title": "The Encounter with Netaji Subhas Chandra Bose",
   "now": "Read the script and approve it.", "needs": {"what": "Read the script and approve it.", "link": "#/film/41"},
   "next": {"what": "Face, outfit and voice are planned", "who": "studio", "date": "2026-12-30"}, "note": "", "trouble": "",
   "guest": {"id": 7, "name": "Netaji Subhas Chandra Bose", "field": "freedom and public life", "who": "Leader of the INA", "living": false, "died": "1945-08-18", "died_source": "https://…"},
   "done": 3, "total": 9}],
 "kept": [{"id": 6, "name": "A living guest", "living": true, "link": "#/permission/6"}]}
```
`weeks`: newest first. The `id` of a week is its Monday. `can_prepare`: weeks he may start now by hand; Mondays start by themselves. `kept`: guests put aside with a finished script. `POST …/pick` takes them in a later week.

### `GET /encounter/{week id}`
```json
{"id": "2026-12-28", "sunday": "2027-01-03", "release_at": "2027-01-03 10:00", "title": "Who is the guest this week?", "what": "Nithya talks with one famous person for 5 to 10 minutes. …",
 "now": "Pick one of the five guests.",
 "steps": [{"key": "guests", "name": "Five guests are found", "who": "studio", "day": "Monday", "date": "2026-12-28", "time": "", "state": "done", "late": false},
           {"key": "pick", "name": "You pick one guest", "who": "you", "day": "Monday", "date": "2026-12-28", "time": "", "state": "now", "late": false}],
 "needs": {"what": "Pick one of the five guests.", "link": "#/encounter/2026-12-28"},
 "next": {"what": "The full script is written", "who": "studio", "date": "2026-12-29"},
 "trouble": "", "note": "", "can_retry": false, "searching": false, "can_ask_others": true, "can_change_guest": false, "guest": null,
 "guests": [{"id": 7, "place": 1, "name": "Netaji Subhas Chandra Bose", "field": "freedom and public life", "who": "Leader of the INA", "why": "…", "living": false, "died": "1945-08-18",
   "died_source": "https://…", "picked": false, "warning": "",
   "topics": [{"title": "Giving up the ICS", "question": "…", "sources": [{"title": "Letter to Sarat Bose", "link": "https://…", "kind": "letter"}]}]}],
 "film": null, "look": null, "permission": null}
```
- `state` of a step: `done`, `now`, `next`. `late`: the day of the present step has passed.
- `needs`: null when the studio works. `trouble`: why it stands still, or empty. `note`: a message he has not seen yet, for example that the week changed to another guest. Show it until `POST …/seen`.
- `film`: `{"id": 41, "status": "blocked", "stopped": "why it stands still", "link": "#/film/41"}`.
- `permission` (living guests only): `{"status": "waiting", "status_text": "Waiting", "missing": "why face and voice are blocked, or empty", "link": "#/permission/6"}`.
- `look`, the Wednesday plan in words. No face or voice exists yet:
```json
{"id": 3, "status": "waiting", "comment": "", "careful": "He died in 1945, less than 100 years ago. The family may still hold rights to pictures and recordings.",
 "face": {"age": "45", "notes": "round glasses, clean-shaven", "references": [{"what": "portrait, 1943", "link": "https://…", "licence": "Public domain", "free": true}]},
 "outfit": {"guest": "INA uniform", "why": "worn in the 1943 photographs", "nithya": "plain dark green silk saree"},
 "voice": {"use": "recording", "recording": {"found": true, "title": "…", "link": "https://…", "licence": "Public domain", "free": true, "clear": true},
           "designed": {"age": "45", "region": "Bengal", "way_of_speaking": "firm, slow", "description": "…"}, "why": "…"}}
```
`voice.use` is `recording` only when it was found, is clear, free and names its licence. Otherwise `designed`.

| Step `key` | What to say | Who |
| --- | --- | --- |
| `guests` | Five guests are being searched. | studio |
| `pick` | Pick one of the five guests. | you |
| `script` | The full script is being written. | studio |
| `approve_script` | Read the script and approve it. | you, `#/film/<id>` |
| `permission` (living only) | The guest must say yes by email. | you, `#/permission/<id>` |
| `look` | Face, outfit and voice are being planned. | studio |
| `approve_look` | Look at the plan and approve it. | you |
| `make` | The video is being built. **Today it stops here** with: "Your script is approved. The part that makes Nithya and the guest talk on the screen is not built yet, …" | studio |
| `approve_final` | Watch the video and approve it. | you, `#/film/<id>` |
| `last_look` (living only) | The guest sees the finished film. | you, `#/permission/<id>` |
| `release` | Post it by hand on Sunday at 10. Accounts are not connected yet. | you |

### Buttons of a week
| Address | Body | What it does |
| --- | --- | --- |
| `POST /encounter/{week}/prepare` | `{"wish": "more women, please"}` (may be empty) | Starts a week, or brings five others before a guest is chosen. Takes some minutes; ask again while `searching` is true |
| `POST /encounter/{week}/pick` | `{"guest_id": 7}` | Chooses, or changes the guest while no film is finished. The other script is kept |
| `POST /encounter/{week}/look` | `{"look_id": 3, "decision": "approve"}` or `{"look_id": 3, "decision": "rework", "comment": "older face"}` | The Wednesday decision |
| `POST /encounter/{week}/seen` | none | He read the `note` |
| `POST /encounter/{week}/retry` | none | Tries again what failed three times (`can_retry`) |
| `POST /encounter/{week}/living` | `{"guest_id": 7}` | "This person is alive." There is no way back, on purpose |

### Script of an episode
Each line has the usual fields and also `part` (`hook`, `entry`, `topic`, `final_question`, `final_answer`, `closing`), `topic` (1 to 5, or 0), `kind`, `action`, `camera`, `key_words`, `imagined` and `on_screen` ("AI recreation", or "Imagined answer. AI recreation"). `speaker` is `Nithya` or `Guest`; the name is in `guest`. `sources` also have `kind` and `words`, the original passage. `length_seconds` is an estimate.

## Guest permission: `#/permission`
**What it is:** the yes of a living guest. Without it nothing is made and nothing is released. Whoever is not proven dead counts as living.
**What the owner decides:** he sends the email himself, uploads the reply, and says whether it is a clear yes. The program never sends and never approves.

### `GET /permission`
```json
{"what": "A living guest's face and voice are used only after a clear yes from their official address.",
 "guests": [{"guest": {"id": 6, "name": "…"}, "status": "waiting", "status_text": "Waiting", "email": "office@guest.org", "valid_until": "none",
             "blocked": "… has not said yes yet. Upload the reply and mark it as approved.", "needs": "When the reply comes, upload it here.", "steps": []}]}
```

### `GET /permission/{guest id}`
```json
{"guest": {"id": 6, "name": "…", "field": "science", "who": "…", "living": true, "died": "", "died_source": ""}, "film_id": 40,
 "contact": "Ravi, manager", "email": "office@guest.org", "status": "waiting", "status_text": "Waiting",
 "agreed": {"face": true, "voice": true, "script": true, "rereleases": false, "platforms": ["instagram", "youtube"]}, "valid_until": "2027-12-31",
 "steps": [{"name": "The email with the script is sent", "state": "done"}, {"name": "The reply is uploaded", "state": "done"},
           {"name": "You mark it as approved", "state": "now"}, {"name": "The guest has a last look at the film", "state": "next"}],
 "blocked": "why face, voice and release are blocked, or empty", "blocked_rerelease": "the same for re-releases",
 "needs": "Read the uploaded reply. If it is a clear yes, mark it as approved.", "next": "When the permission is approved, face, outfit and voice are planned and shown to you.",
 "email_ready": true, "email_why_not": "",
 "evidence": [{"id": 1, "name": "reply.eml", "type": "eml", "size": 13500, "sender": "office@guest.org", "at": 1798199667.5, "sha256": "…", "used": false, "old": false, "matches": true,
               "url": "/api/permission/6/evidence/1"}],
 "last_look": {"ask": false, "version_id": null, "answer": "", "words": ""},
 "history": [{"id": 4, "at": 1798199667.5, "by": "owner", "what": "file uploaded: reply.eml", "before": null, "after": {"evidence_id": 1, "sender": "office@guest.org", "sha256": "…"}}]}
```
- `valid_until`: a date, `none` (no end date), or empty (not chosen yet; blocks).
- `matches`: the sender is the official address. `old`: from before a no or a large script change; it does not count any more.
- `history` keeps every change and cannot be edited.

| `status` | Sentence |
| --- | --- |
| `not_asked` | Not asked. Read the email, send it yourself, then press "I sent it". Also after a large script change: a new yes is needed. |
| `waiting` | Waiting. When the reply comes, upload it here. |
| `approved` | Approved. Face, voice and release are open, as far as `blocked` is empty. |
| `rejected` | Rejected, or taken back. Everything has stopped. |

### Buttons of a guest
| Address | Body | What it does |
| --- | --- | --- |
| `POST /permission/{id}` | any of `contact`, `email`, `agreed` (as above), `valid_until` | Saves the fields. If it was approved and more than the contact changes, it goes back to Waiting |
| `GET /permission/{id}/email` | | `{"to", "subject", "body", "script_version", "note"}`: text to copy. Refused until the script is approved |
| `POST /permission/{id}/asked` | none | "I sent it." Status becomes Waiting; the yes will belong to this script |
| `POST /permission/{id}/upload` | form: `file` (eml, pdf, png, jpg, up to 15 MB), `sender` | Keeps the reply. For an eml the sender is read from the email; for the others he types it |
| `GET /permission/{id}/evidence/{n}` | | The file. Pictures can be shown, eml and pdf are downloaded |
| `GET /permission/{id}/evidence/{n}/text` | | `{"from", "subject", "date", "text"}` of an eml. Show it as plain text, never as HTML |
| `POST /permission/{id}/approve` | `{"evidence_id": 1, "clear_yes": true}`, and any field of the first row | He confirms a clear yes. "Sounds interesting" does not count |
| `POST /permission/{id}/reject` | `{"words": "no time"}` | The guest said no |
| `POST /permission/{id}/withdraw` | `{"words": "changed my mind"}` | Stops everything at once. Files leave the release folder and are kept |
| `POST /permission/{id}/last_look` | `{"version_id": 88, "answer": "yes", "words": "Looks good"}` or `"changes"` | After his own yes to the film. "yes" releases it, "changes" brings it back to him |

## When a script changed "a lot"
More than 15 % of all words, or more than 10 % of the guest's words, compared with the script the guest agreed to. Many small changes add up.

## For other wings
`encounter.allowed(db, film_id)`: the reason, or "". For a film already out it answers for the re-release; `allowed(db, film_id, "rerelease")` asks this directly. `encounter.platforms(db, film_id)`: the platforms a living guest agreed to, or None for no limit. `encounter.hold(c, film_id)`: why an approved film must wait before release. `encounter.waiting(db)`: what needs the owner.
