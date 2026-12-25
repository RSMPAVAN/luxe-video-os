# Format packs

A pack holds everything that makes one type of video different. The core never contains the name of a format.

## What every pack contains

| File | Holds |
|---|---|
| `pack.yaml` | Name, status, engine, length, languages, agents used, order of steps |
| `story_rules.md` | Shape of the story, how to open, how to hold attention, how to end |
| `look_rules.md` | Camera, light, colour and what must stay the same |
| `sound_rules.md` | Voices, music level, silence |
| `checks.yaml` | Extra checks for this format |
| `setup.md` | The three options shown to the owner once, when a new show is created |

**Status** is `ready`, `setup_needed`, `planned` or `coming_soon`. The calendar accepts only shows whose pack is `ready`.

## The nine packs

### 1. Explainers. First to build
- **Series:** one story over many episodes. Each episode has its own small ending and closes with a 3 to 5 second glimpse of the next. Entertaining, never technical. The first series is Kohinoor, ten episodes, see `packs/explainers/series/`.
- **Always a character's journey, never plain animation.** The viewer follows one person who wants something, meets a problem, feels it and is changed by it. The facts arrive through what happens to that person.
- **Shape:** the person and the object in a tense moment, what they want, the strange fact that stands in the way, the turn, what it cost or gave them, back to the object, outro.
- **Real people of history:** first find real portraits of the person, painted, carved or on coins, as close to their lifetime as possible. Use only pictures with a free licence and keep the link and licence. Then make a 3D character from them and let that character live the story. If no real portrait exists, say so in the description: "No portrait from their time survives. This face is imagined."
- **Invented people:** a character who is not in the sources is written as an ordinary person of that time, never named as a historical figure, and the description says that he or she is invented.
- **Attention:** promise something in the first three seconds. Pay it after the middle, never at once. Open one new question before the end.
- **Checks:** at least four sources, one of them close to the event. Debated points are said to be debated.
- **Agents:** Costume, Makeup and Casting always work, because a person is always on screen. Choreography and Action only when needed.

### 2. Podcasts. Planned, M8
- **Shows:** The Encounter, brand podcasts, celebrity podcasts.
- **Engine:** talking people, on a rented GPU. Lip-sync has not been tested by this project on a real GPU.
- **Checks:** lip-sync, eye line, same face in every shot. A real person needs an approval file.
- **Voice of a known guest (owner, 25 December 2026):** the sample method, already proven in English in The Encounter with a 1931 recording. 1) Take a clear real recording that is free to use, clean it, cut about 30 seconds. 2) Gemini speaks the new line at the guest's own age and pace. 3) Seed-VC on RunPod changes it to the guest's voice. Telugu is not tested yet.
- **Before any guest voice is made:** an approval file is attached. A living guest also needs their own permission, kept in that file. The film carries an "AI voice" label. Only documented words are given as real quotes.
- **No recording exists:** the voice is designed from a description. All other formats keep their current voice method: one designed voice per character.
- **Length:** decided later. The $5 limit must be proven first.

### 3. Family sitcoms. M7
- **Test show:** a father, mother and son who run a small hotel. 30 to 60 seconds.
- **Fixed forever:** the cast, the house, the hotel, where things stand in each room, how each person talks.
- **Shape:** a small problem, a wrong solution, a worse result, a warm ending.
- **Show book:** relationships, running jokes, what happened in each episode.

### 4. Movie reviews and analysis. M7
- **Pictures:** our own 3D scenes, diagrams and characters. No film clips, songs or posters by default, because they can trigger automatic claims.
- **Shape:** one sharp question about the film, three pieces of evidence, one honest verdict.
- **Checks:** spoiler warning, opinion separate from fact, no invented quotes.

### 5. Old films to 4K colour. Coming soon
- Show the tile. Build nothing.

### 6. Animal stories: the old house. Daily
- **Show:** a dog, a cat, a cow and a buffalo live at one old Telugu house with a yard. They are not a family: four strangers who share a home, each with its own ways. One story of about one minute, every day.
- **Style:** cute 3D animated film style. Real animal bodies, on four legs, no clothes.
- **Looks:** the owner's character sheets. Nothing on them changes: the dog's torn ear and curled tail, the cat's three colours and green eyes, the cow's bell, the buffalo's grass.
- **Who they are,** read from the sheets, waiting for the owner's yes in the first script:

| Animal | Way | Wants | Fear | Walk |
|---|---|---|---|---|
| Dog | Believes everything, excited by everything | To be told he is a good dog | Being left out | Bounces, stops too late |
| Cat | Trusts nobody, rules the house | A warm place and no noise | Anyone seeing that she cares | Slow, tail high |
| Cow | Kind, worries about all of them | Everyone fed and at peace | A quarrel in the house | Gentle, the bell answers each step |
| Buffalo | Calm, says very little, always chewing | Mud, grass, sleep | Having to hurry | Heavy, one step at a time |

- **Fixed forever:** the house, the yard, the mud pool, where each one sleeps, how each one talks.
- **Shape:** one small want, one wrong idea, it gets worse, a warm or funny end. The buffalo's few words often end it.
- **Every day:** a new story that stands alone. The show book remembers small things, so regular viewers are rewarded.
- **Audience:** all ages, not only kids. A child sees the action, an adult sees the joke. The cow is always treated with respect.
- **Names:** the owner chooses. Until then they are Dog, Cat, Cow and Buffalo.

### 7. Robot colony. M7
- **World:** a colony of robots with rooms, jobs, rules and shortages.
- **New idea:** every robot is a small agent with its own goal and memory. Start an event, let them talk, and the writers cut the best minute into an episode. The chaos is real, not scripted.
- **Limits:** a fixed number of turns and a fixed cost for each run.
- **Show book:** who trusts whom, what broke, who remembers it.

### 8. POTTA MAN. M5
- **Who:** the owner designs him. Do not invent his look, name, age or way of talking.
- **Approved by the owner on 24 December 2026: Chill Bro.** An adult. Swept-back hair, full beard and moustache, gold shades, yellow hoodie with "POTTA TIFFIN CLUB", black and red headphones round his neck, smartwatch, checked blue lungi, red sneakers. The back of the hoodie says "DIET STARTS TOMORROW". Colours are on the kit's sheet. Nothing on him changes.
- **From the kit:** Hyderabad's most relaxed man. He gives expert advice he has never tried, the truth catches him, and he blames something else. He can smell hot vada through a closed lift. "Diet starts tomorrow, bro!" "It's only one vada!" "Why gym, bro? Walking is enough!"
- **Tone:** subtle satire about society. He is innocent and asks the question adults avoid.
- **Aim at** habits, systems, queues, pretence and power. Never at religion, caste, region, body or poverty. His potta is his charm, not the insult.
- **Joke method:** write twenty, a separate critic keeps three, the owner sees those three inside one script.
- **Memory:** jokes the owner approved or rejected, with his reason.
- **Audience:** everyone.
- **Model:** needs a face that acts. Test a ten-second scene before planning any episode.

### 9. News Desk. N1 and N2
- Runs on the clock, not the calendar. Full plan in `05_NEWS_DESK.md`.
- **Makes:** picture posts through the day, and a five-minute bulletin at 9 am and 9 pm.
- **Engine:** talking people for the anchor, graphics for the rest.
- **Checks:** two independent sources or one official one, fairness, picture rights, AI label.

## Adding a format later

1. Copy an existing pack.
2. Answer the setup questions with the owner.
3. Make one test film.
4. The owner approves it, and the status becomes `ready`.
