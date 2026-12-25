# Moving to the cloud, later

Written 25 December 2026. Prices and rules were read that day in the sources at the end. They change, so check them again before you spend anything.

## For the owner: the first page

**Nothing has to move now.** Your Mac does the work and costs nothing extra. The parts are prepared so that moving later does not mean building again.

**Can the $300 Google credit carry us for a year? No.** It ends after 90 days, whatever is left. It gives no graphics cards during the trial, so it cannot make films. It does not pay for the Gemini API in AI Studio. For accounts opened since 16 November 2026 it does not pay for Google's Gemini platform either. The best use of it is a free 90-day trial of stage 2 below. Do not start it before we are ready to try that, because the 90 days begin when you sign up.

| | Where it is now | Where it goes later |
| --- | --- | --- |
| Public website | Built, not published | A free website host. This can happen first, on its own |
| Studio website, approvals, database | Your Mac | A small server that is always on, so you can approve from your phone |
| Finished films, covers | Your Mac | A storage bucket, with a copy on the Mac |
| Voices, editing, news pictures, Claude | Your Mac | They stay on the Mac. Later a rented machine can do the same |
| Faces, lip-sync, moving characters | Google Colab | Colab, or a rented graphics card |

The Mac asks the server for work. Nobody can call the Mac from outside, so it needs no open door to the internet.

**When it makes sense.** Move when one of these is true, not before:
- You want to approve away from home, and the approval emails are not enough.
- The Mac is off or busy so often that bulletins are missed.
- A second person has to work in the studio.

**What it costs each month**

| Choice | About | What you get |
| --- | --- | --- |
| Stay on the Mac | $0 | What you have today |
| Public website only | $0, plus the yearly price of a web address | Brands can find you |
| Small server in the US | $22 | Free small computer, $18.25 for the secure Google sign-in door, $3.65 for its address |
| Small server in Mumbai | $38 | The same, faster from India, with more memory |
| Google's pay-per-use service | $10 | Cheapest, but the database must be rebuilt first (stage 5) |

Films cost extra to send: about $0.12 for each GB watched or downloaded from the server. People should watch on YouTube and Instagram, which costs you nothing. Graphics cards and Claude are not in these numbers.

**My recommendation:** publish the public website when your details are ready. Leave the studio on the Mac through January. Then use the 90 free days to try the small server.

**Only you can do these things**, and nothing below happens without them:
- [ ] Buy a web address and choose who hosts it.
- [ ] Open the Google Cloud account, add a card, accept the terms.
- [ ] Decide the monthly limit in dollars.
- [ ] Fill in `site/site.json`: address, legal name, email, city of the courts. Have the privacy policy and terms checked.
- [ ] Decide how Claude may run on a server (next part).

## Claude on a server: what is allowed

Read in Anthropic's own documents on 25 December 2026. This is my reading, not legal advice.

**Clearly allowed**
- Running `claude -p` with your own plan. It uses the normal limits of the plan.
- Making a token with `claude setup-token` for scripts and machines without a browser. It works for one year, for Pro, Max, Ultra, Team and Enterprise. It is a key to your account: it belongs in a secret store, never in a file of the project.
- Running with an API key from the Claude Console. That is paid by use.

**Clearly not allowed**
- Giving your login or token to someone else.
- Letting other people's requests run through your plan. A product for users needs an API key.

**Unclear**
- The plan limits "assume ordinary, individual usage". Nobody says whether a server that writes shows for a business day and night is still that.
- The consumer terms forbid automated use, except with an API key or where Anthropic explicitly permits it. The documented token for scripts looks like such a permission, but no page says so for an always-on server.
- Brand requests: you accept each one and do the work yourself, so it is your use. If brands ever start the work themselves through a public page, treat it as "other people's requests" and use an API key.

**So:** keep Claude on the Mac, signed in as you. If it must run on a server, ask Anthropic in writing first, or use an API key with a spending limit.

**What an API key would cost.** On 24 December the studio made 71 Claude steps. Claude Code estimated them at $9.57. The writing of one film was about $0.80 to $1.10. Making a film adds more steps, so expect more than that. A Max plan includes $100 of API credit a month and Ultra $200. Pro has none. The credits do not carry over to the next month.

**A trap for later:** the token does not work with the `--bare` switch, and Anthropic says `--bare` will become the normal way for `claude -p`. Test this after each Claude Code update.

## The technical plan

Each stage works alone and has a way back. **OWNER** marks what needs his account, card or decision.

### Prepared now

| File | State |
| --- | --- |
| `site/`, `scripts/build_site.py`, `scripts/check_site.py` | Work and are tested. A draft is in `site/public/`. The release is refused until the owner's details are in |
| `luxe/ops/storage.py` | Works and is tested with a folder. The app does not use it yet |
| `luxe/ops/worker.py` | The job contract works and is tested on SQLite. The app does not use it yet |
| `luxe/ops/access.py`, `guard.py` | The Google sign-in check for `LUXE_MODE=online` |
| `deploy/serve.py` | Starts the app in a container. The start was tried on the Mac without a container |
| `deploy/Dockerfile`, `compose.yaml` | **Never built.** Docker is not installed |

### Stage 1: the public website

1. **OWNER** fills in `site/site.json` and has the legal texts checked.
2. `.venv/bin/python scripts/build_site.py --release`. It fails while something is missing.
3. **OWNER** opens an account at a static host and uploads `site/public/`. Cloudflare Pages has a free plan, reads our `_headers` file and takes your own domain. SSL is automatic there.
4. Look at the live pages, then add the address to Google Search Console (**OWNER**).

*Way back:* the host keeps older versions; choose the last good one. The studio is not touched.
When a film is really out, add it to `videos` in `site/site.json` and build again. Only then does it get its video data for search engines.

### Stage 2: website and database on one small server

One virtual machine, one container, one SQLite file on a real disk.

- **Machine:** e2-micro in Iowa, Oregon or South Carolina is free for ever within its limits, with 30 GB of disk. It has 1 GB of memory: measure whether that is enough. If not, e2-small in Mumbai.
- **Login:** Google Identity-Aware Proxy. Google asks for the sign-in, so no password is ours. On a virtual machine it needs a load balancer in front. The app checks Google's signature itself and lets in one address.
- **Settings:** `deploy/settings.example`. Never set `LUXE_TRIAL` on a server.
- **Firewall:** only Google's load balancer may reach the port. Manage the machine through IAP's tunnel, not through an open SSH port.
- **SSL:** a Google-managed certificate for `studio.<domain>` on the load balancer.

Steps: **OWNER** creates two projects, staging and live, and the budget. Build the container. Run it in staging with a copy of a backup. Check: a stranger's Google account gets no page, the machine's own address gives nothing, films play on a phone. Then move the data once, with the Mac's app stopped.

*Way back:* stop the server, restore its last backup into the Mac's data folder, start the Mac's app. Rule: **only one of the two may write at any time.** Never sync the SQLite file between them.

### Stage 3: files in a bucket

Write a second class with the five functions of `Store` in `luxe/ops/storage.py`. Install Google's storage package only then. The tests already run one set of promises against two kinds of store; add the new one to that list.

- Private bucket, no public access, versions kept. The studio streams files to the owner after the login check.
- Free up to 5 GB in the three US regions, then about $0.02 per GB a month in Iowa.
- A film goes up once, when it is finished. Work files stay on the machine that makes them. The 28 GB of models stay there too.

*Way back:* the Mac keeps its copy of everything until the bucket has been used for a month. `LUXE_STORAGE=folder` switches back.

### Stage 4: the Mac becomes a worker

`luxe/ops/worker.py` holds the contract: claim, "still working" each minute, finish, fail, give back. A worker that is silent for five minutes loses the job to the next one. It cannot overwrite the newer work when it returns. The database refuses to lend a job of a film that is not in writing or production, so the owner's approval holds there too.

Must be connected, none of it exists yet:
1. `/api/jobs/...` on the server with the five functions, and a client with the same names on the Mac.
2. `runner.py`: instead of doing a step, add it as a job. The key is film, round and step name. `needs` is `claude`, `mac` or `gpu`.
3. The result of a job must be saved together with the step in one transaction, as `Runner._done` does today.
4. Files: the worker uploads through the store, then finishes the job with the file's name and its sha256.
5. A machine identity. The Mac signs in to IAP as a service account with a signed note that lasts at most an hour. `access.py` must accept that identity for `/api/jobs` only, and never for an approval.
6. Costs: the server checks the limits and writes the ledger before a paid job is lent.
7. The clock work (`tick`) runs on the server. `caffeinate` and the macOS messages stay on the Mac.

*Way back:* one setting keeps the runner doing the steps itself, as today. Run both ways side by side in staging first.

### Stage 5: Postgres, only when it is needed

SQLite's own guidance: fine for most websites under 100,000 visits a day, one writer at a time, not for several machines on one file. One owner is far below that. Move to Postgres only if two server copies must run at once, if we want Cloud Run with a database that survives, or if writers wait for each other.

Cloud Run cannot keep our SQLite file. Its own disk is temporary, and a bucket used as a folder has no file locks.

What must change:

| Now | In Postgres |
| --- | --- |
| About 80 triggers with `RAISE(ABORT, ...)`, many with a query in `WHEN` | A function for each. Postgres allows no query in `WHEN` |
| `?` in queries, `lastrowid`, `INSERT OR IGNORE`, `PRAGMA`, `rowid` | `%s`, `RETURNING id`, `ON CONFLICT DO NOTHING`, migrations, a real id |
| `BEGIN IMMEDIATE`: one writer | Row locks; jobs with `FOR UPDATE SKIP LOCKED` |
| Tables made when the app opens | Numbered migrations |
| Backup by SQLite's copy function | The service's backups, plus our own export |

The owner's rules live in those triggers. The move is done only when every rule test passes on Postgres.
*Way back:* keep the SQLite file read-only, and keep an export back to SQLite tested until the move is accepted.

### Domain and email

- `<domain>` for the public website, `studio.<domain>` for the private studio. The studio is behind the login and also tells search engines to stay away.
- The app sends from the owner's own mailbox today. That needs no records. For a mailbox on the domain, **OWNER** adds these in the domain settings. Example for Google Workspace:

| Record | Name | Value |
| --- | --- | --- |
| SPF | `@` | `v=spf1 include:_spf.google.com ~all` (one SPF record only, naming every sender) |
| DKIM | given by the mail service | the key it shows, 2048 bits |
| DMARC | `_dmarc` | `v=DMARC1; p=none; rua=mailto:<your address>` |

Read the DMARC reports for a few weeks, then change `p=none` to `quarantine`, then `reject`. If the domain sends no email at all, use `v=spf1 -all` and `v=DMARC1; p=reject`, so that nobody can pretend to be it.

### Money: alerts and limits

- A normal Google budget **only sends messages. It does not stop anything**, and costs arrive late.
- Set alerts at 50%, 90% and 100% of a small amount (**OWNER** decides it).
- Real spend caps exist for Cloud Run, Cloud Run functions, the Gemini API and the Gemini platform. They do not cover virtual machines, disks or Cloud SQL, and costs can run over a little.
- For the rest: a budget message can switch off billing for the project. That stops the server too. Use it on staging. On live, decide it knowingly.
- Keep quotas low: no graphics cards, a few processors.
- The app's own limits stay: $5 per film, and the daily and monthly caps.

### Staging, backups and going back

- Staging is a second project with `LUXE_STAGING=1`: nothing can be posted and no paid call is made.
- Each release is a container with its version as the name. The last three stay. Going back means starting the previous one. Database changes only add things, so an old version can still open the data.
- Backups: the daily zip of the app goes to a bucket in another region with versions and a rule against early deletion. The disk also gets a daily snapshot. A copy on the same disk is not a backup.
- A backup counts only after a restore. Once a month: restore into a new staging machine, open a film, compare the number of films, approvals and ledger lines.
- Keys go in Secret Manager, never in the image or the repository. If one leaks: make a new one, switch, then remove the old one.
- An uptime check asks `/healthz` every few minutes. On stage 2 the login stands in front of it, so watch it from inside, or as a machine identity.

## Not checked

- Docker was never run, and no Google account was used.
- The virtual machine prices come from price-comparison websites, because Google's own page could not be read here. Prices for Mumbai storage and Cloud SQL were not found.
- Prices of rented graphics cards were not checked. Do that when Colab is no longer enough.
- Tax and currency are not included.

## Sources, read on 25 December 2026

- Free credit and free tier: docs.cloud.google.com/free/docs/free-cloud-features
- Virtual machines: compute.info/vm/google-cloud/e2-micro, gcloud-compute.com/e2-small.html (e2-small in Mumbai $14.69, not from Google)
- Address $0.005 an hour: cloud.google.com/vpc/network-pricing. Load balancer $0.025 an hour: cloud.google.com/load-balancing/pricing
- Pay per use: cloud.google.com/run/pricing, cloud.google.com/sql/pricing (smallest database $0.0105 an hour in Iowa, plus disk)
- Storage and sending: cloud.google.com/storage/pricing. Buckets as folders: docs.cloud.google.com/run/docs/configuring/services/cloud-storage-volume-mounts
- Sign-in: docs.cloud.google.com/iap/docs/concepts-overview, /signed-headers-howto, /authentication-howto, cloud.google.com/iap/pricing, docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run
- Budgets and caps: docs.cloud.google.com/billing/docs/how-to/budgets and /budgets-spend-caps
- Claude: code.claude.com/docs/en/legal-and-compliance, /authentication, /headless; support.claude.com/en/articles/15036540 and /17154008; anthropic.com/legal/consumer-terms
- SQLite: sqlite.org/whentouse.html. Postgres triggers: postgresql.org/docs/current/sql-createtrigger.html
- Email: support.google.com/a/answer/81126. Website host: developers.cloudflare.com/pages/platform/limits and /configuration/headers
