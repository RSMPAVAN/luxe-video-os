# Movies and My Review

Pages: `Movies` (`#/movies`) and `Add my review` (`#/review/<movie id>`). All addresses are under `/api`. A refusal is HTTP 400 with `{"detail": "one plain sentence"}`. Times are Unix seconds, `day` and `release_date` are dates. Files play from `/files/<path>`.

**What the owner decides here:** which movie gets the Friday video, Public Talk or My Review, what he thinks of the movie, the Eela Meter level of his own review, which movie is the next Sunday special, and whether a changed public talk is used. The yes to the script and the yes to the video are given on the film page, not here.

## The week

| When | What happens by itself |
| --- | --- |
| Monday 8:30 | The week's releases are searched. Once more on Thursday 18:00, because dates move |
| Thursday 8:30 | The script of the Sunday special starts |
| Friday 8:30 | The public talk is collected and the script is written, planned for 11:00 |
| Friday 12:15 | The public talk is checked once more |
| Friday 14:00, Sunday 18:00 | Planned release. Nothing is posted by the app: no account is connected |

Nothing starts by itself before 31 December 2026 (`first_day` in `packs/movie_reviews/pack.yaml`). `POST /movies/{id}/start` starts a test at any time. My Review has no start time: it starts when he presses Submit.

## GET /movies

```json
{"week": {"friday": "2027-01-08", "script_at": 1799386200, "second_look_at": 1799390700, "release_at": 1799397000, "starts_alone": true, "first_day": "2026-12-31"},
 "research": {"state": "done", "sentence": "This week's releases were searched Monday 08:34.", "at": 1799031840},
 "movies": ["Movie", "..."],
 "sunday": {"day": "2027-01-10", "release_at": 1799584200, "movie": "Movie or null", "later": ["Movie"]},
 "earlier": ["Movie: older ones that had a video"],
 "levels": [{"id": "one_uncle", "name": "One uncle whistled", "te": "ఒక అంకుల్ విజిల్ వేశాడు", "meaning": "Only for some people"}],
 "languages": {"te": "Telugu", "hi": "Hindi", "en": "English", "ta": "Tamil", "kn": "Kannada"}}
```

`research.state`: `next` (not searched yet), `now` (searching), `waiting` (Claude is at its limit), `failed` (it is tried again by itself), `done`. Always show `research.sentence`. While it is `now`, ask again every few seconds.

The four levels: `full` Full theatre whistles, `good` Good whistles, `one_uncle` One uncle whistled, `not_found` Whistle not found. The Telugu name of the meter is ఈల మీటర్.

## Movie

```json
{"id": 3, "kind": "friday", "title": "Bujji", "title_te": "బుజ్జి", "language": "te", "language_name": "Telugu", "release_date": "2027-01-08",
 "director": "A Director", "cast": "One Actor, Another Actor", "runtime": "2 h 20 min", "about": "A man and his car.", "angle": "",
 "links": [{"title": "Release list", "link": "https://example.org/m"}], "by_owner": false, "day": "2027-01-08",
 "picked": true, "picked_by": "system", "mode": "public", "mode_name": "Public Talk", "can_switch": false,
 "level": "good", "level_name": "Good whistles", "state": "script_wait", "sentence": "The script is ready. It waits for your yes.",
 "steps": [{"name": "Collect the public talk", "state": "done"}, {"name": "Write the script", "state": "done"}, {"name": "Your yes to the script", "state": "now"},
           {"name": "Make the video", "state": "next"}, {"name": "Check the talk once more", "state": "next"}, {"name": "Your yes to the video", "state": "next"}, {"name": "Post it", "state": "next"}],
 "needs": {"what": "Read the script and decide.", "link": "#/film/41"}, "next": {"what": "After your yes the video is made.", "at": null}, "release_at": 1799397000,
 "talk": {"id": 7, "look": 1, "at": 1799377500, "level": "good", "level_name": "Good whistles", "sources": 9, "liked": 6, "mixed": 2, "disliked": 1,
          "points": [{"group": "Story", "point": "The jokes in the first half land.", "tone": "good", "counts": true, "sources": [{"name": "NTV Telugu", "kind": "newspaper", "link": "https://example.org/r"}]}],
          "failed": ["BookMyShow did not open"], "removed": ["fan wars"]},
 "second_look": null, "review": null,
 "films": [{"id": 41, "mode": "public", "mode_name": "Public Talk", "title": "Bujji: public talk", "status": "script_wait", "level": "good", "release_at": 1799397000}],
 "pictures": [{"id": 1, "kind": "poster", "path": "movies/3/ab12.png", "credit": "Poster: A Studio", "source": "https://example.org/poster"}]}
```

- `kind`: `friday` or `sunday`. `picked`: this movie gets a video. `picked_by`: `you`, or `system` (the first of the list, when he chose none), or null.
- `mode`: `public`, `mine` or `sunday`. `can_switch`: the switch Public Talk / My Review still works.
- `level` is null until the talk was collected or his review was submitted. A Sunday special has none.
- `talk.points[].counts`: false means fewer than three different sources say it, so it is not used.
- `second_look`: `{at, same, level, level_name, sentence}`. If `same` is false, show the sentence with two choices: use the new talk (`POST /movies/{id}/new_talk`), or do nothing.
- `films` has two entries when his review came after the Public Talk script. The newest that he did not refuse decides `state`.
- Step states: `done`, `now`, `next`, `skipped`, `stopped`.

| `state` | Sentence |
| --- | --- |
| `listed` | On the list. No video is planned for it. |
| `planned` | A video is planned. The script starts by itself. |
| `needs_review` | My Review is chosen. It waits for your review. |
| `listening` | Your voice note is being turned into text on this Mac. |
| `needs_text` | Your voice note is text now. Read it, correct it and press Submit. |
| `writing` | The crew is writing the script. Or, if there is too little talk: "Only 2 different sources talk about this movie so far. At least 3 are needed." It looks again by itself. |
| `script_wait` | The script is ready. It waits for your yes. |
| `producing` | The script is approved. The video is being made. |
| `final_wait` | The video is ready. It waits for your yes. |
| `ready` | Approved. It is in the release folder and is not posted yet. |
| `released` | You marked it as posted. |
| `blocked` | It stopped and needs a look. `needs.what` has the reason. |
| `rejected` | You said no to this video. |

Always show `sentence`, then `needs` if it is there, then `next`.

## What he can do with a movie

| Call | Body | Answer |
| --- | --- | --- |
| GET `/movies/{id}` | | Movie |
| POST `/movies` | `{"title": "Bujji", "language": "te", "kind": "friday", "title_te": "", "director": "", "cast": "", "runtime": "", "about": "", "angle": ""}`. Only `title` is needed | Movie. An existing one with this name comes back instead of a second one |
| POST `/movies/{id}` | any of `{"mode": "mine", "picked": true, "director": "...", "cast": "...", "runtime": "...", "about": "...", "title_te": "...", "angle": "..."}` | Movie |
| POST `/movies/{id}/start` | | Movie. Starts the script now. Refused for My Review: "It starts when you submit your review." |
| POST `/movies/{id}/sunday` | | Movie. A `kind: sunday` movie becomes the next special |
| POST `/movies/{id}/new_talk` | | Movie. The script is written again from the newest talk and comes back for his yes. Only while the script or the video waits for him |
| POST `/movies/find` | | `research`. Searches the releases now. Refused with a time when Claude is at its limit |
| POST `/movies/{id}/pictures` | form: `file`, `kind` (`poster` or `still`), `credit`, `source` (link to the page of the studio that released it) | Movie. Refused without credit or link |

## My Review

**GET `/reviews/{movie id}`** gives everything the page needs. For a movie that is not in the list, first `POST /movies` with its name, then use the new id.

```json
{"movie": "Movie",
 "review": {"id": 1, "text": "ఫస్టాఫ్ చాలా నవ్వించింది. సెకండాఫ్ కొంచెం సాగింది.", "heard": "ఫస్టాఫ్ చాలా నవ్వించింది సెకండాఫ్ కొంచెం సాగింది", "voice": "movies/3/note_12ab_play.mp3",
            "voice_state": "done", "voice_sentence": "This is what the Mac heard. Correct it if a word is wrong.", "taps": {"music": "good", "who": "families"},
            "level": "one_uncle", "level_name": "One uncle whistled", "submitted": null, "saved": 1799410000},
 "message": "", "voice_ready": true, "limits": {"types": [".webm", ".m4a", ".mp3", ".wav"], "mb": 40, "seconds": 600},
 "levels": [{"id": "full", "name": "Full theatre whistles", "te": "ఫుల్ థియేటర్ విజిల్స్", "meaning": "Go with your whole gang"}],
 "taps": [{"id": "music", "name": "Music", "choices": [{"id": "good", "name": "Good"}, {"id": "ok", "name": "Okay"}, {"id": "weak", "name": "Weak"}]}, {"id": "best_moment", "name": "Best moment", "choices": []}]}
```

`review` is null before the first save. A tap without `choices` is a short text of up to 200 letters. Tap ids: `story`, `acting`, `music`, `visuals`, `first_half`, `second_half` (choices), `best_moment`, `weak_point`, `who` (text). Everything is optional except the words and the level.

| Call | Body | Answer |
| --- | --- | --- |
| POST `/reviews/{movie id}` | any of `{"text": "...", "taps": {"music": "good"}, "level": "good"}`. `taps` replaces all taps | the same as GET. A draft, nothing starts |
| POST `/reviews/{movie id}/voice` | form: `file` (webm, m4a, mp3, wav, up to 40 MB and 10 minutes), `language` (`te` or `en`, default `te`) | the same as GET. Ask GET again every few seconds while `voice_state` is `queued` |
| POST `/reviews/{movie id}/submit` | `{"text": "what stands on the page", "taps": {}, "level": "good"}` | the same as GET, with `film_id` and `message`. **Always send `text`**: he must have read it |

| `voice_state` | What to show (`voice_sentence`) |
| --- | --- |
| `none` | nothing |
| `queued` | Your voice note is being turned into text on this Mac. You can go on, it is saved. |
| `done` | This is what the Mac heard. Correct it if a word is wrong. |
| `failed` | The voice note is saved, but it could not be turned into text. (reason) Please type your review. |

A short note takes about a minute, and longer if the Mac is making a film. If `text` was empty, the heard words are put into it. Text he typed is never replaced: then `heard` shows them next to it.

`message` after submit is one of:
- "Your review is saved. The script comes for your approval."
- "Your review is used for this video. The script comes for your approval." (it came before the script was made)
- "The Public Talk script was already made, so your review becomes a second video."

Refusals: "Say or type your review first.", "Choose the Eela Meter level first.", "Your voice note is still being turned into text. Read the text first, then submit.", "A script from your review already exists. Change it there with a comment, or edit its lines."

The level cannot be changed by the crew after he submits. When the crew wrote an opinion he did not give, the line is taken out and named in the `careful` text of the film.

## For the other wings

`movies.stale(text) -> list[str]`, `movies.pictures(db, film_id) -> [{kind, path, credit, source}]`, `movies.release_at(db, film_id) -> float or None` (None: as soon as it is approved), `movies.second_look(db, film_id)`, `movies.waiting(db)`, `movies.brief(db, f)`.
