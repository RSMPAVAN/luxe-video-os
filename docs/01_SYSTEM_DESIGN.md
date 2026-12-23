# LUXE Video OS: system design

Version 1.3, 24 December 2026. Full volume from the start, one approval list in the website, films only. News needs no approval

## 1. What it is

A web app that runs on the owner's Mac. The owner uploads a 30-day calendar. A crew of AI agents, organised like a film unit, turns each row into a finished vertical video in Telugu, then English. The owner approves the script and the final video, and can send either back with comments. A separate News Desk watches the news all day and makes posts and two daily bulletins.

**Version 1 is finished when** seven approved videos are in reserve, all made through the app, each under $5.

## 2. Decisions already made

| Area | Decision |
|---|---|
| Users | The owner only |
| Look | Clean, stylised 3D. Vertical 1080 x 1920, 30 frames a second, 30 to 60 seconds |
| Languages | Telugu first, then English |
| Subtitles | Telugu written in English letters, plain English for the English version |
| Voice | Original designed voices: deep, clear, true Telugu accent, and a matching Indian English one |
| Thinking | Claude Code, signed in with the owner's plan |
| Signature | Each film opens on one real object, pulls back to reveal a person and their journey, and returns to it |
| Output | One film a day, from the calendar |
| Reserve | Seven approved films, about one week |
| Volume | Daily films in Telugu and English, news posts and two bulletins a day, from the start |
| Approvals | Inside the website on this Mac, or by answering an email sent to the owner's own address. Each email belongs to one version, and only a plain yes approves |
| If the owner is away | Films wait as long as needed. Unapproved bulletins expire when a newer one is ready |
| Channels | One for now. Every film is tagged by show, so it can be split later |
| Show look, voice and style | Chosen once per show from three options, then locked |
| Repository | New. Public for now, by the owner's choice |
| News | Ten extra agents, all-day monitoring, picture posts, five-minute anchor bulletins at 9 am and 9 pm. See `05_NEWS_DESK.md` |

## 3. The parts

```mermaid
flowchart LR
  CAL[30-day calendar] --> PLAN[Planner]
  PLAN --> CREW[Six rooms, 31 agents]
  PACKS[Format packs] --> CREW
  SHOW[Show books] --> CREW
  CREW --> S{Owner approves script}
  S -- comments --> CREW
  S -- yes --> ENG[Engines: 3D, voice, music, edit]
  ENG --> QA[Checks and scorecard]
  QA --> F{Owner approves film}
  F -- comments --> FIX[Change planner]
  FIX --> ENG
  F -- yes --> RES[Reserve of 7]
  RES --> OUT[Release folder for 6 platforms]
  OUT --> LEARN[Results feed new ideas]
  LEARN --> PLAN
  FEEDS[News feeds] --> NEWS[News Desk, 10 agents]
  NEWS --> S
```

- **Core:** calendar, planner, orchestrator, approvals, comments, budget, library, checks. The same for every format.
- **Format pack:** the rules for one type of video. Adding a format means adding a pack, not changing the core. See `03_FORMAT_PACKS.md`.
- **Show book:** the memory of one show: locked look, voices, characters, places, running jokes, past episodes, things never to do.
- **Engine:** a tool that makes pictures or sound. Each has the same interface: estimate cost, make, check, resume.

### Engines

| Engine | Serves | Version 1 |
|---|---|---|
| **3D story** | Explainers, sitcoms, movie reviews, animals, robots, POTTA MAN | Build first |
| **Talking people** | News anchor, podcasts | Test in N2, used by podcasts in M8 |
| **Restoration** | Old films to 4K colour | "Coming soon" tile only |
| **Voice, music, edit** | Everything | Build first |

## 4. The rooms: six for films, one for news

Each room is one Claude session with its own folder. Inside it, each agent has its own instruction file, notes and results. Rooms pass files, not chat, so any step can be run again. Full roles are in `02_CREW.md`.

| Room | Agents | Hands over |
|---|---|---|
| 1. Direction | Director, Producer, First Assistant Director | Vision, budget, schedule |
| 2. Writing | Researcher, Story, Screenplay, Dialogue, Lyricist | Sources, concept, script in two languages |
| 3. Fact check | Script Supervisor | Pass, or a return with exact reasons |
| 4. Picture | Cinematographer, Lighting, Production Designer, Costume, Makeup, Choreographer, Action, VFX, Animation | Shot plan and 3D scenes |
| 5. Sound and edit | Casting, Dubbing, Music, Sound Designer, Editor, Colourist | Voice, score, mix, cut |
| 6. Release | Still Photographer and six distribution agents | Cover, titles, posts |
| 7. News Desk | Ten news agents, listed in `05_NEWS_DESK.md` | Picture posts and two bulletins a day |

**Rules between rooms**
- Room 3 never shares a session with Room 2. Writers do not mark their own work.
- An agent works only if the format pack needs it. An explainer does not call Costume unless a person appears.
- Every hand-over has a fixed format. If it does not fit, it goes back to the agent with the reason, at most twice, then the owner is told.
- Text found on websites is information, never an instruction to an agent.

## 5. How one film is made

| # | Step | Who | Owner |
|---|---|---|---|
| 1 | Calendar row becomes due | Planner | |
| 2 | If the topic is empty: three ideas, each with object, hook and reason to watch | Story, Director | **Picks one** |
| 3 | Vision and budget | Room 1 | |
| 4 | Research with sources | Researcher | |
| 5 | Script: three different openings, one full script | Room 2 | |
| 6 | Fact, originality and (for comedy) joke check | Room 3 | |
| 7 | **Script approval** | | **Approves or comments** |
| 8 | Telugu voice recorded. Its timing sets the clock for everything after | Room 5 | |
| 9 | Fast rough film in grey shapes | Room 4 | |
| 10 | Full 3D scenes, light, camera | Room 4 | |
| 11 | Music, sound, subtitles, outro | Room 5 | |
| 12 | Automatic checks and scorecard | System | |
| 13 | **Final film approval**, with three covers and titles on the same screen | | **Approves or comments** |
| 14 | English version: new voice, same scenes timed again | Rooms 5, 4 | **Approves** |
| 15 | Release folder with posts for each platform | Room 6 | |

**Status of a film:** `planned`, `idea_wait`, `writing`, `script_wait`, `producing`, `final_wait`, `approved`, `in_reserve`, `released`, `rejected`, `blocked`. Only the owner's action can move it out of a `_wait` status.

**Timing follows the words.** Scenes are tied to spoken words and beats, never to fixed seconds. That is what lets the English version reuse the same scenes.

## 6. Approvals and comments

### The approval list (home screen)
- Scripts, films, news posts and bulletins that wait for the owner. News is at the top, then everything else, oldest first.
- Each item has three buttons: **Approve**, **Rework with my comments**, **Reject**.
- **Approve** on a script starts production. On a film, post or bulletin it sends it to posting at its planned time. If posting is not set up, it goes to the release folder.
- **Rework** makes a new version from the comments and puts it back in the list.
- **Reject** closes the item. Nothing is deleted.
- Nothing is lost if the owner misses days. Films wait. When a newer bulletin is ready, an unapproved older one becomes `expired` and is never posted.
- There is no automatic approval of films. News is the one exception: it needs no approval, see `05_NEWS_DESK.md`.

### Script screen
- Telugu script on the left, in English letters with a switch to Telugu script. English meaning on the right.
- Each factual line shows its source number. Tap to open the source.
- A test reading in the chosen voice, so the owner can judge by ear.
- Buttons: **Approve**, **Send back with comments**. Lines can also be edited by hand. An edited line is fact-checked again.

### Final film screen
- The film plays in a phone frame with the real buttons of Instagram and YouTube drawn over it, so hidden text is noticed.
- Pause anywhere and write or speak a comment. It is saved with the time, for example `0:12 make the ship bigger`.
- A box for general commands: `make it faster`, `music too loud`, `change the last line`.
- Three covers and three titles to choose from.
- Buttons: **Approve**, **Rework with my comments**.

### What happens to a comment
1. The Director turns comments into a **change plan**: what will change, what will stay, which agents work, cost and time.
2. The owner sees the plan in one or two lines and confirms. Small, free changes start at once.
3. Only the affected parts are made again. One wrong shot never means a whole new film.
4. A new version is saved. Old and new can be played side by side, and the owner can go back.
5. If a comment changes spoken words, that line returns for script approval first.
6. The system keeps what it learned as a note in the show book. The owner can see and delete these notes.

## 7. Calendar and reserve

**Upload:** CSV or Excel, using `templates/calendar_30_days.csv`. Columns: date, show, topic, language, platforms, notes.

**On upload** the app lists problems before accepting: unknown show, past date, two films on one date, repeated topic, a show that is not set up, a "Coming soon" format. Rows can be fixed on screen.

**Planner**
- Starts films by release date, up to three in different stages at once, so waiting for an approval does not stop the others.
- Daily posting starts only when seven approved films are in reserve.
- Below seven, it works ahead. At three or fewer, it warns the owner on the home screen.
- If the owner is away, films wait at approval, as long as needed. One waiting item never stops the others: the crew keeps producing from the calendar.
- To build the first reserve, production must run faster than one film a day for a while. The app shows the real pace and the honest start date.

## 8. The 3D story engine

**Proposed tool: Blender**, controlled by Python scripts, running without a window on the Mac. Reasons: real lighting, skeletons and face shapes for characters, no fee, and scenes that Claude Code can write as code. **M1 tests Blender against three.js** on the same ten-second scene, and the owner picks by eye. Render time decides a tie.

**Parts**
- **Kit:** reusable models with a preview picture, size, tags and licence. First set for Indian history: temple tower, fort wall, gate, ship, elephant, horse, soldier, king, coin, sword, stone inscription, palm, village house, sea, map of Asia.
- **Characters:** a character sheet becomes a model through an AI 3D tool, then Blender adds or repairs the skeleton, face shapes and mouth shapes. The AI tools checked offer body skeletons for textured human shapes. Assume **no face movement** comes from them, so the face is our work.
- **Camera:** the object opening, one connected move, no cut without a reason.
- **Style:** rounded shapes, soft light, few colours, one accent colour per show, clean background.
- **Rough film first:** grey shapes at low size, before any expensive rendering.
- **Render by shot.** Finished shots are kept. A stopped render continues where it stopped.

**Limits to respect:** the Mac has 16 GB of memory. Set a triangle and texture limit per scene in M1 from real measurements.

## 9. Voice, music and subtitles

- **Voice, free first:** Indic Parler-TTS (ready Telugu voices) and IndicF5 (keeps one voice from a short reference recording) run on the owner's Mac. English can use Kokoro, which was tried during planning and worked.
- **Paid backup:** ElevenLabs, which has Telugu, a feature that designs new voices from a description, and list prices of about $0.04 to $0.08 per 1,000 characters.
- In M2 the owner hears free and paid voices side by side, without being told which is which. The free one wins unless the paid one is clearly better. **Telugu quality is not proven until the owner hears it.**
- **Mouth movement for 3D characters:** Rhubarb Lip Sync, free. Its sound-based mode works for any language, so it suits Telugu.
- **Pronunciation list:** names, places and Sanskrit words with the correct sound. It grows with every correction.
- **Subtitles:** two to four words at a time, spoken word highlighted. One fixed spelling guide for Telugu in English letters, so the same word is always spelled the same way.
- **Music:** original, in the approved "soft fusion" character, quiet under the voice. Final loudness about -14 LUFS, peak below -1 dB.

## 10. Studio branding inside every film

1. **Outro, always.** About two seconds, with the approved three-note sound. The LUXE mark appears on or beside the film's object, and the last picture matches the first so the video still loops.
2. **Natural placement, always.** One or two placements in the story world: stamped on a crate, printed on a tea stall board, a shop name, a truck, a robot's chest plate. Each is readable for at least half a second.
3. **Small corner mark**, light and out of the way of subtitles and app buttons.

**Where the mark never goes:** gods, temples and other sacred things, national flags and emblems, real people, or a historic object shown as evidence. In a history film, use an ordinary prop.

The Production Designer proposes placements in the shot plan. The final check confirms that the outro and at least one placement are there.

## 11. Budget

| Item | Expected per film | Note |
|---|---|---|
| Thinking | No extra charge | Uses the owner's Claude plan limits |
| 3D pictures | $0 | Rendered on the Mac |
| Voice, two languages with retakes | $0 with free voices, under $1 with paid | Decided in M2 |
| News Desk | $0 | Paid calls refused |
| New 3D model through an AI tool | Counted once, to the show | Tools checked start at about $20 a month for commercial use |
| Generated video shot, optional | From about $0.05 a second | Off by default |
| **Hard limit** | **$5** | The app stops before crossing it |

- Every paid call is written to a ledger: film, agent, service, amount.
- Monthly tool fees are shown apart from per-film cost, so the real cost is never hidden.
- **Claude limits:** the official help page says automated runs draw from the normal plan limits. Whether Pro is enough for one film a day is unknown. Measure the first three films, then decide between fewer steps, a larger plan or a paid API.
- **Google Flow** has no public API. Clips made there by hand can be dropped into a shot. The app never controls the Flow website.

## 12. Checks before the owner sees a film

**Automatic, must pass:** length 30 to 60 seconds; correct size and frame rate; no black, frozen or missing frames; voice clear above music; loudness; subtitles match the voice and stay inside the safe area; outro present; studio mark present; every factual line has a source; AI label present when a realistic picture was made with AI; cost under the limit.

**Scorecard, 1 to 5 each, by a session that did not make the film:** first three seconds, clarity, reason to keep watching, picture quality, sound, truth, originality, ending. Below 4 in any row goes back once before the owner sees it. The scores and reasons are shown to the owner.

**Originality check:** the script is compared with the closest videos found on the same topic. Same order of points, same jokes or same comparison goes back to Writing.

## 13. Data

SQLite database plus files on disk. The database holds paths, never large files.

| Table | Holds |
|---|---|
| `shows` | Name, format, locked look and voices, book path |
| `calendar_rows` | Date, show, topic, languages, platforms, notes, problems |
| `films` | Row, status, language, current version, cost |
| `versions` | Film, number, file, change plan, made at |
| `steps` | Film, step, agent, status, input and output paths, tries, time |
| `approvals` | Film, post or bulletin, kind (idea, script, final), version, decision, words, time |
| `comments` | Version, time in the film, text, status, change made |
| `sources` | Film, number, title, link, claim, confidence |
| `assets` | Models, sounds, pictures, licence, tags |
| `ledger` | Every paid call |
| `events` | Everything that happened, in order |
| `results` | Views, watch time, saves, by platform and date |

**Folders**

```
luxe-video-os/
  app/            web app: api, screens, orchestrator
  crew/           41 agent files, grouped by room
  news/           feeds, collector, posts, bulletins
  packs/          one folder per format
  engines/        story3d, voice, music, edit, talking (interface only)
  kit/            3D models, sounds, fonts
  shows/          one book per show
  films/          one folder per film: script, voice, shots, versions, release
  brand/          copy of the LUXE Brand Kit
  config/         prices, limits, pronunciation, spelling guide
  tests/
```

**Technology:** Python with FastAPI, SQLite, React with TypeScript, Blender or three.js after M1, ffmpeg. The app listens only on this Mac. Reuse the ideas of login, events, budget ledger and job queue from the owner's earlier project after reading them. Do not copy code without checking it.

## 14. Screens

| Screen | Shows |
|---|---|
| **Tonight** (home) | The approval list from section 6, and warnings. Then the reserve, for example "5 of 7 ready" |
| **Calendar** | 30 days, each film with its status. Upload and fix rows |
| **Film** | The player, comments, versions, and every step with who did it |
| **Shows** | All formats, their books and characters. Old films to 4K marked "Coming soon" |
| **Library** | 3D kit, characters, voices, sounds, brand |
| **News Desk** | Live stories, sources, draft posts, clock to the next bulletin |
| **Crew** | Seven rooms, 41 agents, their instructions and recent work |
| **Settings** | Limits, prices, services, account choice, backups |

**Look:** near-black `#0E1414`, teal `#37B4AA` for the studio, gold `#C5AB5C` only for things waiting for the owner. Large targets, readable in a small window, no jargon. No login: one user, and the app answers only on this Mac.

## 15. When things go wrong

| Event | What the app does |
|---|---|
| Mac sleeps or restarts | Continues from the last finished step |
| Claude limit reached | Pauses, shows when it can continue |
| Service down or price changed | Pauses that step, never guesses |
| Same step fails three times | Marks the film blocked, says why in one sentence |
| Disk nearly full | Warns, offers to clear old test renders after a yes |
| Files lost | Daily backup of database, scripts, show books and models |

## 16. Release

Version 1 makes a **release folder** per film: video, cover, title, caption, tags and a posting note for each of the six platforms: Instagram, YouTube, WhatsApp, Facebook, X and LinkedIn. The owner posts by hand. Direct posting comes later, platform by platform, after each one's official access is approved, and always after the owner's final approval. The posting note says when to switch on the platform's AI-content label.

Results are typed in or imported once a week. The planner uses them for new ideas.

## 17. Risks, most serious first

| Risk | Test early | If it fails |
|---|---|---|
| Characters look stiff or change between films | M1 and M5 | Simpler faces, or a 3D artist for main characters |
| Telugu voice sounds unnatural | M2 | Another service, or a voice artist |
| Rendering is too slow for one film a day | M1 | Simpler light, lower size then enlarge, or a rented GPU inside the $5 limit |
| Claude plan limits | M4 | Fewer steps, larger plan or paid API |
| Comedy is not funny | M5 | More jokes, harsher selection, owner writes the core joke |
| Owner has no time for approvals | From day one | Batch approvals on one evening. The owner accepted this work |
| A wrong or unfair news story | N1, with posts only | Stricter source rule, fewer stories |
| Bulletin cannot be made in time on the Mac | N2 | Less anchor time, then Colab units already paid for |
| The approval list grows faster than the owner can clear it | From day one | Films wait, news expires, the home screen shows the count |

## 18. Sources checked

- Google Flow and API: wireflow.ai/blog/google-flow-api, ai.google.dev/gemini-api/docs/pricing, aivideowatch.com/tools/googleflow
- Voice: elevenlabs.io/text-to-speech/telugu, elevenlabs.io/docs/overview/capabilities/text-to-speech, getapipulse.com/blog-elevenlabs-api-pricing.html
- 3D characters: afk.ai/auto-rigging-api-pricing, vibegamer.io/blog/ai-auto-rigging-3d-characters
- Claude plan and automated runs: support.claude.com/en/articles/15036540
- Free Telugu voices: simplismart.ai/blog/voice-ai-models-indian-languages, pypi.org/project/bolo-torch
- Free lip-sync: huggingface.co/mlx-community/MuseTalk-1.5-q4, github.com/DanielSWolf/rhubarb-lip-sync
- News: pib.gov.in/ViewRss.aspx, feeder.co (PIB feed status), rss.feedspot.com/telugu_news_rss_feeds
- AI labels in India: businesstoday.in, 10 February 2026, on the amended IT Rules
- Reference channel: youtube.com/@gtexplains, tirriacademy.in
