# Build plan

The milestones are built one after another without waiting for a yes between them. Each is tested and reported in `LUXE_PLANNER.md`. The builder stops only for the choices listed in `CLAUDE.md`. If one part is blocked, another continues. "The owner approves" below means he can look and comment at any time; only the look, the voices and his own characters hold up the parts that depend on them. No dates are promised here. After M1, give the owner a pace based on measured render times.

| Milestone | What the owner gets |
|---|---|
| M0 | The app opens, with all screens in place |
| M1 | A ten-second 3D scene, made two ways, to choose the look |
| M2 | Free and paid voices to choose from, with subtitles and music |
| M3 | The working core: approvals, comments, versions, budget |
| M4 | The first full history explainer, made by the agents |
| M5 | POTTA MAN moving and talking |
| M6 | Calendar upload and the seven-film reserve |
| N1 | News Desk: collecting, checking and picture posts |
| N2 | News Desk: the anchor and the two daily bulletins |
| M7 | The other 3D formats |
| M8 | Podcasts |

## M0. Foundation
- Private repository, folder structure, brand kit copied in, database, daily backup. No login.
- All eight screens with sample data, clearly marked as sample.
- A health page that says what is installed and what is missing.
- **Accept when:** the owner opens the app with one double-click, visits every screen, and approves the look. Old films show "Coming soon".

## M1. The look
- The same ten-second scene in Blender and in three.js: a stone gate, a ship behind it, sea, soft light, one camera pull-back, the LUXE mark stamped on a crate.
- One simple walking character with blinking and an open and closed mouth.
- Measure render time per second of film and memory used on this Mac.
- **Accept when:** the owner picks one. Write the scene limits into the design. If a 45-second film would need more than one night to render, solve that before going on.

## M2. The voice and sound
- Install the free Telugu models on the Mac first. Measure how long one minute of speech takes.
- At least three free and three paid voices reading the same four lines, names hidden, including hard names: Srivijaya, Thanjavur, Rajendra Chola, Vidyadhara Torana.
- The pronunciation list, the spelling guide, moving subtitles, music under the voice.
- **Accept when:** the owner chooses one Telugu and one English voice, by ear. If no Telugu voice is good enough, stop and test another service.

## M3. The core
- Rooms, hand-overs, status changes, approvals, comments, change plans, versions, ledger, resume.
- Use a dull test film made of grey boxes, so faults in the system are easy to see.
- **Accept when all of these are shown working:**
  - Production cannot start without script approval, even through the API.
  - Release is refused without final approval, outro and studio mark.
  - A comment at one time changes only that shot. The other shots keep the same file.
  - A comment that changes words goes back to script approval.
  - Killing the app in the middle and opening it again continues the work.
  - A paid call that would cross $5 is refused before it is made.
  - An unknown price is refused.
  - The approval list shows news first, then oldest first, with Approve, Rework and Reject.
  - An older unapproved bulletin expires when a newer one is ready.

## M4. First real film
- Agent files written from research, Director and Dialogue Writer approved first.
- First part of the Indian history kit.
- One history explainer, in Telugu, topic chosen by the owner from three ideas. **Written by the agents, not by the builder.**
- Then two more films, and the English version of one.
- Record for each: time, cost, Claude usage, number of comments.
- **Accept when:** the owner says all three are good enough to publish. Then decide on the Claude plan with real numbers.

## M5. POTTA MAN
- Start only when the owner's drawings arrive.
- Model, skeleton, face shapes, mouth shapes, idle and walk, his own voice.
- A ten-second test, then one full episode.
- **Accept when:** the owner recognises his character and laughs.

## M6. Calendar and reserve
- Upload, problem list, planner, three films in progress, reserve counter, warnings, release folders.
- **Accept when:** seven approved films are in reserve and one full week runs from the calendar.
- This completes version 1.

## N1. News posts
- Can start any time after M3, because it needs the core but not the 3D engine.
- Feed tester first. Then collector, story grouping, verifier, Telugu writer, post design, approval, corrections.
- Find out what YouTube and Instagram need before an app may post by itself, and start those requests now.
- Run for seven days **without publishing**. Compare each day's stories with the newspapers: what was missed, what was wrong, what was late.
- **Accept when:** seven days pass with no wrong fact in an approved post, and the owner likes the design.

## N2. Bulletins
- Start when the owner's anchor assets arrive.
- Test MuseTalk on the Mac in Telugu. Try 20 seconds first. Record the time taken and show the owner the result on a phone.
- **Stop and talk to the owner** if one minute of anchor takes more than 30 minutes to make, or the lips look wrong.
- Then one full five-minute bulletin with no time pressure, then seven practice days against the clock.
- **Accept when:** seven practice bulletins in a row are ready on time, cost $0, need no factual correction, and the owner approves the anchor.

## M7. More 3D shows
- One format at a time: sitcom, animals, robots, movie reviews. The owner chooses the order.
- Each needs setup choices, one test film and a yes.

## M8. Podcasts
- Reuse the talking people engine from N2. Add two people, two cameras and longer scenes.

## Tests to keep for the whole project
- Rules 1, 2, 3 and 5 of `CLAUDE.md` have automatic tests that run before every merge.
- A sample film renders from start to finish after every engine change.
- Frames from the start, middle and end are looked at, not only measured.
