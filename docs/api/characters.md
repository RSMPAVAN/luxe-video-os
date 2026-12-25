# API: Character library

Every address starts with `/api`. A refusal is status 400 with `{"detail": "one plain sentence"}`. Pictures open under `/files/<path>`.

**Page:** `#/characters`. Our eight characters, and each brand's own, always apart. **What the owner decides:** yes or no to each character sheet. A sheet without his yes cannot be used in a brand film.

## `GET /characters`
```json
{"ours": [{"id": "potta_man", "name": "Potta Man", "brand_id": null, "ours": true, "kind": "person", "nature": "Was hurt by how society treated him, and now answers it with calm satire. …", "wants": "To stand with the hurt person",
   "look": "Chill Bro: gold shades, full beard, yellow hoodie …", "voice": "gem_potta", "shows": "Potta Man", "picture": "characters_library/potta_man/6b5122c3145d4d07852c1cf4.png",
   "state": "open_point", "state_text": "Something on the sheet must change first.", "usable": false, "need": "Add a corrected sheet.", "next": "After your yes to the sheet, this character can be used.",
   "open_point": "The back of his hoodie still says \"DIET STARTS TOMORROW\". It must say \"COMING SOON BY RTC BUS\" before episode 1.", "notes": [],
   "steps": [{"id": "sheet", "label": "Character sheet", "who": "You", "state": "now"}, {"id": "yes", "label": "Your yes", "who": "You", "state": "next"}, {"id": "ready", "label": "Ready to use", "who": "The crew", "state": "next"}],
   "sheets": [{"id": 5, "path": "characters_library/potta_man/6b5122c3145d4d07852c1cf4.png", "state": "waiting", "problem": "The back of his hoodie …", "words": "", "at": 1798199671.9, "decided_at": null}]}],
 "brands": [{"brand_id": 1, "brand": "Test Pet Foods", "characters": []}],
 "waiting": [{"wing": "characters", "title": "Character sheet: Dog", "what": "Look at the sheet and say yes or no.", "link": "#/characters", "since": 1798199671.5}],
 "rule": "A brand's characters are only ever used for that brand."}
```
Order of `ours`: Dog, Cat, Cow, Buffalo, Potta Man, Movie reviewer, News anchor, Nithya. `sheets`: newest first. `picture`: the approved sheet, otherwise the newest, or null. While a newer sheet waits, the approved one stays in use (`usable` stays true).

| `state` | Sentence |
| --- | --- |
| `no_sheet` | There is no character sheet yet. |
| `waiting` | The sheet waits for your yes. |
| `open_point` | Something on the sheet must change first. |
| `approved` | Approved. This character can be used. |
| `rejected` | You rejected this sheet. A new one is needed. |

## The other addresses
| Address | Send | Notes |
| --- | --- | --- |
| `GET /characters/{id}` | | The same card and `sheet_order`: the text to copy into a picture tool to make the sheet |
| `POST /characters` | `{"brand_id": 1, "name": "Fizz", "nature": "cheeky", "wants": "to be opened", "look": "a small green drop with sunglasses", "voice": "gem_young_man"}` | New character of a brand. Name, nature and look are needed. Put its `id` into the request's `characters` |
| `POST /characters/{id}` | any of name, kind, nature, wants, look, voice | Only for a brand's character. Ours keep their nature |
| `POST /characters/{id}/sheet` | multipart: `file` (PNG or JPG, 25 MB) | For Potta Man also `hoodie_changed: true`, a tick box: "The back says COMING SOON BY RTC BUS" |
| `POST /characters/{id}/decision` | `{"sheet_id": 5, "decision": "approve", "words": ""}` | `approve` or `reject`, only for the newest sheet |

All answer with the card.
