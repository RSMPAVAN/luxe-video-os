# API: Brand studio (request and story builder)

Every address starts with `/api`. A refusal is status 400 with `{"detail": "one plain sentence"}`. Times (`at`, `since`, `made_at`, `changed_at`) are Unix seconds, dates are `YYYY-MM-DD`.
Pictures open under `/files/<path>`. Rules: `luxe/wings/brand_data.py` (database), `luxe/wings/brand_rules.py` (script).

**Pages:** `#/brand` (list), `#/brand/<id>` (form and its way), `#/story/<id>` (story builder). Both detail pages read the same address.
**What the owner decides here:** accept or decline, one of 3 ideas, what the brand answered (with their email), and that the film was delivered or posted. Script and film themselves are approved on the film page (`film.link`), like every film.
**Say this plainly on the page:** `only_here`. A brand cannot open the app. The owner fills in the form for them, or sends the blank form.

## The list: `GET /brand/requests`
```json
{"requests": [{"id": 1, "brand_id": 1, "brand": "Test Pet Foods", "product": "Bow Bites", "style": "animals", "deadline": "2027-02-01", "picture": "brands/1/1/88fd397f64b9a1edbcf78d9e.png",
   "film_id": null, "changed_at": 1798199687.4, "since": 1798199687.4, "state": "story_choose", "text": "3 ideas are ready.", "need": "Choose one idea.", "next": "Then the script is written by itself.",
   "steps": [{"id": "form", "label": "The request", "who": "You", "what": "The form is filled in for the brand.", "state": "done"}]}],
 "brands": [{"id": 1, "name": "Test Pet Foods"}],
 "only_here": "This app answers only on your Mac, so a brand cannot open this form. Fill it in for them, or send them the blank form and copy their answers here.",
 "rounds": "Not decided yet: how many free rounds of changes a brand gets. The rounds are counted, nothing is blocked."}
```
`picture`: logo first, then photo, or null. `need`: what the owner must do, empty when he can wait. `next`: what happens after that. `steps`: always the 10 steps, `state` is `done`, `now` or `next`: form, accept, story, script, script_owner, script_brand, making, film_owner, film_brand, out.

## One request: `GET /brand/requests/{id}`
Everything of the list, and:
```json
{"form": {"business_type": "Food", "contact": "Ravi", "email": "ravi@example.com", "product": "Bow Bites", "main_points": "Dry food for dogs.\nMade in Guntur since 2015.", "context": "A small everyday joy for dogs.",
   "audience": "Families with dogs", "style": "animals", "moods": ["Funny"], "must_say": ["Made in Guntur"], "never_say": ["cheap"], "length": 45, "language": "te", "deadline": "2027-02-01",
   "place": "", "props": "", "music": "", "elements": "", "story_mode": "ours", "story_text": "", "rerelease": false, "posted_by": "luxe"},
 "characters": ["cards as in characters.md"],
 "files": [{"id": 1, "kind": "photo", "kind_text": "Product photo", "name": "pack.png", "size": 1717, "note": "front of the pack", "path": "brands/1/1/88fd397f64b9a1edbcf78d9e.png", "download": "/api/brand/files/1", "text_read": false, "at": 1798199672.4}],
 "missing": [{"field": "deadline", "text": "Please add the deadline."}],
 "advice": ["No photo or logo is uploaded. The film will not show the product, because the crew never draws it."],
 "ideas": {"state": "ready", "pick": null, "note": "", "error": "", "options": [{"title": "Cat Signs For It", "hook": "Cat sits on a parcel, eyes half closed.", "story": "Dog wants the Bow Bites under Cat, and Cat wants respect.",
   "ending": "They eat side by side.", "why_it_holds": "One clear question runs through it: what will make Cat move?", "risk": "Cat may look mean if the teasing runs long."}]},
 "film": {"id": 41, "title": "Test Pet Foods: Cat Signs For It", "status": "script_wait", "due": "2027-02-01", "link": "#/film/41"},
 "script": {"id": 90, "number": 1, "path": "films/41/script_v1.json", "made_at": 1798200000.0}, "final": null,
 "rounds": {"used": 0, "free": null, "decided": false, "text": "Not decided yet: …"},
 "answers": [{"id": 1, "what": "script", "answer": "yes", "version_id": 90, "file_id": 2, "who": "Ravi", "words": "", "at": 1798201000.0}],
 "paid_promotion": true, "why": "", "made_at": 1798199671.0, "changed_at": 1798199687.4}
```
`missing`: stops Submit. `advice`: only good to know. `path` of a file is null for documents and emails; use `download` (it is always saved, never opened in the app). `text_read`: the app could read the document (Word and text files; PDF never). `film`, `script`, `final` are null until they exist.

### The states
| `state` | Sentence (`text`) | What he does (`need`) |
| --- | --- | --- |
| `draft` | This request is a draft. | Fill in the form and submit it. |
| `submitted` | This request waits for your answer. | Accept or decline it. |
| `declined` | You declined this request. | |
| `story_wait` | The crew is thinking of 3 ideas. | |
| `story_choose` | 3 ideas are ready. | Choose one idea. |
| `story_failed` | The ideas could not be made. (and why) | Press Try again. |
| `story_cast` | A character of this story has no approved sheet. | Approve the character sheet, then Start the script. |
| `script` | The script is being written. | |
| `script_owner` | The script waits for you. | Read the script and decide. |
| `script_brand` | The brand has the next word on the script. | Send them the script and upload their answer. |
| `making` | The film is being made. | |
| `film_owner` | The film waits for you. | Watch the film and decide. |
| `film_brand` | The brand has the next word on the film. | Send them the film and upload their answer. |
| `ready_luxe` | Everyone said yes. The film is ready to post. | Post it by hand as a paid promotion, then press Posted. |
| `ready_brand` | Everyone said yes. The film is ready for the brand. | Send the film to the brand, then press Delivered. |
| `delivered`, `posted` | The film was delivered to the brand. / You marked this film as posted. | |
| `blocked` | The work stopped. (and why) | Read why it stopped. |
| `rejected` | You rejected this film. | Change the request to start again, or leave it. |

## What the form offers: `GET /brand/options`
```json
{"business_types": ["Food", "Clothing", "Hospital", "School", "Real estate", "App", "Local shop", "Other"],
 "styles": [{"id": "podcast", "name": "Podcast with Nithya", "example": "Nithya talks with a Sprite bottle, a Nokia mobile or an iPhone", "cast": ["nithya"]}],
 "moods": ["Funny", "Emotional", "Informative", "Premium"], "lengths": [30, 45, 60], "languages": [{"id": "te", "name": "Telugu"}], "language_note": "Telugu only for now. English starts once Telugu works well.",
 "story_modes": [{"id": "theirs", "name": "The brand's own story"}, {"id": "ours", "name": "Our story", "note": "You get 3 ideas to choose from."}, {"id": "both", "name": "Both combined", "note": "3 ideas that build on the brand's story."}],
 "file_kinds": [{"id": "photo", "name": "Product photo"}], "only_here": "…", "rounds": "…"}
```
Styles: podcast, animals, potta_man, explainer, new, mix. `cast`: characters to select at once with this style. File kinds: photo, logo, frame (must be shown exactly), brochure, document, email.
Story builder, six steps on the same fields: 1 `business_type`, 2 `style`, 3 `characters` (or a new one, see characters.md), 4 `product`, `place`, `props`, `music`, `elements` and files, 5 `story_mode`, `story_text`, 6 Submit.

`GET /brand/blank-form` gives `{"text": "…", "only_here": "…"}` to copy; `GET /brand/blank-form.txt` saves the same text as a file.

## Buttons
All answer with the whole request as above, except where noted.

| Address (`POST /brand/requests…`) | Send | Notes |
| --- | --- | --- |
| *(nothing more)* | `{"brand": "Test Pet Foods"}` or `{"brand_id": 1}` | New draft. The same brand is found by its name |
| `/{id}` | any form fields, also `brand`, `characters: ["dog", "cat"]` | Saves while he types: send only what changed. Answer: `{"text": "Saved.", "restarts": "", "request": {…}}` |
| `/{id}/files` | multipart: `file`, `kind`, `note` | Answer: `{"file_id": 2, "request": {…}}` |
| `/{id}/files/{file id}/take_out` | `{}` | Off the list, the file is kept |
| `/{id}/submit`, `/{id}/accept` | `{}` | Accept starts the work by itself |
| `/{id}/decline` | `{"why": "No time this month"}` | Also stops a running film |
| `/{id}/reopen` | `{}` | Submitted or declined becomes a draft again |
| `/{id}/idea` | `{"pick": 2}` | 1, 2 or 3. The script starts |
| `/{id}/new_ideas` | `{"note": "funnier"}` | Also the Try again button |
| `/{id}/start` | `{}` | Only in `story_cast`, after the sheet is approved |
| `/{id}/answer` | `{"what": "script", "answer": "yes", "file_id": 2, "who": "Ravi"}` | See below |
| `/{id}/deliver` | `{"how": "posted"}` or `{"how": "delivered"}` | `posted` if `posted_by` is luxe, else `delivered` |

**After he accepted**, saving changes can start work again: `restarts` is empty, `form` (something is missing), `story` (3 new ideas or a sheet) or `script`. Tell him before he saves: a change of anything but contact, email, deadline, re-release and who posts makes a new script, and both yeses are needed again. Nothing old is deleted.

**The brand's answer.** `what`: `script`, `final` or `rerelease`. `answer`: `yes`, `changes` (script and final) or `no` (only rerelease).
- A yes needs `file_id` of an uploaded file of the kind `email` (eml, pdf, png, jpg, txt), uploaded after this version was made.
- Changes need `words`. For the film add `"changes_words": false` if only pictures or sound change: then the script and its yeses stay. Each one counts in `rounds.used`.
- It is refused before the owner's own yes: "It is not the brand's turn: you approve first, then the brand."

`GET /brand/requests/{id}/for_the_brand`: the script as an email he sends himself, after his own yes. Nothing is sent by the app.
```json
{"to": "ravi@example.com", "subject": "Script for your yes: Cat Signs For It", "version": 1, "text": "Hello Ravi,\n\nthis is the script of your film, version 1. …"}
```

## Upload limits
PNG and JPG up to 25 MB; PDF, Word (docx), text and email files up to 20 MB; 60 files for one request. SVG is refused because it can hold a program: ask for the logo as PNG.
