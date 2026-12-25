# Post pack

Everything needed to post a finished film by hand. The app posts nothing. Refusals are status 400 with `{"detail": "one plain sentence"}`. Show the sentence as it is. Times (`since`, `at`, `posted_at`) are Unix seconds, dates are `YYYY-MM-DD`, some with ` HH:MM`. File paths open under `/files/<path>`. In the examples long lists are cut to two entries, and `"..."` stands for more.

`journey` is the same everywhere: `sentence` (where it stands), `needs` (what the owner does now, empty if nothing), `then` (what comes next and when), `stages` with state `done`, `now`, `queued`, `next`, `waiting`, `ready`, `blocked`, `later`, `skipped` or `ended`.

## GET /api/packs
```json
{
 "what": "Every finished film with all it needs to be posted.",
 "packs": [
  {
   "film": {
    "id": 1,
    "title": "Shampoo sachet",
    "show": "grey",
    "status": "in_reserve",
    "due": "2026-12-27",
    "language": "te"
   },
   "state": "ready",
   "sentence": "Ready to post by hand.",
   "next": "Post it by hand, then press Posted. It comes back in 10 days with a new hook.",
   "cover_text": "సాచెట్‌లో షాంపూ ఎందుకు?",
   "clips": 0,
   "hook": 0,
   "cover": "release/2026-12-27_1_te/post pack/cover 9x16.png",
   "title": "రెండు రూపాయల సాచెట్‌లో షాంపూ ఎందుకు వస్తుంది?"
  }
 ]
}
```

Here `clips` is a number.

## GET /api/pack/<film id>?hook=1
Without `hook` it gives the pack in use.
```json
{
 "what": "Everything you need to post this film by hand. Nothing is posted by the app.",
 "film": {
  "id": 1,
  "title": "Shampoo sachet",
  "show": "grey",
  "status": "in_reserve",
  "due": "2026-12-27",
  "language": "te"
 },
 "state": "ready",
 "sentence": "Ready to post by hand.",
 "next": "Post it by hand, then press Posted. It comes back in 10 days with a new hook.",
 "journey": "see above",
 "hook": 0,
 "in_use": true,
 "hooks": [
  {
   "number": 0,
   "te": "Rendu rupayala sachet lo shampoo enduku vastundi?",
   "te_script": "రెండు రూపాయల సాచెట్‌లో షాంపూ ఎందుకు వస్తుంది?",
   "en": "Why does shampoo come in a two rupee sachet?",
   "best": true,
   "made": true
  },
  {
   "number": 1,
   "te": "Shop lo adi danda laga vellaadutundi",
   "te_script": "షాప్‌లో అది దండలా వేలాడుతుంది",
   "en": "In the shop it hangs like a garland",
   "best": false,
   "made": false
  }
 ],
 "copy": [
  {
   "id": "title",
   "name": "Title",
   "text": "రెండు రూపాయల సాచెట్‌లో షాంపూ ఎందుకు వస్తుంది?",
   "length": 45,
   "limit": 100,
   "counted_in": "letters",
   "yours": false
  },
  {
   "id": "summary",
   "name": "Short summary",
   "text": "బాటిల్ కొనడం చాలా మందికి కష్టం, చిన్న ప్యాకెట్ అందరూ కొంటారు. షాంపూ సాచెట్ వెనక ఉన్న ఈ సంగతి చెప్పే ఫిల్మ్.",
   "length": 107,
   "limit": 300,
   "counted_in": "letters",
   "yours": false
  }
 ],
 "cover_text": "సాచెట్‌లో షాంపూ ఎందుకు?",
 "files": {
  "covers": {
   "9:16": "release/2026-12-27_1_te/post pack/cover 9x16.png",
   "16:9": "release/2026-12-27_1_te/post pack/cover 16x9.png"
  },
  "clips": [],
  "note": ""
 },
 "films": {
  "9:16": "films/1/film_r1.mp4",
  "16:9": "films/1/wide_r1.mp4",
  "note": ""
 },
 "clips": [],
 "clips_note": "Clips are only cut from long films.",
 "settings": {
  "ai_label": {
   "on": false,
   "must": false,
   "why": "Drawn 3D characters usually do not need the label."
  },
  "paid": {
   "on": false,
   "must": false,
   "why": "No brand paid for this film."
  }
 },
 "credits": [],
 "credits_note": "No outside picture was noted for this film.",
 "folder": "/…/data/release/2026-12-27_1_te",
 "made_for_version": 2,
 "outdated": false
}
```

- `copy` has, in this order: `title`, `summary`, `youtube`, `youtube_shorts`, `instagram`, `facebook`, `hashtags`. Each has its own Copy button: copy `text` as it is, hashtags are already inside. `yours` means the owner wrote it.
- `length` and `limit` are counted in `counted_in`. YouTube descriptions are counted in bytes, and a Telugu letter takes three.
- `films`: a missing shape is `null`, and `note` says so.
- `clips`: `{"file": "release/…/clip 1.mp4", "hook": "…", "why": "Strong end.", "seconds": 28.0, "t0": 14.0, "t1": 42.0, "first_line": 2, "last_line": 3}`. Only for bulletins, movie films, The Encounter and brand films over 60 seconds. `clips_note` explains an empty list.
- `settings.must`: the switch is on and cannot be switched off; show `why`.
- `part`: explainers only: `{"number": 1, "of": 3, "topic": "…"}`, otherwise `null`. The title ends with `భాగం 1/3`, and every caption names the part to watch next.
- `only_on`: the platforms a living guest agreed to, or `null` for no limit. Show only those.
- `must_stand_with_it`: the paid promotion words of a brand film. They are already in every caption; an owner's own caption must keep them.
- `outdated`: a newer film version was approved and this pack was made for the old one.
- `folder`: the place on the Mac.

## POST /api/pack/<film id>
`{"hook": 0, "texts": {"title": "My title", "hashtags": ["#Rain"], "cover": "Three words"}, "settings": {"ai_label": true}}`. All parts are optional, `hook` too. His text is used as it is; only a platform limit refuses it. A new `cover` text draws both covers again (about five seconds).

## POST /api/pack/<film id>/again
`{"hook": 0, "reset": ["title"]}` writes it again. His own texts stay, except the ones in `reset`.

## POST /api/pack/<film id>/hook
`{"hook": 2}` uses another hook, with its own cover and captions. If it was not made yet the answer has state `waiting`: ask again every few seconds.

## States
| State | Sentence |
| --- | --- |
| `none` | The pack is made after you approve the film. |
| `waiting` | The texts, covers and clips are being made. Or: Waiting for the Claude limit. |
| `ready` | Ready to post by hand. |
| `failed` | The pack could not be made, with the reason. Offer Write again. |

Posted is `POST /api/films/<film id>/posted`. It sets the first re-release 10 days later.

## What the owner decides
Which hook, his own words, the two labels, and when he posts it.
