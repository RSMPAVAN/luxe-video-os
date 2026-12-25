# LUXE Video OS: rules for Claude Code

You are building a private AI video studio for one owner. Read `docs/00_BIBLE.md` first: the owner's plan of 25 December 2026. It wins over every other file. `docs/01_SYSTEM_DESIGN.md` explains how the machine works.

## The owner

- Not a video editor. Works a full-time job and has about an hour late at night. Every screen must be usable when tired.
- Explain in plain, short English. One question at a time, with your recommended answer.
- Show results as something to look at or listen to, not as a report.

## Rules that never bend

1. **No script goes to production without the owner's approval. No film is released without the owner's approval.** Enforce this in the database and the API, not only on the screen. The only exception, by the owner on 24 December 2026, is news: see rule 9. This covers films, not news posts and bulletins.
2. **Every film ends with the studio outro and shows the studio mark naturally inside the film.** The release step refuses a film without both. News uses the corner mark and the outro only: the mark is never placed inside a real story.
3. **Free first.** Use what runs on the Mac. A paid service is used only after a free one was tested and the owner preferred the paid one. **Hard cost limit of $5 per film.** Check before each paid call, not after. If a price is unknown, the call is refused.
4. **Learn from others, never copy.** No other creator's script, character, scene order or layout.
5. **Facts need sources.** A factual line without a source number cannot pass.
6. **A real person's voice or face is used only when an approval file is attached to that project.** Until then use an original designed voice or character, in tests too. One exception, by the owner: a person of history who died 100 years ago or more may be shown as a stylised 3D character, made from real portraits with a free licence. Prophets are never pictured. The voice is always an invented one.
7. **Nothing is posted, pushed or deleted without the owner's yes.**
8. Everything lives in the project folder. Keys live only in `.env`, which is never committed.
9. News follows the bible, then `docs/05_NEWS_DESK.md`. Politics and government news is covered, neutral, without judging and without predictions; never reality shows. An hourly post needs no approval. A bulletin goes out at its time without a reply, but only after the anchor and copyright checks. No story without two independent sources or one official source. No newspaper photos. No realistic AI picture of a real event or person. News needs no approval from the owner: only safe subjects, nothing controversial, and two checks named "Safe subject" and "Second reader" must pass. A doubtful story is dropped. It is never recorded as approved by him. The news budget is $0: refuse every paid call.
10. Old film restoration appears as "Coming soon". Build nothing behind it.
11. Every realistic picture of a person, place or event made with AI carries a clear AI label.

## How to work

- Build the whole pipeline from `docs/04_BUILD_PLAN.md`, milestone after milestone, without waiting for a yes between them. Test each one, save the work, write a short report in `LUXE_PLANNER.md`, continue.
- Stop and ask only for: the 3D look, the voices, characters or anchor assets, accounts, keys, permissions or anything that costs money, the first push to GitHub or first public post, or a failed test that cannot be fixed.
- If one part is blocked, work on another part that is not.
- Show pictures of the screens when they are ready. Do not wait for an answer.
- Test with real files. Open the video you made and look at frames from the start, middle and end. Check sound levels by measurement, and ask the owner to listen, because you cannot.
- Never say something works if you did not run it. Say what was not tested.
- Look up current documentation before using any outside service. Prices and models in these files were checked on 23 and 24 December 2026 and will change.
- Update `LUXE_PLANNER.md` at the end of every session.
- Small commits. The owner allowed a public repository on 24 December 2026. Before every push, scan for keys and private data. Never push `.env` or `data/`, and never force a push.

## Google accounts

The owner has more than one Google account. The app may let the owner choose which one a project uses. Do not build automatic switching when an account reaches its limit. When a limit is reached, stop, say so, and offer the paid API or waiting.
