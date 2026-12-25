# Wings: who owns what, and how the parts meet

`docs/00_BIBLE.md` says what to build. This file says how the parts fit, so they can be built side by side.

## Shared rules
- A wing is one module in `luxe/wings/` with `SCHEMA`, `router(db)`, `tick(db)`. Its pages are in `web/src/wings/<wing>/`, its mock answers in `web/src/mock/wings/<wing>.ts`, its tests in `tests/test_<wing>.py`.
- Refuse with `core.Refused("plain English sentence")`. Rules that must never break are also triggers in the database.
- No film is produced without the owner's script approval, none is released without his final approval. A wing never sets those approvals itself.
- Times are the Mac's local time (India). `tick` only starts things that are due and returns quickly. Slow or Claude work is a step of a film, or runs in a thread that saves its state.
- Read `config.DATA` through `from luxe.config import DATA` at the top of the module; tests replace it.

## Meeting points (names are fixed)
| Owner | Function | Meaning |
| --- | --- | --- |
| memory | `used(db, show, limit=400) -> list[dict]` | stories already used: film_id, title, type, area, lead, place, problem, twist, ending, at |
| memory | `problem(db, show, story: dict, on: str, film_id=None) -> str` | why this story may not be used, or "" |
| memory | `save(c, film_id, show, story: dict)` | called in the transaction that saves an accepted script |
| requests | `details(db, film_id) -> dict` | the owner's or the brand's details of a film. Empty dict if none |
| requests | `put(c, film_id, details: dict)` | stores them when a wing starts a film |
| postpack | `make(db, film_id, hook=0) -> dict` | makes a pack for a finished film with the hook of that number |
| rerelease | `released(c, film_id, at)` | tells the calendar that a film went out; the next date is 10 days later |
| encounter | `allowed(db, film_id) -> str` | why face, voice or release of this guest is blocked, or "" |
| brand | `allowed(db, film_id, what) -> str` | same for `script`, `final`, `rerelease` |
| any wing | `waiting(db) -> list[dict]` (optional) | things that need the owner and are not films: wing, title, what, link (`#/…`), since |

A caller uses these through the module (`memory.used(...)`), and must cope with an empty answer.

## Script file (`script_vN.json`), added fields, all optional for old scripts
`hooks`: 3 of `{te, te_script, en, why}`; `best_hook`: index; `place`, `time`; `story`: `{type, area, lead, want, problem, place, twist, ending}`; each line may also have `action`, `sound`, `camera`, `scene`, `seconds`; a silent line has empty `te` and `te_script` and a `seconds` value; `post`: `{title, summary, hashtags}`.

## Final version `meta`
`editions`: `{"9:16": path, "16:9": path}`; `cover`; `timeline`. `path` of the version stays the 9:16 film.

## Web addresses
`#/approvals`, `#/shows/<show>`, `#/movies`, `#/review/<movie id>`, `#/encounter/<week id>`, `#/permission/<guest id>`, `#/brand/<request id>`, `#/story/<request id>`, `#/characters`, `#/pack/<film id>`, `#/releases`, `#/request/<film id>`, `#/film/<film id>`.
