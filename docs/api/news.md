# News Desk: picture posts, bulletins, feeds, channels

Code: `news/api.py`. Times are seconds since 1970 unless a line says otherwise. Show them in India time. Errors come as `400 {"detail": "one plain sentence"}`.
What the owner decides here: for a picture post nothing, he can only pull it back. For a bulletin he can say yes, reject it or write a comment, and he can also do nothing.
**Never write "posted" for something that is only ready.** Always show the sentence in `state` (posts) or `say` (bulletin), do not make one from the code word.

## GET /api/news
Everything for the page in one answer.
```json
{"bulletin": {"...": "as GET /api/news/bulletin"}, "posts": {"...": "as GET /api/news/posts"}, "channels": [{"...": "as GET /api/news/channels"}],
 "clock": {"next": 1798255800.0, "list_closes": 1798246800.0, "script_by": 1798249500.0, "email_by": 1798252200.0, "final_by": 1798252200.0},
 "stories": [{"id": 587, "title": "కాసేపట్లో భారత్ vs శ్రీలంక రెండో టీ20.. ప్లేయింగ్ XI, పిచ్ రిపోర్ట్ ఇదే!", "area": "world", "status": "verified", "updated": 1798105980.0,
   "sources": [{"outlet": "Vaartha", "title": "నేడు భారత్, శ్రీలంక మధ్య రెండో టీ20", "link": "https://vaartha.com/sports/...", "at": 1798080364.0, "official": false}]}],
 "drafts": [],
 "feeds": [{"outlet": "PIB", "address": "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3", "group": "Government of India", "works": true, "checked": 1798109332.28, "note": "Gives no times. The time we first see an item is used"},
           {"outlet": "NITI Aayog", "address": "https://www.niti.gov.in/rss.xml", "group": "Government of India", "works": false, "checked": 1798215600.0, "note": "Off. Copyright policy: reproduction only after permission by mail"}]}
```
- `clock` in this example: out at 9:00 am, the list closes 6:30, script by 7:15, emailed by 8:00.
- `stories`: what the desk has seen in the last 36 hours, at most 60. `status`: `watching` (not enough sources yet), `verified`, `blocked` (not one of our subjects, or careful), `waiting`, `published`.
- `drafts`: news that waits for the owner, in the shape of any film in the list.
- `feeds`: `works: false` has two reasons. The note begins with "Off." when we do not use the feed on purpose (its terms, or it has no feed). Any other note is a fault right now. `checked` is the last time it was asked. For the health line count the ones that work, and show the faults first.

## GET /api/news/posts
The picture posts of today, the newest first.
```json
{"today": [{"id": 1, "title": "పొగమంచుతో తొమ్మిది రైళ్ల రాకపోకలకు బ్రేక్", "area": "telangana", "status": "in_reserve", "state": "Ready, waiting for accounts", "why": "", "at": 1798214631.75,
   "steps": [{"id": "checked", "name": "Facts checked", "state": "done"}, {"id": "written", "name": "Written in three languages", "state": "done"}, {"id": "made", "name": "Six pictures made", "state": "done"},
             {"id": "ready", "name": "Ready", "state": "done"}, {"id": "posted", "name": "Posted", "state": "now"}],
   "languages": {
     "te": {"text": "పొగమంచుతో తొమ్మిది రైళ్ల రాకపోకలకు బ్రేక్\n\n▸ పొగమంచు వల్ల 9 రైళ్లు ఆగాయి.\n▸ ఇవి కాజీపేట దగ్గర ఆగాయి.\n▸ ఈ విషయం రైల్వే చెప్పింది.\n▸ కాజీపేట వరంగల్ దగ్గర ఉంది.\n▸ పొగమంచు తగ్గాకే రైళ్లు కదులుతాయి.\n\nఆధారం: UNI, The New Indian Express\n\n#పొగమంచు #రైళ్లు #వరంగల్ #Kazipet #TeluguNews\n",
            "16:9": "/files/films/1/post_r3/Telugu/wide 16x9.png", "9:16": "/files/films/1/post_r3/Telugu/tall 9x16.png"},
     "hi": {"text": "कोहरे से नौ ट्रेनें रुकीं\n\n▸ कोहरे से 9 ट्रेनें रुकीं।\n▸ ये काज़ीपेट के पास रुकीं।\n▸ यह रेलवे ने बताया।\n▸ काज़ीपेट वारंगल के पास है।\n▸ कोहरा कम होने पर ट्रेनें चलेंगी।\n\nस्रोत: UNI, The New Indian Express\n\n#कोहरा #ट्रेन #वारंगल #Kazipet #HindiNews\n",
            "16:9": "/files/films/1/post_r3/Hindi/wide 16x9.png", "9:16": "/files/films/1/post_r3/Hindi/tall 9x16.png"},
     "en": {"text": "Fog stops 9 trains\n\n▸ Fog held up 9 trains.\n▸ They stood close to Kazipet.\n▸ The railway said so.\n▸ Kazipet is next to Warangal.\n▸ They move once it clears.\n\nSource: UNI, The New Indian Express\n\n#Fog #Trains #Warangal #Kazipet #TelanganaNews\n",
            "16:9": "/files/films/1/post_r3/English/wide 16x9.png", "9:16": "/files/films/1/post_r3/English/tall 9x16.png"}},
   "folder": "/.../data/release/2026-12-25_1_te", "links": ["UNI: https://example.in/uni", "The New Indian Express: https://example.in/tnie_tg"],
   "checks": [{"check": "size", "ok": true, "value": "3 languages, each 1920 x 1080 and 1080 x 1920"}, {"check": "picture drawn", "ok": true, "value": "all six"}],
   "photo": null, "can_pull_back": true, "needs_you": "", "next": "Post it by hand from its folder. When Instagram is connected, it goes out by itself."}],
 "left_out": [{"id": 7, "title": "...", "state": "Stopped by a check", "why": "the reason in one sentence"}],
 "ready": 1, "good_stories_waiting": 0, "next_at": 1798216200.0,
 "note": "Every hour the most important new story becomes one post. No approval is needed. Nothing is posted by the program while no account is connected."}
```
(The example is a test story. The addresses `example.in` are invented.)
- `text` is ready to paste, line breaks included. One copy button for each language is enough.
- File addresses contain spaces: encode them before use.
- `languages` is `{}` until the pictures are made, and for posts from before 25 December. `photo` is `null` or `{"name", "credit", "page"}`; show the credit.
- `next_at`: the next full hour. An hour without a good story has no post, and that is right.
- `area`: `andhra`, `telangana`, `central`, `india`, `world`.
- A step's `state`: `done`, `now`, `next`, `stopped`.

| `status` | `state` |
| --- | --- |
| `planned` | Next in line |
| `writing` | Being written and checked |
| `producing` | The pictures are being made |
| `final_wait` | Waiting for you |
| `in_reserve` | Ready, waiting for accounts |
| `released` | Posted (only after somebody marked it as posted) |
| `expired` | Left out |
| `rejected` | Pulled back |
| `blocked` | Stopped by a check |

## GET /api/news/posts/{id}
One post in the same shape. `400` for a bulletin or an unknown number.

## GET /api/news/bulletin
The next bulletin. This is the true answer today:
```json
{"name": "Morning bulletin", "covers": "9 pm to 9 am", "id": null, "goes_out_at": 1798255800.0, "email_by": 1798252200.0, "list_closes": 1798246800.0, "decide_until": 1798255800.0, "anchor_ready": false,
 "state": "stopped", "say": "The bulletin is stopped: there is no anchor video yet in which the head, the body and the hands move like a real person. The picture posts go on as usual.",
 "needs_you": "", "next": "The hourly picture posts go on. The next try is for the bulletin after this one.",
 "steps": [{"id": "list", "name": "Stories chosen", "state": "stopped"}, {"id": "script", "name": "Script checked", "state": "next"}, {"id": "film", "name": "Film made", "state": "next"},
           {"id": "checks", "name": "Anchor and copyright checked", "state": "next"}, {"id": "you", "name": "Emailed to you", "state": "next"}, {"id": "out", "name": "Goes out", "state": "next"}],
 "stories": [], "candidates": [], "video": null, "checks": [], "text": "", "folder": null, "last": null}
```
`candidates` (only while there is no film): good stories so far, `[{"id", "title", "area", "score"}]`.

When a film exists (`id` is a number), these are filled. An invented example that waits for him:
```json
{"id": 90, "state": "final_wait", "say": "The film is ready and waits for your answer.", "needs_you": "Approve it, reject it or write a comment. You may also do nothing.", "next": "If you do not answer, it goes out at 9:00 am.",
 "version_id": 141, "has_script": true, "video": {"16:9": "/files/films/90/bulletin_r1_16x9.mp4", "9:16": "/files/films/90/bulletin_r1_9x16.mp4"},
 "stories": [{"part": "main", "seconds": 70, "id": 511, "title": "...", "area": "central"}], "timeline": [{"shot": 1, "t0": 0, "t1": 24.6, "part": "opening", "story": 0}], "text": "words for the post",
 "checks": [{"check": "anchor", "ok": true, "value": "..."}, {"check": "copyright", "ok": true, "value": "..."}], "how": "",
 "last": {"id": 88, "title": "...", "due": "2026-12-25 21:00", "state": "Ready, waiting for accounts", "why": "", "how": "It went out by the time rule: no answer by its time"}}
```
`timeline`: seconds from the start; `story` is the id in `stories`, 0 for the greeting and the goodbye. It can be empty.

| `state` | `say` |
| --- | --- |
| `stopped` | The bulletin is stopped: there is no anchor video yet ... |
| `planned` | The stories are collected until 6:30 am. |
| `no_stories` | There are fewer than three good stories, so there is no bulletin this time. |
| `writing` | The script is being written and checked. |
| `script_wait` | The script did not pass its news checks by itself. |
| `producing` | The film is being made. |
| `final_wait` | The film is ready and waits for your answer. After a comment of his: The changed film is ready. (It then needs his yes.) |
| `approved` | Ready. |
| `in_reserve` | Ready, waiting for accounts. |
| `released` | Posted. |
| `rejected` | You stopped it. It does not go out. |
| `expired` | It was left out. {why} |
| `blocked` | {why it stopped} |

`how`: who let it out. `You approved it`, `It went out by the time rule: no answer by its time`, or empty. Never show the time rule as his approval.
**The time rule:** no answer by 9 means that it goes out, but only with a passed anchor check and a passed copyright check. After a rejection or a comment only his yes counts. A film that was ready late gives him at least 30 minutes. After 3 hours it is old news and is left out.

## GET /api/news/channels
```json
{"channels": [{"id": "instagram", "name": "Instagram", "connected": false, "note": "Instagram is not connected yet. Posts stay ready in their folder."},
              {"id": "youtube", "name": "YouTube", "connected": false, "note": "YouTube is not connected yet. Posts stay ready in their folder."}]}
```

## Buttons
| Button | Call | Answer |
| --- | --- | --- |
| Open folder | `POST /api/news/{id}/open`, no body | `{"ok": true, "folder": "..."}`. Opens the Finder of the Mac that runs the app |
| Pull back | `POST /api/films/{id}/pull_back` | as for any film. Only while `can_pull_back` |
| Mark as posted | `POST /api/films/{id}/posted` | as for any film. After he posted it by hand |
| Yes, comment, reject on a bulletin | `POST /api/films/{id}/decision` with `version_id` | as for any film |
| Post now | `POST /api/news/{id}/post/{channel}` | Today always `400 {"detail": "Instagram is not connected yet, so nothing was posted. The item is ready in its folder."}`. Do not show this button while `connected` is false |
