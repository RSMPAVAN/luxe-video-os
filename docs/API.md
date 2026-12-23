# Contract between the web app and the core

All under `/api`, JSON, only from this Mac. Errors: HTTP 4xx with `{"detail": "plain sentence for the owner"}`. Times are Unix seconds. Files: `/files/<path>` where path comes from the API.

**Item** `{id, kind: film|post|bulletin, show, show_name, title, language: te|en, status, due, since, sample: bool, careful: str, blocked_why, step: str|null, steps_done, steps_total, cover: path|null, video: path|null, seconds: number|null}`

| Call | Returns or takes |
|---|---|
| GET `/home` | `{waiting: Item[] (already in the right order), working: Item[], blocked: Item[], ready: Item[] (in the release folder), reserve: {ready, target, warning}, claude: {paused, kind: five_hour or seven_day or null, resets_at, continues_at, five, week (0 to 1), five_resets, week_resets}, warnings: [str], next_bulletin: {due, status} or null}` |
| GET `/films/{id}` | `{item, script: Version or null, final: Version or null, versions: Version[], steps: [{name, agent, kind, status, round, error, started, ended}], comments: [{id, version_id, t, text, status, change_made}], events: [{at, what}], cost: number, usage: {steps, tokens, five_hour, week}}` |
| Version | `{id, kind: script or final, number, path, change_plan, checks: [{check, ok, value}], made_at, script?: {lines: [{id, te, te_script, en, factual, sources: [int], speaker?: str, picture?: str (what we see), feeling?: str (one or two words)}], sources: [{number, title, link, claim, confidence}]}, timeline?: [{shot, t0, t1}], score?: {...}}` |
| POST `/films/{id}/decision` | `{version_id, decision: approve or rework or reject, comments: [{t: number or null, text, changes_words: bool}], words}` returns Item |
| POST `/films/{id}/lines` | `{version_id, lines: [{id, te, te_script, en}]}` an edit by hand, fact-checked again, returns Item |
| POST `/films/{id}/posted` | marks a ready item as posted by hand |
| GET `/calendar` | `{rows: [{id, date, show, show_name, topic, languages, platforms, notes, sample, item: Item or null}]}` |
| POST `/calendar/check` | multipart `file` (csv or xlsx) returns `{rows: [{date, show, topic, language, platforms, notes, problems: [str]}]}` |
| POST `/calendar/accept` | `{rows: [...]}` saves rows that have no problems; 400 with problems otherwise |
| GET `/shows` | `{packs: [{id, name, status: ready or setup_needed or planned or coming_soon, length}], shows: [{id, name, format, sample}]}` |
| GET `/library` | `{groups: [{name, items: [{name, path, kind: image or video or sound or model, note}]}]}` |
| GET `/news` | `{clock: {next, script_by, final_by}, stories: [{id, title, area, status: watching or verified or blocked or waiting or published, sources: [{outlet, title, link, at, official}], updated}], drafts: Item[], feeds: [{outlet, address, group, works, checked, note}]}` |
| GET `/crew` | `{rooms: [{name, agents: [{name, job, delivers, never, reviewed_by, model, recent: [{film_id, title, step, at}]}]}]}` |
| GET `/health` | `{checks: [{name, ok: true or false or null, value, help}]}` null means not needed yet |
| GET `/settings` | `{limits, prices, backups: [{name, at, mb}], sample: bool, start_at_login: bool, data_folder}` |
| POST `/settings/clear-sample` | removes sample items |
