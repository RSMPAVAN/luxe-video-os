# Ideas: the owner's own ideas

He writes an idea, adds what he knows, and presses Create the video. It becomes a normal film with his two approvals, or it is handed to the wing that has its own start.
Code: `luxe/wings/ideas.py`, checks in `luxe/wings/ideas_rules.py`. Suggested page addresses: `#/ideas` and `#/ideas/<id>`.

What he decides here: the show, how strictly to follow him, one of 3 versions or none, whether a warning matters, and when to press Create the video.
Every refusal is status 400 with `{"detail": "One plain English sentence."}`. Every address except the list and the file download answers with the full idea (below).

## Addresses
| Address | Body | What it does |
| --- | --- | --- |
| `GET /api/ideas` | | The list, what needs him, and the answers for every choice (`options`) |
| `POST /api/ideas` | `{"text": "The dog hides one slipper"}` or any fields of `form`, and `show` | The quick box. The first line becomes `line`; a longer text also goes whole into `context`. Makes a draft, starts nothing |
| `GET /api/ideas/{id}` | | One idea |
| `POST /api/ideas/{id}` | only what changed, for example `{"mood": "funny"}` | Saves while he types. Wait about half a second after the last key |
| `POST /api/ideas/{id}/files` | form data: `file`, `note`, `lang` (`te` or `en`, for a voice note) | Adds one file |
| `POST /api/ideas/files/{file id}` | `{"text": "…"}`, `{"note": "…"}` or `{"take_out": true}` | Corrects what was heard or read, writes a note, takes it out (the file is kept) |
| `GET /api/ideas/files/{file id}` | | The file. Pictures and sound open, everything else is downloaded |
| `POST /api/ideas/{id}/versions` | `{"note": "something quieter"}`, note is optional | "Help me choose" (no show chosen) and "Show me 3 versions" (show chosen). Works in the background: ask again every 5 seconds while the state is `versions_working` |
| `POST /api/ideas/{id}/pick` | `{"pick": 0}`, 1 or 2, or `{"pick": null}` for none | A pick also sets the show |
| `POST /api/ideas/{id}/create` | `{"seen": ["repeat-1a2b3c4d"]}`: the ids of the warnings he saw | Create the video |
| `POST /api/ideas/{id}/set_aside`, `/bring_back`, `/copy` | | Set aside, bring back, or make a new draft with the same content |

## Fields of `form`
`line` (200 letters), `context` (10,000, Telugu, English or mixed), `mood`, `length` (seconds, as text), `date` (`2027-01-15` or empty: the first good day), `follow` (`exact`, `mine`, `spark`),
`must_say` and `never_say` (lists, or one text with a line for each), `links` (public web pages, at most 10).
Only for some shows: `movie_title`, `movie_kind` (`public`, `mine`, `sunday`) and `movie_language` for `movie_reviews`; `guest` for `encounter`; `brand` for `brand`.
`show` stands beside `form`: `animals`, `potta_man`, `explainers`, `movie_reviews`, `encounter`, `news`, `brand` or `help`.

## One idea
```json
{
 "what": "Your own idea. Change it as long as you like. Nothing starts until you press Create the video.",
 "id": 1,
 "title": "The dog hides one slipper",
 "show": "animals",
 "show_name": "Animal story",
 "state": "versions_ready",
 "sentence": "3 versions are ready.",
 "needed": "Choose one of the 3 versions, or none.",
 "then": "Nothing starts until you press Create the video.",
 "link": "",
 "steps": [
  {
   "id": "idea",
   "name": "Your idea",
   "state": "now"
  },
  {
   "id": "start",
   "name": "Create the video",
   "state": "next"
  },
  "… 7 steps in all"
 ],
 "film": null,
 "journey": null,
 "wished_date": "2026-12-30",
 "changed": 1798200030.260968,
 "form": {
  "line": "The dog hides one slipper",
  "context": "Thatha searches the whole house.",
  "mood": "funny",
  "length": "",
  "date": "2026-12-30",
  "follow": "mine",
  "must_say": [
   "slipper"
  ],
  "never_say": [],
  "links": [
   "https://example.org/dogs"
  ],
  "movie_title": "",
  "movie_kind": "public",
  "movie_language": "te",
  "guest": "",
  "brand": ""
 },
 "files": [
  {
   "id": 1,
   "kind": "text",
   "name": "notes.txt",
   "size": 21,
   "lang": "te",
   "text": "He had a red slipper.",
   "note": "From my childhood",
   "state": "done",
   "sentence": "The writer reads this text as information.",
   "url": "/api/ideas/files/1"
  }
 ],
 "directions": {
  "state": "ready",
  "sentence": "3 versions are ready.",
  "options": [
   {
    "title": "The lost slipper",
    "show": "animals",
    "hook": "The dog freezes with one slipper in his mouth.",
    "story": "The dog hides a slipper to be praised for finding it, but it is really gone.",
    "problem": "One slipper is gone and everyone is blamed",
    "twist": "The cat was sleeping on it",
    "group": "Daily chaos",
    "lead": "Dog",
    "why_it_fits": "The mix of a proud cat and a guilty dog is this show.",
    "risk": "It needs clear faces, because nobody speaks."
   },
   "… 2 more of the same shape"
  ],
  "pick": null,
  "outdated": false
 },
 "check": {
  "ready": true,
  "missing": [],
  "blocks": [],
  "warnings": [],
  "day": {
   "date": "2026-12-30",
   "moves": []
  }
 },
 "moved": [],
 "episodes": [],
 "repeats": "",
 "can": {
  "change": true,
  "set_aside": true,
  "bring_back": false,
  "copy": false,
  "change_details": ""
 }
}
```
`directions.outdated`: he changed the idea after the versions were made. `directions.options` stay readable after "none".
`episodes`: only for an explainer, after its first script is written: `[{"part": 2, "title": "Why roads are black", "date": null, "film_id": null, "status": "planned", "link": ""}]`. Without a date, say "gets its day soon".
`repeats`: after the script is written, one sentence if the finished story is close to an earlier episode. `can` says which buttons to show.

## `check`: shown before Create the video (only for a draft, otherwise null)
```json
{
 "ready": false,
 "missing": [
  {
   "field": "line",
   "text": "Write your idea in one line."
  }
 ],
 "blocks": [
  "Potta Man never talks about quota, caste, religion or parties. Change that part."
 ],
 "warnings": [
  {
   "id": "repeat-1a2b3c4d",
   "kind": "repeat",
   "text": "This problem was already used in episode 2, Night security: The dog guards the house all night from a stranger"
  }
 ],
 "day": {
  "date": "2026-12-30",
  "moves": [
   {
    "row_id": 12,
    "title": "Animal stories, episode 6",
    "from": "2026-12-30",
    "to": "2027-01-02",
    "festival": ""
   }
  ]
 }
}
```
- `missing`: what he still has to fill in. `field` is the field of the form, or `show` or `files`.
- `blocks`: safety, rights, or the order of work. He changes the idea; there is no "go on anyway".
- `warnings`: taste. Show them, then send their ids in `seen`. `repeat`: like an earlier story. `turn`: the same type, area or animal two days running. `look`: anything else.
- `day`: the day of his film and which planned film moves for it. Say it as: "Your film is for 30 December. Animal stories, episode 6 moves to 2 January." `day` is null for movies, The Encounter, brand and news.
- For a news tip there is also `desk_has_it`: `[{"title": "…", "sentence": "The desk is waiting for a second source."}]`.

## The list
```json
{
 "what": "Give your own idea and what you know about it. The crew makes the video, and you approve the screenplay and the film.",
 "drafts": [],
 "made": [
  {
   "id": 1,
   "title": "The dog hides one slipper",
   "show": "animals",
   "show_name": "Animal story",
   "state": "writing",
   "sentence": "The crew is writing your story.",
   "needed": "",
   "then": "Then the screenplay comes to you for your yes.",
   "link": "#/film/1",
   "film": {
    "id": 1,
    "title": "The dog hides one slipper",
    "status": "writing",
    "due": "2026-12-30"
   },
   "journey": {
    "here": "research",
    "sentence": "In the queue. Next, Researcher: looking for facts and opening the sources.",
    "needs": "",
    "then": "The script comes to you. It is planned for 2026-12-30.",
    "stages": [
     {
      "id": "idea",
      "name": "Idea",
      "state": "done"
     },
     {
      "id": "research",
      "name": "Research",
      "state": "queued"
     },
     {
      "id": "story",
      "name": "Story",
      "state": "next"
     },
     "… 13 stages, the same as in every film list"
    ]
   },
   "wished_date": "2026-12-30",
   "changed": 1798200031.046619,
   "steps": [
    {
     "id": "idea",
     "name": "Your idea",
     "state": "done"
    },
    {
     "id": "start",
     "name": "Create the video",
     "state": "done"
    },
    {
     "id": "script",
     "name": "Screenplay written",
     "state": "now"
    },
    {
     "id": "yes_script",
     "name": "Your yes to the screenplay",
     "state": "next"
    },
    "… 7 steps in all"
   ]
  }
 ],
 "aside": [],
 "needed": [],
 "options": {
  "shows": [
   {
    "id": "animals",
    "name": "Animal story"
   },
   {
    "id": "potta_man",
    "name": "Potta Man"
   },
   {
    "id": "explainers",
    "name": "Explainer"
   },
   {
    "id": "movie_reviews",
    "name": "Movie review"
   },
   {
    "id": "encounter",
    "name": "The Encounter guest"
   },
   {
    "id": "news",
    "name": "News tip"
   },
   {
    "id": "brand",
    "name": "Brand video"
   },
   {
    "id": "help",
    "name": "Help me choose"
   }
  ],
  "follow": [
   {
    "id": "exact",
    "name": "Exactly my story"
   },
   {
    "id": "mine",
    "name": "My idea, you write it"
   },
   {
    "id": "spark",
    "name": "Only a spark"
   }
  ],
  "movie_kinds": [
   {
    "id": "public",
    "name": "Public Talk"
   },
   {
    "id": "mine",
    "name": "My Review"
   },
   {
    "id": "sunday",
    "name": "Sunday special"
   }
  ],
  "files": {
   "accept": [
    ".png",
    ".jpg",
    ".jpeg",
    ".pdf",
    ".txt",
    ".md",
    ".webm",
    ".m4a",
    ".mp3",
    ".wav"
   ],
   "most": 20,
   "mb": 20,
   "voice_mb": 40,
   "voice_ready": true
  }
 }
}
```
A card in `drafts`, `made` and `aside` has the same first fields as one idea. For a film, `journey` is the one of every film list.

## States
| `state` | `sentence` |
| --- | --- |
| `draft` | Saved as a draft. |
| `versions_working` | The crew is thinking of 3 versions. It takes a few minutes. Or: Claude is at its limit. Your 3 versions start by themselves at 21:40. |
| `versions_ready` | 3 versions are ready. |
| `aside` | Set aside. Nothing is lost. |
| `starting` | The video is being started. |
| `handed_over` | Your review draft is on the movie page. / The Encounter is preparing the week of 2026-12-28 with your wish. / A draft brand request was made from your idea. / Your tip is saved. |
| `writing` | The crew is writing your story. |
| `script_wait` | The screenplay of your idea is ready. |
| `making` | You approved the screenplay. The film is being made. |
| `film_wait` | The film of your idea is ready. |
| `ready` | Ready in the release folder. It is not posted: no account is connected yet. |
| `posted` | Posted. |
| `stopped` | The work stopped, with the reason. |
| `rejected` | You rejected this film. Your idea is still here. |
| `on_hold` | This film is on hold. |

`directions.state`: `none`, `queued`, `working`, `ready`, `failed`. A file's `state`: `queued`, `done`, `failed`; its `sentence` can be shown as it is.

## What Create the video does
- Animal story, Potta Man, explainer: a film, a calendar row and its details, and the writing starts. The planned film of that day moves to the next free day. A film whose script he approved never moves.
- An explainer idea becomes 3 linked episodes. The first one starts now. The daily plan makes the other two after the first script is written, with his idea in the writer's hands again. While the first explainer topic is still the test, a new idea is blocked and stays saved.
- Movie review: Public Talk and Sunday special start a script. My Review opens a review draft with his text; he chooses the level and submits it there (`link`).
- The Encounter: the guest is a wish for the week. That wing brings five guests with sources, and he picks. A living guest must agree first.
- Brand: a draft brand request with his text and files (`link`). The brand's approvals stay.
- News tip: saved as a lead. The News Desk does not search for tips yet, and its rule about sources stays.
- After the start, details are changed under `can.change_details`.
- A picture he adds is not shown in the film. The writer reads only the note under it, so ask him for that note.
