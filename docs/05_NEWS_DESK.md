# News Desk

A separate space with ten agents. It watches the news all day, makes picture posts, and produces a five-minute bulletin with an anchor at 9 am and 9 pm. It shares the app's core (approvals, budget, voice, library, release) but runs on the clock, not on the 30-day calendar.

**Covers** (the owner, 25 December 2026): politics, government decisions and orders (GOs), state, national and international news, technology and AI, and the subjects from before (weather, science, sport results, jobs, prices and so on).
**Never:** reality shows of any kind. **Tone:** neutral, no judgement, no predictions, no loud words.


## 1. The ten agents

| # | Agent | Job | Never |
|---|---|---|---|
| 1 | **News Editor** | Runs the desk. Decides what matters and in what order | Picks a story because it is loud |
| 2 | **World Watcher** | Geopolitics, and what it means for India | Predicts wars or outcomes |
| 3 | **India Watcher** | National politics and central government | Repeats a party's words as fact |
| 4 | **Andhra Pradesh Watcher** | AP government, districts, incidents | Uses one paper only for a political story |
| 5 | **Telangana Watcher** | Telangana government, districts, incidents | Same |
| 6 | **Verifier** | Compares sources, checks names, numbers, dates and places. Can block any story | Passes a story to save time |
| 7 | **Telugu News Writer** | Fresh wording in clear spoken Telugu, Hindi and English | Copies or lightly rewrites a newspaper's sentences |
| 8 | **Visual Editor** | The post design, maps, charts and pictures | Makes a realistic AI picture of a real event or real person |
| 9 | **Bulletin Producer** | Order of stories, anchor script, graphics, final video | Fills time with weak stories |
| 10 | **Standards Editor** | Fairness, sensitive topics, labels, corrections | Lets a correction wait |

Build their files the same way as the rest of the crew, from research on how real news desks work.

## 2. How it collects

```mermaid
flowchart LR
  F[Feeds, every 10 minutes] --> N[Clean and store]
  N --> G[Group the same story]
  G --> S[Score importance]
  S -->|important| V[Verifier]
  S -->|minor| D[Kept, not used]
  V -->|two sources or official| W[Write in Telugu]
  V -->|not enough| H[Hold and keep watching]
  W --> E[Standards Editor]
  E --> P[Picture post]
  E --> B[Bulletin list for 9 am and 9 pm]
  P --> O{Owner}
  B --> O
```

**Collecting uses plain code, not AI.** Claude is called only when a story is new and important. Without this rule, all-day watching would use up the owner's Claude limit.

### Sources

| Group | Examples | Used for |
|---|---|---|
| Official | Press Information Bureau, AP and Telangana government releases, Election Commission, courts, weather and disaster offices, police statements | Decisions, orders, alerts, numbers |
| National and world | The Hindu, other national papers, BBC, wire reports | Main facts |
| Telugu | Eenadu, Sakshi, Andhra Jyothy, Namasthe Telangana, BBC Telugu | Local detail and first alerts |

### What was checked on 24 December 2026

| Source | Result |
|---|---|
| Press Information Bureau | Has an RSS page. An outside directory reported its feed as working |
| The Hindu | Feed page could not be opened from the planning chat. Test on the Mac |
| Eenadu, Sakshi | Listed in feed directories. **No working official feed address was confirmed.** Test on the Mac |
| Andhra Jyothy, BBC Telugu | Listed in feed directories. Test on the Mac |

**First job for Claude Code:** build a feed tester that opens each address from the Mac and records whether it works, how often it updates, and what its terms allow. Only feeds that pass go live. If a paper offers no feed, use another source. Do not go around a paywall or a site's block.

### Rules for collecting
- Store title, link, time, source and short summary. Do not store full articles.
- The same event from several papers becomes **one story** with several sources.
- **Two independent sources, or one official source**, before anything is written. Two papers repeating the same agency report count as one.
- For political stories, the two sources must belong to **different media groups**. Several Telugu outlets are widely seen as close to one party or another.
- Every number, name and quote keeps a link to where it came from.
- A story that changes later is updated. The old version is kept.

## 3. The picture post

Format approved by the owner on 25 December 2026. Each story becomes one package in **Telugu, Hindi and English**. Each language has one folder with three files:

| File | Holds |
|---|---|
| `wide 16x9.png`, 1920 x 1080 | One big line to remember (a number, a date, a score, or from → to), the headline, one line, the photo |
| `tall 9x16.png`, 1080 x 1920 | The same big line and headline, then three short questions with answers |
| `text to paste.txt` | Headline, the news in five lines, source, photographer, five hashtags |

- **Our own look:** each subject has its own colour, the photo is cut by the arrow of the LUXE mark, the logo is small in the bottom line. No other channel's layout is copied.
- **The three languages say the same facts.** Code compares their numbers. The Standards Editor and the Second Reader read all three.
- **Every part stands on a checked claim**, each of the five lines too. A line is never filled with a guess.
- **Tall picture:** the main words stay clear of the top and bottom, where apps lay their own buttons.
- The links to the reports and the photo are in `where it comes from.txt`, for us.

**Where the picture comes from, in this order** (`news/photo.py`)
1. A real photo from Wikimedia with a licence that allows use and cutting (public domain, CC0, CC BY, CC BY-SA), with credit. The Visual Editor looks at it and must be certain that it shows the very person, place or building of the story. The same name is not enough
2. Our own map or chart
3. Plain colour with the LUXE arrow

Never take a photo from a newspaper's site or feed. One copyright complaint can take down posts, and several can take down the account. Never use AI to make a realistic picture of a real incident or politician.

## 4. The five-minute bulletin

| Part | Length | On screen |
|---|---|---|
| Opening and headlines | 25 s | Anchor, then three headline cards |
| Main story | 70 s | Anchor for the first line, then maps and graphics |
| Andhra Pradesh | 55 s | Graphics with voice |
| Telangana | 55 s | Graphics with voice |
| India | 45 s | Graphics with voice |
| World | 35 s | Map |
| What to watch next, close, outro | 15 s | Anchor, LUXE outro |

- **The anchor appears for about 60 to 90 seconds, not five minutes.** This is how real bulletins work, and it keeps cost and time down.
- Shape: horizontal for YouTube. Two or three stories are also cut as vertical clips.
- Voice: one fixed news voice in Telugu, calm and clear, different from the storytelling voice.
- Anchor: a realistic human, never a cartoon. An invented person, made only from the owner's assets. Same face, desk, light and framing every day.
- A clear "AI anchor" label stays on screen.

### How the film is put together
`news/bulletin_video.py`, with ffmpeg, in 16:9 and 9:16. Our own look, no other channel's.
- The anchor on one side, beside her the picture of the story she talks about, below the headline in the colour of the subject. In the opening the three headlines stand beside her. The end is our own.
- "AI anchor" is drawn on every card. There is no switch for it.
- It works with any anchor clip that is as long as the sound. The finished file is measured: size, black or frozen frames, loudness, the right picture beside each story, letters, end.

### Two checks that stop a bulletin
| Check | What it measures | If it fails |
|---|---|---|
| **anchor** (`news/anchor.py`) | Blinks, the head's way and turn, the body, the hands and their gestures, on the real clip | No bulletin. The clip the owner refused fails here |
| **copyright** (`news/rights.py`) | Every picture is our own drawing or a photo with a free licence, a page and a credit | No post and no bulletin |

Not measured by code: whether the face shows the right feeling, and whether a gesture fits the word. The owner sees that in the hour he has.
**Today no movement engine is good enough, so no bulletin is made.** The hourly posts go on.

### Clock

| Step | Morning (news from 9 pm to 9 am) | Night (news from 9 am to 9 pm) |
|---|---|---|
| Story list closes | 6:30 | 18:30 |
| Script checked | 7:15 | 19:15 |
| Emailed to the owner | 8:00 | 20:00 |
| Goes out | 9:00 | 21:00 |

- News that comes after the list closes goes into the next bulletin. Only a major story (score 88 or more) changes the emailed one, once, and only until 50 minutes before its time. If the new film is not ready in time, the emailed one is used and the story leads the next bulletin.
- Making the film in 45 to 60 minutes on the Mac is a **target that has not been tested** with a full five minutes.
- News is never held in the seven-film reserve, because it goes stale.

### The time rule
- The owner may approve, reject or comment. **No answer by 9 means that it goes out**, but only when the anchor check and the copyright check passed.
- After a rejection it never goes out. After a comment only his own yes sends it out.
- It is written down as "went out by the time rule", never as his approval.
- A film that was ready late waits at least 30 minutes for him. Three hours after its time it is old news and stays home.
- Triggers in the database (`news/db.py`) hold these limits too, so no code can go around them.

### Picture posts, every hour
- Every hour the most important new story becomes one post, if there is a good one. At most 24 a day, 9 for one area, 6 for one subject. A story told in the last four days is not told again.
- It is "Ready, waiting for accounts" until an account is connected (`news/channels.py`). It is "posted" only when somebody marked it so. The program posts nothing.

### Late approvals and expiry

- Picture posts need no approval from the owner (his decision, 24 December 2026).
- Never chosen: reality shows, quarrels between parties, opinion polls and forecasts, religion or caste, communal tension, crime and accused people, court cases, private deaths, sexual violence, suicide, war claims, unproven health claims, gossip, share tips. A doubtful story is dropped. The rule is code: `news/safe.py`.
- Our own words are checked in Telugu, Hindi and English for loud words and predictions.
- A second agent reads the finished text only to find a reason to stop it.
- He can pull any item back in the News Desk before it is posted.
- When a newer bulletin is ready, an older one that never passed its checks is marked **expired** and is not posted.
- **Always marked "read carefully" in the list:** accusations against a person, religion, caste or communal tension, sexual crimes, minors, suicide, unconfirmed deaths, court matters still being heard, and election claims.
- A second, separate session reads the finished script against the sources before the owner sees it.

## 5. Safety rules

| Situation | What the desk does |
|---|---|
| Death, accident, crime | Official confirmation only. No names of victims before families are likely to know. No graphic detail |
| Minors and victims of sexual crimes | Never named or made identifiable |
| Religion, caste, communal tension | Always waits for the owner. Plain facts only |
| Accusation against a person | "Accused of", who says so, and the person's reply or the note that none was found |
| Elections | Equal treatment, official results only. No predictions and no opinion on who should win |
| Suicide | Follow the usual media guidance: no method, include a helpline |
| War and military | Official sources, no troop details |
| We were wrong | Correct the post, add a visible note, mention it in the next bulletin |

**Fairness report, weekly:** how many stories were about each party and government, and their tone. The owner sees it in one chart.

News and POTTA MAN share one channel for now, so they must look clearly different: separate design, voice, thumbnail style and playlist. Never post satire on the same subject on the same day as a news story about it. Satire next to news makes people doubt both.

## 6. Making it for free, on the Mac

**The news budget is $0.** The app refuses every paid call from the News Desk.

| Part | Free way | Licence found | Not yet known |
|---|---|---|---|
| Collecting | Our own code | | Which feeds work |
| Thinking | The owner's Claude plan | | Whether Pro is enough |
| **Telugu voice** | Indic Parler-TTS: ready voices. IndicF5: keeps one voice from a short reference recording | Apache 2.0 and MIT, as reported | Sound quality and speed on this Mac |
| **Anchor's lips** | MuseTalk 1.5, in a version converted for Apple chips | MIT, commercial use reported as allowed | Speed, and quality with Telugu |
| Maps and graphics | Our own code | | |
| Final video | ffmpeg | | |

### The anchor trick that keeps it light
1. The owner's assets become **eight to ten short clips of the anchor**, 10 to 20 seconds each, made once: looking at camera, small nods, hands on the desk, turning to a graphic.
2. Every day the app picks clips and **changes only the lips** to match the new voice. It never generates the whole person again.
3. The lip tool works on a face area of 256 x 256 pixels. So the anchor sits at a normal news distance, waist up, with the face about that size in the 1080p picture. No close-ups.
4. Cut to graphics every 10 to 15 seconds of anchor. Viewers stay interested and repeated clips are not noticed.

The clips can be made once in Google Flow with credits the owner already has, or from his own assets.

### If the Mac is too slow
Try these in order. All are free.
1. Reduce the anchor to 30 to 40 seconds: opening, one hand-over, closing.
2. Make the picture at 25 frames a second and lower the size of the lip area.
3. Prepare the opening and closing lines earlier in the day.
4. Use the Google Colab units already paid for, after checking Colab's rules on this kind of video.

### Things that must be true
- The Mac stays at home, plugged in, awake and online. macOS must be told not to sleep.
- Models are downloaded once. Some need a free Hugging Face account and acceptance of their terms. The owner does that himself.
- Check each model's licence again on its own page before the first public video, including the smaller parts it depends on.

### Posting for free
- YouTube and Instagram have official posting access without a fee, but both need setup and approval. As far as is known, videos uploaded to YouTube by a new, unreviewed app stay private until Google reviews the app. **Check this in N1.**
- Backup without any approval: the bulletin waits in a release folder and the owner posts it from his phone after work.
- WhatsApp Channel posts are made by hand.

## 7. Screen

**News Desk:** a live list of stories with their source count and status (watching, verified, blocked, waiting for you, published). At the top, a clock to the next bulletin. A story opens to show its sources side by side, the draft post, and the buttons Approve, Comment and Reject.

## 8. Data

| Table | Holds |
|---|---|
| `feeds` | Address, group, owner of the outlet, working or not, terms |
| `items` | One entry from one feed |
| `stories` | Items grouped as one event, score, status |
| `claims` | Each fact, with its sources |
| `posts`, `bulletins` | Versions, approvals, publish time, corrections |

### Added on 25 December 2026
| Source | Result |
|---|---|
| NASA, Akashvani World, TRAI | Work, in use |
| NITI Aayog, President of India | Work, but reproduction needs permission. Off |
| Andhra Pradesh government, ISRO, MeitY, MyGov, IndiaAI | No working feed found |

## 9. Decisions made on 24 December 2026

| Question | Decision |
|---|---|
| Posts while he is at work | News goes to ready to post by itself after its checks |
| 9 pm bulletin | Changed on 25 December: emailed at 8, his answer counts, no answer means the time rule. The same for 9 am |
| Studio mark in news | Corner mark and outro only |
| Channel | Same channel for now. News keeps its own design, voice and playlist |
| Cost | $0. Everything runs on the Mac |

**Review after four weeks:** news and satire on one channel. If viewers mix them up or watch time falls, move news to its own channel.
