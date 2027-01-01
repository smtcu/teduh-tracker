# TEDUH Competitor Tracker — working notes for Claude

Read this before touching anything. It carries the decisions and constraints that
the code alone does not explain. `README.md` covers first-time setup; this file
covers how to work on the system without breaking it.

## What this is

Samantha tracks competitor housing-unit sales from Malaysia's TEDUH government
portal (`teduh.kpkt.gov.my`) into Excel. The site has no export, so it used to be
copied by hand. This repository automates it: GitHub Actions scrapes TEDUH every
morning, rebuilds a private password-protected website, regenerates three Excel
trackers, and emails a PDF report with a WhatsApp alert.

It runs entirely on GitHub's servers. Her laptop does not need to be on — that
requirement drove the whole architecture.

## How Samantha wants to work

These are her explicit instructions, repeated across the project. Follow them.

- **"Don't give me code first, run things with me."** Discuss the approach and
  verify the reasoning before writing code. Show your working on the data.
- **Follow her Excel exactly.** Where her spreadsheet and TEDUH disagree on a
  project name, developer, total units or a historical figure, her file wins.
  Do not silently "correct" her numbers to match the portal.
- **Never handle credentials.** All secrets live in GitHub Secrets and Cloudflare.
  She sets them herself. Never ask her to paste a password, app password or API
  key into the chat, and never generate one for her.
- **Verify before claiming.** She catches errors. Reconcile arithmetic, check
  totals tie, and say plainly when something does not add up rather than
  smoothing over it.

## The daily / weekly separation — the most important rule

She asked for this explicitly and has caught violations twice.

- **The three Excel trackers change on Fridays only.** One column per week, no
  exceptions. A Saturday figure must never land in a weekly column.
- **Daily data lives separately** in `data/teduh_daily.csv` and drives the website,
  the daily workbook and the daily PDF.

The gate is `IS_FRIDAY` in `scripts/scrape_teduh.py`, decided from the real
calendar date in Malaysia time. It ignores `workflow_dispatch`, so a manual run
can never add a weekly column. The workflow YAML's own Friday check *does* treat a
manual run as Friday, but that only re-runs the build steps against unchanged
history — same data, a file named with today's date. Harmless, occasionally
confusing.

## Repo map

```
projects.csv                     which projects to track — the config driving everything
unit_types.json                  unit-type classification rules for 4 Johor projects
block_groups.json                rolls TEDUH block names into her reported groupings
.github/workflows/weekly-teduh.yml  the pipeline — workflow_dispatch only, no cron
.github/workflows/watch-launches.yml the new-launch watch — runs after the morning refresh
cloudflare-worker/               the Worker that fires workflow_dispatch twice a day
worker.js / wrangler.toml        Cloudflare sign-in gate for the website (unrelated
                                 to cloudflare-worker/ above — different Worker)
scripts/scrape_teduh.py          the scraper — writes all the data files
scripts/unit_types.py            unit-number parsing, classification, block notes
scripts/build_dashboard.py       builds docs/index.html (self-contained, ~4.9 MB)
scripts/build_trackers.py        builds the three weekly .xlsx trackers
scripts/build_daily_xlsx.py      builds the daily workbook
scripts/build_pdf.py             weekly and daily PDF reports (landscape A4)
scripts/build_unit_workbook.py   unit-type and unit-list workbook
scripts/weekly_summary.py        the summary text used in the email and WhatsApp
scripts/watch_developers.py      new-launch watch -- see its own section below
scripts/match_developers.py      whose company, whose row: every detail compared -- see "Every detail"
scripts/new_developers.py        developers licensed with no project yet -- see its own part below
data/teduh_new_developers.csv    the record of those: check / accepted / dismissed / project
data/teduh_companies.csv         parent company, phones, addresses per developer, from the project list
scripts/apply_resolutions.py     applies her Resolve answers to purple Check notices
scripts/analysis.js              the Analysis page and Home's figures (put into docs/index.html at build)
scripts/fill_places.py           one state per tracked code -> data/project_places.csv (state filter)
data/teduh_watch.csv             what the watch has found (and is still waiting on)
data/teduh_watch_progress.json   where a cut-short developer walk resumes (only after one)
data/teduh_watch_extra.csv       extra things to watch that projects.csv cannot imply
data/teduh_watch_resolved/       one file per answer: <code> = accept | dismiss (a bare developer code
                                 = a company with no project yet; companies-* = several at once)
prelaunch_sources.csv            pre-launch watch config: developer pages, sitemaps, Lowyat boards
data/prelaunch_finds.csv         signs of life for no-code rows: ads, news, agent pages (see below)
data/prelaunch_pages.csv         pages to keep looking at for no-code rows: agent sites, microsites
data/prelaunch_teduh.csv         TEDUH codes a no-code row hangs on (8 Conlay's suspended 14159-1/-2)
scripts/watch_brochures.py       APDL numbers on saved pages, project pages and their PDFs -- see Brochure check
data/prelaunch_brochures.json    its memory: pages read when, PDFs opened (once), permit codes seen
scripts/prelaunch_images.py      one building picture per pre-launch card -- see Pre-launch pictures
scripts/firecrawl_test.py        Firecrawl test, report only, writes nothing -- see Firecrawl test
scripts/find_new_launches.py     test, report only: launches by developer, news and own sites -- see New launches by developer
scripts/watch_articles.py        new launches named inside news articles, one developer a day -- see Article check
scripts/watch_firecrawl.py       sites GitHub cannot read, via Firecrawl every 2 days -- see Pre-launch via Firecrawl
data/prelaunch_firecrawl.json    its memory: last run, credits a month, pages and links already seen; and, under
                                 "articles", the article check's: developers checked when, articles used
data/prelaunch_images.csv        every page it looked at, picture kept or why not
data/prelaunch_images_removed/   her "Wrong picture? Remove" answers, one file per picture id
scripts/napic.py                 NAPIC market data and her project matches -- see Market page
scripts/market.js                the Market page (put into docs/index.html at build)
data/napic_market.json           Market page figures by area (rebuilt only when NAPIC changes its file)
data/napic_schemes.csv           one row per NAPIC development, for finding her projects
data/napic_source.json           what NAPIC file was read, when, and its HTTP stamp
data/napic_resolved/             her answers: <id> = accept | dismiss + the match itself
scripts/dosm.py                  DOSM household income for the Market page -- see Market page
data/dosm_income.json            income, spending, poverty by district and state (2019, 2022, 2024)
data/dosm_source.json            when DOSM was last read
scripts/napic_tables.py          NAPIC's quarterly tables from 2020 (Supply tab) -- see Market page tabs
data/napic_quarterly.json        unsold, launches, stock, sales, price index by area and quarter
scripts/bnm.py                   Bank Negara loan approvals and OPR (Buyers tab) -- see Market page tabs
data/bnm_loans.json              loans applied / approved a month, homes and non-residential, Jul 2021 on
data/bnm_source.json             when Bank Negara's loans were last read
data/bnm_opr.json                every OPR decision since 2004: date, change, OPR after
data/bnm_mpc_dates.csv           the coming MPC meeting dates, by hand from BNM's November statement
docs/market-tables.json          the above for the page, fetched with market.json
scripts/map.js                   the Map page (put into docs/index.html at build) -- see Map page
scripts/map_data.py              docs/map.json: pins, areas, figures and rail for the Map page
scripts/map_areas.py             area outlines -> docs/map-areas.json, data/map_states.json (by hand)
scripts/rail.py                  rail lines and stations from data.gov.my GTFS -> data/rail.json (monthly)
data/teduh_pins.csv              TEDUH's map pin per code (read with fetch_details.py)
data/teduh_emails.csv            email per tracked developer code (same read), for the launch watch
data/map_pins/                   her own pins: <code> = "lat, lng" (Set the pin)
data/map_states.json             state outlines, to drop a pin TEDUH put in the wrong state
data/rail.json                   rail lines and stations; rail_source.json says when read
docs/map-areas.json              area outlines (geoBoundaries), fetched when Map opens
docs/lib/                        Leaflet, GoogleMutant, MapLibre for the Map page (LICENSES.txt)
scripts/selftest.py              pre-flight contract check — see below
data/teduh_history.csv           WEEKLY series — Fridays only — drives the Excel files
data/teduh_daily.csv             DAILY series — every run — drives the website
data/teduh_by_type.csv           sold/unsold by unit type, per run
data/teduh_unit_types_weekly.csv weekly unit-type series
data/teduh_price_bands_weekly.csv units and sold by price band, Fridays only -- Analysis Price tab
data/teduh_units.csv             per-unit rows for the classified Johor projects
docs/index.html                  the dashboard
docs/downloads/                  generated .xlsx and .pdf files
```

## Schedule

The refresh has **no `schedule:` trigger**. It is started by `workflow_dispatch`,
called once a day by a Cloudflare Worker (`cloudflare-worker/`, deployed as
`teduh-workflow-trigger`):

| Worker cron | UTC | Malaysia time |
|---|---|---|
| `17 23 * * *` | 23:17 | 07:17 next day |

From the Actions tab, **Run workflow → What to run → "Rebuild the site only
(no scrape)"** (added 30 Oct 2026) rebuilds from the data already in the repo
in a few minutes: no scrape, no APDL fill, and no weekly files unless it is
Friday. The Worker's dispatches send no value, so they keep the default and
still scrape.

**A pushed project reads only itself** (24 Dec 2026, to save Actions minutes).
`needs_scrape.py` names the new or changed rows and `scrape_teduh.py --only`
reads just their codes, then puts them among this morning's rows for the day in
projects.csv order -- the files come out the same as a full read. It reads
everything instead when today has no morning reading yet, or over 100 rows
changed. A row never read before is added even if the push did not name it, in
case its own run was cancelled in the queue.

Since 29 Nov 2026 a push to main that changes `data/prelaunch_finds.csv` or
`data/prelaunch_pages.csv` (the laptop run's `send_run.py --send`, or
"send held") starts the same rebuild-only run by itself, so laptop finds are
on the site minutes after sending. The launch watch's own commits to those
files use GITHUB_TOKEN and never start it.

A second refresh at 16:00 MYT (`0 8 * * *`) ran until **9 Oct 2026** and was
removed on her call, to keep Actions minutes down for a private repo.
It was deleted as a Cron Trigger in the Cloudflare dashboard (Worker ->
Settings -> Trigger events), which needs no redeploy; `wrangler.toml` was
updated to match so a later `wrangler deploy` does not bring it back. Mentions
of "the 4pm refresh" further down are history.

The launch watch (`watch-launches.yml`) has no cron either. It runs on
`workflow_run`: GitHub starts it when a refresh finishes, and a job-level `if`
keeps only the morning one (a refresh created in UTC hour 23), so the watch runs
once a day at about 07:55 MYT, right after the morning figures are in. It can
never overlap a refresh because it only starts once one has ended, and the
next is hours away. A manual run from the Actions tab always goes ahead.

GitHub's own cron used to run the refresh alongside this and was removed on
23 Aug 2026. Two reasons, in order of importance:

1. **Overlapping runs corrupt a Friday rebuild.** On 12 Aug 2026 a GitHub-cron run
   and a dispatched run overlapped. Both regenerated the same `.xlsx` and `.pdf`
   files; git cannot merge binaries, so the second run hit a conflict it could not
   resolve, died mid-rebase and left a detached HEAD. `concurrency` queues the
   second run but does not save it — it only no-ops on days where nothing changed.
2. **GitHub's cron is queued and unreliable**, often an hour or more late. That is
   the whole reason the Worker exists.

The launch watch kept a GitHub cron (01:53 UTC) when it was split out on 22 Sep
2026, on the theory that an hour's lateness would not matter. It ran five to six
hours late every day, and on 28 Sep 2026 it started at 07:49 UTC, inside the 4pm
refresh. The watch had found nothing, but it rebuilt the site anyway, and its
commit changed the `generated` timestamp on the single JSON line of
`docs/index.html` that the refresh was also rewriting. The refresh's rebase
conflicted; `git pull --rebase || true` swallowed it; `git push` then failed on
a detached HEAD and the afternoon figures were lost. Three things changed as a
result: the watch now runs on `workflow_run` after the morning refresh instead
of on a cron, it only rebuilds and commits when `data/teduh_watch.csv` or
`projects.csv` actually changed, and every commit step aborts a failed rebase
before retrying, so a real conflict fails visibly instead of leaving the
checkout mid-rebase. A Worker-dispatched watch was the first draft of this fix
and was dropped because redeploying the Worker needs a laptop or a keyboard
select-all in the Cloudflare editor, neither of which the iPad offers.

**The queue, fixed 23 Nov 2026.** Both workflows share the `teduh-refresh`
concurrency group, and GitHub keeps only *one* run waiting per group (a newer
waiting run cancels the older). Two things went wrong that morning. Merging PR
#64 during the 07:17 refresh queued a second refresh that then scraped on the
files as they were when it was *created*, missing the first run's commit, and
its push conflicted. And watches that were going to skip themselves (started
by later refreshes ending) took the one waiting place and cancelled her
Horizon 27 refresh. Now both checkouts use `ref: main` (latest main when the
run *starts*), and the watch's `concurrency` sits on its job under the `if:`,
so a skipped watch never joins the group. Still true: a refresh waiting
behind another can be replaced by a newer one -- harmless, since the newer one
starts from the latest main and includes the same changes.

The Worker holds a fine-grained PAT (repo-scoped, Actions: read and write) as an
encrypted secret named `GITHUB_TOKEN`. It is never in the repo or in the Worker
source — set it with `wrangler secret put`, or in the Cloudflare dashboard.

Note that GitHub auto-disables *scheduled* workflows after 60 days of repository
inactivity. That rule no longer applies here, since there is no `schedule:` left
to disable — but the daily commits keep the repo active regardless.

## scripts/selftest.py — run this before believing an edit is safe

```bash
python scripts/selftest.py
```

It imports every script, asserts the functions one module calls on another all
exist, and re-checks the handful of behaviours this repo has regressed on:
`block_of()`'s two-segment rule, that a roll-up never changes a sum, the
`"… units"` wording, and that every key in `block_groups.json` and every
`unit_types` name in `projects.csv` actually resolves. No network, no writes,
a couple of seconds.

It runs in two places:

- **`.github/workflows/selftest.yml`** — on every push and PR that touches
  `scripts/`, the config files or a workflow. This is the one that matters when
  editing in the GitHub web UI: a bad paste gets a red tick within a minute.
  Data-only commits are filtered out so the bot's daily pushes do not trigger it.
- **A pre-flight step in `weekly-teduh.yml`**, before the scrape, so a broken
  script costs seconds rather than failing part-way through a live run.

Why it exists: on 25 Aug 2026 `unit_types.py` was replaced by a hand-pasted copy
without `regroup()`, which `scrape_teduh.py` calls. Importing the module would
not have caught it — the missing name is only reached inside `main()` — so every
daily run died on its first project until someone noticed. The API section of
this test fails that case in seconds, by name.

Note that a failing pre-flight marks the run failed and prints the reason first,
but the later build steps use `if: always()` and will still attempt to run. That
is the pipeline's existing "publish what we can" behaviour, unchanged here.

## The three trackers

| tracker key | file | notes |
|---|---|---|
| `seputeh` | Seputeh Hills | 7 projects, has a Remarks column |
| `status13` | Klang Valley | 13 projects (renamed from "Developer Sales Status") |
| `johor` | Johor | 29 projects in three groups: Permas Jaya, JBCC, Others (added 17 Nov 2026; 4 more on 08 Dec 2026, plus The Iconic as a no-code placeholder) |
| `ukay` | Ukay | 17 projects, flat list, no group headings |

## projects.csv columns

`tracker, group, no, project, code, developer, launched, apdl, total_units, first_new, remarks, pin, unit_types, note_prefix`

- `code` may be comma-separated for multi-code projects; the scraper sums them.
  Parkland by the River is the example — two codes summing to 1,051 on 07.08,
  matching her figure exactly.
- Blank `code` means the project is skipped by the scraper and left blank in Excel
  (The Eclipse is currently in this state).
- `unit_types` names the key(s) in `unit_types.json` for classified projects.
- `group` is the Johor section heading (`Permas Jaya` / `JBCC`).

### apdl — the advertising-permit date

`apdl` is the **earliest** advertising-permit start date for the project: the
`Tarikh Sah Laku Permit Terkini` begin date, or the earliest entry under
`Senarai Permit Terdahulu` where the permit has been renewed. TEDUH's *current*
permit start is often years later than the first one -- Residensi Rimba Flora
reads 23 May 2026 today but first opened 23 May 2023, and 2023 is the answer.

It is stored per project rather than fetched each run, because it never changes
once issued and fetching it would mean a second API call per project.

It **replaced the Launched date column on 01 Sep 2026**, in every tracker and on
the website, and sits immediately before TOTAL UNIT. The `launched` column is
still in projects.csv but nothing renders it. Blank-code rows have no APDL date.

On the website the frozen columns are now `#`, PROJECT, APDL DATE and TOTAL
UNITS (`.stick` .. `.stick4`); APDL is dropped below 760px, where four frozen
columns would leave nothing for the figures.

### remarks vs note_prefix — two different jobs

A third rule sits on top since 02 Sep 2026: a remark the data has **outgrown**
is suppressed at build time -- everywhere at once, projects.csv untouched.
Exactly two families, matched against the whole remark only (lowercased,
trailing full stop ignored), never as a substring:

- "Not yet launched" (and variants) stops printing once the row has a code
  **and** recorded sales. MAIA's first sold unit is what prompted this.
- "No TEDUH code" (and variants) stops printing once the row has a code.

The rule lives as `stale_remark()` in both build_trackers.py and
build_dashboard.py, kept identical, and selftest.py checks the two copies
agree. A remark that merely *contains* one of the phrases is left alone --
"No unit found on TEDUH" (20Trees) is not in the list and still prints,
because it stays true.

Both feed the Remarks column, and picking the wrong one loses information.

- **`remarks` replaces the generated note outright.** Use it when the text is the
  whole story and block numbers would add nothing: Seputeh's unit-size lines,
  HillView's sale-scope note.
- **`remarks` = `-` means no note at all**, generated or seeded (added 17 Nov
  2026 for The Seed, whose 23 three-storey blocks made a note she did not want).
- **`note_prefix` is a standing caveat that keeps the live numbers after it.**
  Use it when the numbers matter but are misleading without context. Causewayz
  Square is the case: 1,421 of 3,692 sold reads as weak selling until you know
  Block C's 833 units were never released, so its `note_prefix` carries that
  sentence and the block breakdown regenerates behind it every run.

A generated note overwrites a seeded one whenever it is non-empty, so a caveat
left only in `data/teduh_history.csv` *will* be lost on the next scrape. That is
exactly how Causewayz's "Block C is not opened yet" disappeared. Anything that
must survive belongs in one of these two columns.

## Sort and filter on the tracker pages

Agreed with her 24 Nov 2026. Excel order is always the start; nothing here
touches projects.csv or the Excel files.

- **Sort**: tap a heading -- highest first (A to Z for names), then the other
  way, then back to Excel order -- or use the Sort menu. Pinned rows stay on top,
  group headings (Johor, CPI Land) keep her order and the sort runs inside each,
  blanks go last both ways.
- **Filter**: name / TEDUH name / code, APDL year, status, type, state. Ticks
  inside one group are either/or; groups narrow each other. A group with nothing
  to choose between is not shown.
  The panel is folded: one row of groups, one group's chips at a time, a Hide
  button, and it closes when you leave the tracker. Trackers under 10 rows
  (`FILTER_FROM`) have no Filter button; what is ticked always shows in a line
  above the table, so a closed panel never hides a filter.
- **Reach**: `view()` is the filtered, sorted tracker; `vis()` is the whole one.
  Table, cards, charts, picker and KPIs use `view()`, and KPIs print the
  whole-tracker figure under the filtered one. Unit-type tables always show in
  full. A filter pauses the Top view; a ticked status replaces the sold-out switch.
- **Reset**: leaving the tracker clears both. The address carries them
  (`#ecoworld?year=2025&state=Johor&sort=pct-down`), so a view can be shared.
- **Status** is one of Selling, No sales in 4 weeks, Sold out (her total units),
  No TEDUH code. "No sales" is net, Friday to Friday over four weeks, and nothing
  sold since; a project read for less than four weeks counts as Selling.
- **Type** is TEDUH's unit types in two buckets (`HIGH_RISE` / `LANDED` in
  build_dashboard.py); both = Mixed. Townhouses are landed. A type TEDUH invents
  is named in the build log until it is put in one.
- **State** is where the project is, from `data/project_places.csv`.

## Home, Project list and Weekly sales (built 24 Dec 2026)

Her calls, 24 Dec 2026, items 1-3 of drafts/visual-draft.html. Items 4-7 followed
the same day (see "The four charts of 24 Dec 2026" below); the draft's small fixes
were **not** agreed, so do not build them unasked.

- **Home** opens with four boxes, "Units sold each week, all trackers" and
  "Selling most since <Friday>", above Choose a tracker (a button jumps down to
  it below 900px). `home()` in analysis.js uses the Analysis page's own
  periods and phase joining, so each box ties to the analysis it opens.
- **Project list** replaced three long charts (Sold and unsold, Sell-through,
  Trends): one row a project, sorted by Since Friday, Sold %, Unsold or Excel
  order; 12 rows, then Show all. The mini bars share one scale across the list,
  printed under it; orange = units put back to unsold. A TEDUH code follows a
  name only where several rows share it.
- **Weekly sales** opens on the whole tracker, 12 weeks plus a pale bar since
  the last Friday; `picked()` is null then. A week is the sum of the table's
  NEW column (`weekSums()`), sold-out projects included, so it does not change
  with the sold-out switch. The 4-week average starts at the fourth week. On
  a Friday there is no pale bar and the labels say "This week" (`liveDay()`).
- The trackers keep TEDUH's wrong readings, because her Excel files have them,
  and name them under the chart (`GLITCH`). Only Analysis and Home leave them out.

**The four charts of 24 Dec 2026** (items 4-7 of the same draft):
- **Compare developers / places**: one ranked list (`rankTable()`) whose bar is
  always the figure being ranked. It is the table too; Copy and Excel carry the
  rest. Where more than half of a developer's projects were not yet read when
  the period began it shows "–" and says so: HCK read "0" over four weeks from
  one project of seven.
- **New launches**: sold % against months since the permit (`speed()`); circle
  size = units, hollow = no sales yet. A tap picks the nearest circle.
- **Launches by year**: columns, left to right; anything older than ten years
  (eight on a phone) is one "Up to ..." column (`foldYears()`). The table keeps
  every year.
- **Movement**: units put back to unsold run left in orange (`hbars()`); a phone
  puts the name above its bar.

## The Analysis page

`#analysis`, agreed with her 24 Nov 2026. `scripts/analysis.js` is put into the
page by build_dashboard.py; its header comment carries the agreed rules (what
"top" means, phases, years, pace, double counting) -- read it before changing a
figure. No AI and no server: a typed question is read by `parse()`, which names
the words it does not know and offers the nearest analyses rather than guess.

**Opens on Summary since 24 Dec 2026** (her calls that day, from
drafts/analysis-draft.html), with two more new tabs, Price and New launches:
- **Summary**: the four weeks to the last Friday against the four before, over
  projects read on all three Fridays; its sentences are worked out, not typed.
  No "check before quoting" list and no CPI Land comparison (her call).
- **Price**: sold % by list-price band, permits from two calendar years back.
  `data/teduh_price_bands_weekly.csv` is saved each Friday; "Sold in the last 4
  weeks" appears by itself once two Fridays 28 days apart are saved (8 Jan
  2027; 11 and 18 Dec 2026 were recovered from git).
- **New launches**: first APDL in the last 183 days.
- **Same name joins only within a state**: Scientex has a Daisy in Selangor and
  in Perak, a Jasmine in Selangor and in Penang. Such names show their state.
- **`GLITCH` in analysis.js** skips readings TEDUH got wrong, on this page only:
  Armani Hallson KLCC 22 Nov - 15 Dec 2026 (she confirmed). TEDUH was under
  maintenance 15-17 Nov 2026 (`DOWN`, marked under the weekly chart).
- **No sales** leaves out projects TEDUH shows as sold out though her total is
  higher. There were 48 when built; none since their totals were set to TEDUH's
  the same day (see Settled data decisions).

The five older analyses: Top, Pace, Compare developers / places, Compare projects,
Launches and unsold. The address carries every setting, so an answer can be
shared. Excel files are written by hand (`xlsx()`), no library. A row showing
more sold than its total (Emilia: 80 of 24 on 23 Nov 2026) is left out and named.

Added 26 Nov 2026, her calls:
- **Top → Rank by → Time to sell out**: APDL date to the first reading at 100%,
  drawn on a timeline. Solid = seen selling out; pale "≤" = already sold out at
  its first reading, an upper bound (TEDUH gives no sale dates). Sold % ties at
  100% go to the faster sell-out.
- **Compare projects chart** shows only the picked Period; "Units sold in
  period" ends on the table's Sold in period figure.
- **Select to compare** (tracker bar): tapping names ticks them, up to 6, kept
  across trackers; Compare opens them fresh in Compare projects. Off, Clear or
  Compare drops the ticks. `SELECT` / `TICKS` / `cmpbar()` in build_dashboard.py.

## The new-launch watch

`scripts/watch_developers.py` runs in its own workflow (`watch-launches.yml`,
started by GitHub when the morning refresh finishes) and answers "did a developer I track
register something new on TEDUH?". It probes one code past
each tracked developer's highest known phase (new registrations always take
the next `-N` -- MAIA arrived as 30141-2, Binastra Cochrane as 31332-1), and
re-checks registered-but-unlicensed codes for a permit; Ukay Spring sat that
way as 8763-2 for months. Known phases come from projects.csv,
data/projects_index.csv and the watch file itself, so nothing is probed twice,
and the network manners are imported from fill_apdl.py.

Finds go to `data/teduh_watch.csv`. The website then shows a **+N badge** on
that developer's tracker button and an orange note above the table, for
`BADGE_DAYS` (2 -- her call, down from 7) from `first_seen`. **A find that
already holds a sales permit is appended to its developer tracker in
projects.csv automatically** (registered TEDUH name, SPV, TEDUH unit count),
so the note reports something that happened; a permitless find waits and joins
the day its permit is issued. The four **area trackers are never written to**
-- which projects belong to Seputeh, Klang Valley, Johor or Ukay stays her
curation -- and nothing is emailed either way.

Since 15 Dec 2026 (her call) a new phase shows only on its **developer
tracker** when it has one, never on an area sheet that merely holds one of
its projects: KSL's 3390-89 / -90 had shown on Johor because Jewel
Residences (3390-83) is there, and read as joining Johor. A developer that
lives only in area sheets (Plenitude on Johor) still shows there.
`badge_trackers()` in watch_developers.py; selftest.py checks it.

`data/teduh_watch_extra.csv` (`value,label,trackers`) lists what projects.csv
cannot imply: a dormant code to watch for a permit (`8763-2`), or a bare
developer code to watch for phases. `trackers` is a semicolon list of tracker
keys whose button should carry the badge.

A bare developer code whose `label` is the exact name of a **code-less row**
in one of its `trackers` (case aside) claims that row: `31361` -> THE SHANG
RESIDENCE, `31510` (SUCCESS GLO SDN. BHD.) -> Majestic PD Township*. Since
03 Nov 2026 (her call: "I want to confirm first") every phase found under a
claimed code is a **`name-match` notice on that row** -- purple, never
auto-added, permit or not. Her Accept fills the code into her row; Dismiss
changes nothing. The claim lapses once the row has a code. Logic is
`claimed_rows()` in watch_developers.py; selftest.py checks it.

Since 04 Sep 2026 there is also a **name watch**: every projects.csv row with
a blank code gets a TEDUH `q=` search on the most distinctive word of its
marketing name (generic words -- taman, residensi, park -- are skipped). A hit
that is not already tracked, in the register snapshot, or in the watch file
becomes a `name-match` notice: badge plus a "possible TEDUH match for X" note.
Name matches are **never auto-added** -- registered names rarely resemble
marketing names, so the match is a guess for her to confirm. This is how a
code eventually surfaces for Aetas Taman Desa, Chin Hin Ulu Kelang and
Villaria without anyone re-searching by hand.

Since 12 Oct 2026 the name watch searches **every** distinctive word, not just
the longest, and also matches the newest registrations from the SPV sweep
locally with hyphens and apostrophes closed up. Hanya Wahyu (31436-1) is why:
TEDUH registered it as RESIDENSI HAN-YA WAHYU, and its `q=` search for "hanya"
does not match HAN-YA.

**Every detail is compared before anything is a match** (her rule, 29 Dec
2026; `scripts/match_developers.py`, its header has the points). Until then one
detail decided: a family name, else an email domain, and for a no-code row one
shared word; 18 of the 36 notices she had answered were wrong.
- **Company**: parent company, name, email, both phones, office, registered
  address, website, each against every developer tracker. A family name alone
  is not enough (LAGENDA ETIKA's parent is ACME); a stated parent or a group's
  email that is somebody else's counts against. Email, phone, address or parent
  count only when a quarter of the companies sharing them are that tracker's.
  The parent is only on the project list, so data/teduh_companies.csv keeps it.
- **Project on a no-code row**: the company, plus how much of her name is in
  TEDUH's (rare words count most), its number, place and units. The developer's
  own project that fits no row is a `new-spv`, not a name match.
- **Shown**: the `why` column of teduh_watch.csv, printed under each purple
  notice -- what matches, what does not, what TEDUH leaves blank.
- **Tested** 29 Dec 2026 with each company hidden in turn: 265 of 281 tracked
  ones recognised (235 before), one given to the wrong tracker (Maju Teluk
  Batik: Setia Awan's, on Lagenda's email and phone), and all 36 of her past
  answers come out as she gave them. selftest.py keeps the telling ones.
- `@domain` lines in data/developer_families.csv give a tracker a sister
  company's email: MGB (LBS's subsidiary), Shang Height (Lagenda's).

**Developers with a licence and no project yet** (her ask, 29 Dec 2026: "a
banner for me to check, it doesn't get a row in the table but it should be
recorded"). TEDUH's senarai-projek-berlesen page lists a developer from the day
it is licensed, a median of 137 days before the first permit on the 44 newest
tracked ones; the rest of the watch reads projects, so could not see them.
`scripts/new_developers.py` runs last in the watch: the newest codes every
morning and one older hundred in turn (from 30000, about March 2022), some ten
questions. The list must be asked by code (`developer-swasta?q=315&type=kod`);
unfiltered it times out.
- A company that matches is one line in a purple "Check: N companies look like
  ..." box on that **developer page** (never an area sheet), and in the +N.
  **Never a row, never projects.csv.**
- Approve (one, or "Approve all N") puts it under a folded "On record" line;
  Dismiss ends the company's notice. A later answer replaces an earlier one.
- **A dismissed company's first project still comes back to her** (her call,
  30 Dec 2026): compared afresh, with the parent company TEDUH gives only once
  there is a project, and if it matches a purple notice opening "You dismissed
  this company on ...". Dismissing that project too ends it (`ND.quiet()`);
  only a project whose name fits a no-code row of hers is offered after that.
- When its first project appears it is an ordinary purple new-spv notice, saying
  she approved the company, and the record turns to `project`.
- First run: 33 companies waiting. Developers on area sheets only (Paragon
  Globe, Kimlun, Tan & Tan...) get none.

`data/teduh_emails.csv` exists since 24 Dec 2026: Brightwood (31234-1, permit
2 Oct) registers `@armanigroup.com.my`, but the only tracked SPV on that domain
(31000, added 23 Nov) was "not found" in the crawl, so the watch passed it by.
fetch_details.py now saves each tracked developer's email as it reads the
codes, about weekly. Still not catchable: a new SPV that shares nothing with a
tracked one -- a placeholder row (the name watch) is what finds those.
SkyWorld's SPVs all use one Gmail address, and SKYSANCTUARY DEVELOPMENT (20093)
had gone by (her call, 27 Dec 2026: count it as SkyWorld's own). The "very same
webmail address" detail above does that; selftest.py keeps the case.

The sweep reads **15 pages** of the listing since the same day (it was 5). The
listing is in developer-code order, not date order: J Rayon (31147-1, a Platinum
Victory SPV, registered 20 Nov) sat on page 7 and was never seen.

**Colours on the site.** Finds that need her judgment -- `new-spv` and
`name-match` -- are never added, and show **purple**
(`--check`): a purple-tinted "Check:" banner and a purple `+N` on the tracker
button. Finds the watch added or that are informational keep a blue-edged
"Auto:" banner and an orange `+N`. A button can carry both pills.

**Purple stays until she answers it** (orange keeps `BADGE_DAYS`). The banner's
"Resolve…" link reveals two links to GitHub's new-file page, pre-filled as
`data/teduh_watch_resolved/<code>` containing `accept` or `dismiss`. Tapping
Commit there is the confirmation; only someone with write access to the repo
can, so a stray tap by a viewer does nothing. That push starts the refresh,
whose first step, `scripts/apply_resolutions.py`, applies it before the scrape
decision:

- accept on a `name-match` fills the code into the code-less row it matched
  (her name and total units stay) -- never a new row;
- accept on a `new-spv` appends a row to that developer tracker;
- dismiss marks the find `dismissed` and changes nothing else.

The files stay as the record and re-applying is a no-op. A new-SPV find whose
name also matches a code-less row in the same tracker is recorded as a
name-match on that row, so accepting it cannot duplicate the row (Hanya Wahyu
matched both ways). A guess whose permit arrives keeps its kind -- it is
never auto-added on permit day.

The script swallows its own failures -- a missed probe is caught on the next
run, and the watch must never cost the day's sales figures. Since 3 Dec 2026 it
also keeps to a **25-minute budget** (`BUDGET_MIN`, under the step's 35-minute
cap): that morning TEDUH kept timing out, the step was killed at 55 minutes
and every find was lost, because the watch file is only written at the end.
Now it stops asking TEDUH when the budget is spent, writes what it has, and
saves the developer code its phase walk reached in
`data/teduh_watch_progress.json`; the next run starts there and wraps round.
The file exists only after a cut-short run and is deleted by a full one. On a day it finds
nothing it commits nothing: the site rebuild and the commit are skipped, since a
timestamp-only commit is what collided with the refresh on 28 Sep 2026. Sabah, Vietnam and industrial projects can never appear
here: they are outside TEDUH entirely.

## Pre-launch watch -- rows with no code yet

Added 29 Oct 2026, phase 1 of 6 (design agreed with her the same day). The
site's **Pre-launch** button (in the Areas row) lists every projects.csv row
with no TEDUH code, with what has been seen of it, closest to launch first. A
row leaves the list the day it gets a code; its finds stay in the files.
`data/prelaunch_off.csv` (`tracker,project,note`, 25 Dec 2026) lists the
no-code rows she took off Pre-launch: finished projects TEDUH never listed
(Villaria). Since 29 Dec 2026 **the page is homes only** (her call: "remove
commercial or industrial from pre-launch"): a row whose closing bracket says
industrial or commercial is off by itself (`not_homes()`); one whose name does
not say it goes in the off file. Mixed projects, suites and
serviced apartments stay: suites on commercial land are homes. Editing the off
file on main rebuilds the site. Rows off stay on their tracker; the page and the daily and Firecrawl
watches skip them (`no_code_rows()` in watch_prelaunch.py).
The 11 such rows of that day (The NeX Phase 2, Lot 149 @ KLCC, Binastra Business
Park, EBP 8, IBTEC South, KLOOP, Meria @ Cybersouth...) were then **deleted from
their developer trackers too** (her call, same day). Do not add them back. Their
12 finds lines stay as dismissed notices ("row deleted 29 Dec 2026"), which is
what stops the article check from offering them again: keep those lines.

- `data/prelaunch_finds.csv` -- one line per sign of life (an ad, a news item,
  an agent page): stage, event date, ad start date, permit, developer or agent
  page, number of ads, price from, note. Stage is one of `STAGES` in
  build_dashboard.py: Register interest, Private viewing / VVIP, Gallery opens,
  Official launch, Launched. Fields not stated in the source stay **blank or
  "not shown" / "not stated" -- never a guess**. A blank `project` means a new
  project in one of her areas, not on any tracker: a purple Check notice.
- `data/prelaunch_pages.csv` -- pages to keep looking at (agent sites with
  floor plans, RSVP / landing pages, microsites). Store URLs **without**
  tracking codes (`gclid`, `gad_source`, `gbraid`): the agent sites she finds
  come from Google search ads and carry them.
- Both are keyed by tracker + project name, the only key a no-code row has;
  selftest.py fails a line that matches no row.
- The tracker that owns a row shows a blue "Seen:" line and a blue count on
  its button. Blue = information, nothing added. **Nothing in the pre-launch
  watch ever writes projects.csv** -- an accept (phase 4) is always hers.

**How a no-code row is named matters** (28 Dec 2026, when she had the 44
untracked projects of a launch-news search added: seven, then the other 37
lines as 40 projects, Capital City Mall on both SKS and MB World). The rules
read the bracket at the end of the name, in `site_named()` / `not_homes()`:
- **"Taman Desa (Maxim site)"** -- no marketing name yet: the place, then a
  bracket ending in site, project, land or township. The place counts only next to
  the developer's name, two developers' sites in one place stay two rows, and
  the row gets no picture (no building yet), no brochure check and no TEDUH
  name search. When the project gets its name, rename the row (its lines in the
  prelaunch files too) or fill it through Suggest a project.
- **"BBR North @ Kuala Selangor (industrial)"**, **"(commercial)"** -- TEDUH
  lists homes only, so there is no TEDUH search, and since 29 Dec 2026 the row
  is not on Pre-launch either and nothing watches it.
- Rows named by place have their news searched once in seven days
  (`news_today()`); it looks back 30 days, and the step had used 466 of its 540
  seconds before them.
- The name watch keeps a TEDUH hit only when her word **starts** a word of the
  registered name: q= matches inside words, so "tiara" brought every Mutiara.
- The type (residential, mixed, commercial, industrial, or not stated) is in
  each row's `note_prefix` and in its find. "due 3Q2026" = the date passed with
  no launch report found.

Her own method, which the watch copies: search the project or area keywords,
collect agent sites and Lowyat threads (Property Talk and Property Q&A), then
**verify** each one -- the same name can be another project (Shang Villa,
the Melaka Shang Height projects), and a correct find can carry a different
name (HAN-YA). Verification is shown as evidence for her to judge, never
decided silently.

**Phase 2, the daily GitHub sources** (built 30 Oct 2026, approved plan):
`scripts/watch_prelaunch.py`, a step in watch-launches.yml after the
developer watch, 10-minute cap, `continue-on-error`. It reads Google News RSS
(one search per no-code row; the area-word searches ended 2 Dec 2026), the `developer` / `sitemap`
/ `forum` rows of prelaunch_sources.csv (rows whose probe says blocked,
browser only, laptop or untested are skipped; social rows are for the laptop
Run C) and the saved pages. It writes only data/prelaunch_finds.csv (status
"new") and its memory, data/prelaunch_seen.json -- **the first run with no
memory file is a silent baseline**. Ticks per find: name, place, developer,
size, current (6 months), not resale; Strong = name + place + developer +
current + not resale (her rule, 29 Oct). Place words come from the name after
"@", an area tracker's words, and data/prelaunch_places.csv (projects.csv has
no place column). One-word names ("The Eclipse", "Permas") are searched and
count only next to their developer (`"The Eclipse"` alone is solar eclipses).
News looks back 30 days, except each no-code row's first search, which has no
date limit (seen.json "backfilled" lists the rows done; name-only and area
matches from it are dropped). `--report FILE` lists what it would find and writes nothing.
Strong-find emails (a GitHub issue) are **not switched on yet**: her choice
was to watch the page for a week first.

On the page, a row pools its finds: stage and event date from the furthest
stage, the other columns from the newest find that stated something, facts
merged, and a Source line linking each find's exact ad, post or article. A
"Seen:" line on a tracker opens Pre-launch at that row, outlined.

**Phase 4, her Accept / Dismiss** (built 30 Oct 2026): each purple "Check:
new in ..." notice has a "Resolve…" link (Add to the area tracker / dismiss),
and each source in a project's pop-up has "Wrong project? Dismiss this
source". Like the developer watch, each opens GitHub's new-file page for
`data/prelaunch_resolved/<find id>` = accept | dismiss; committing it is the
answer. The refresh runs scripts/apply_prelaunch_resolutions.py right after
apply_resolutions.py: dismiss marks the find dismissed; accept on a
new-in-area check adds a **code-less row** to that area tracker (name,
developer, units from the notice; "accept Other Name" overrides the name);
accept on a row's own find marks it accepted. The find id is a hash of
seen, tracker, url and note (never project or status, which an answer
changes) -- `find_id()`, shared with build_dashboard.py. selftest flags an
answer file whose find has gone.

**TEDUH status for a no-code row** (built 03 Nov 2026): some no-code rows
hang on TEDUH codes that are deliberately not tracked. 8 Conlay (Armani) is
KSK Land's suspended project, 14159-1 Block A and 14159-2 Block B under
DAMAI CITY SDN. BHD., being taken over by Magna Prima (to be renamed Hallson
Group); her suspended-era figures are in its `note_prefix`. A relaunch may
rename it, which the "Conlay" name watch would miss, so
`data/prelaunch_teduh.csv` (`tracker,project,value,label`) lists the codes
and `watch_prelaunch.py` reads them first every run: registered name, SPV,
TEDUH status, current permit start/end, permits on record, units and sold
(one detail + one unit-list request per code). The first reading is a find
(the row's TEDUH status); after that a find is made only when one of those
changes, listing old -> new. A bare developer code (`14159`) is also probed
up to 3 phases past the highest known, so a 14159-3 shows up and is followed
from then on. Finds are kind `teduh`, stage blank, with the permit in the
Permit column; memory is seen.json `teduh` / `teduh_next`. Like everything
in the pre-launch watch it never writes projects.csv -- the codes go on the
row only when she says so. Not in teduh_watch_extra.csv on purpose: there
the old expired permit would read as a new one and auto-add a duplicate row.

**Brochure check** (built 21 Nov 2026, her ask: "if the developer's site
uploads its brochure with the APDL but you have to click it to open the PDF,
will the run catch it?" -- it did not). `scripts/watch_brochures.py` is its
own step in watch-launches.yml after the pre-launch watch (8-minute cap,
420 s budget, `continue-on-error`, `pip install pypdf==6.19.0` -- the only
package any watch step installs). Every advertisement must carry its permit,
and the permit number's first part is the TEDUH code
(`20164-3/06-2028/0447(N)-(S)` = 20164-3), so a permit for a no-code row is
the strongest pre-launch sign and the code it needs. Each run reads: the
no-code rows' saved pages (all kinds but social); each developer front page
and listing page (same rows and skips as the pre-launch watch); then up to
150 project pages one level down -- pages whose link names a no-code row every
day, never-read pages next, the rest after 7 days (the first full run read
63 project pages, so the first sweep of every site takes a few weeks; the
log says how many pages named a no-code row and how many are still unread);
then up to 40 PDFs it has never opened, permit files first ("APDL",
"-AP-", "lesen", "permit" in the name or link), then brochures. Company
paperwork (terms, annual reports, careers...) is skipped, PDFs over 20 MB
are skipped, each PDF gets 40 pages and 30 s, a scan has no text (no OCR).
A permit whose code is on no tracker (and not in prelaunch_teduh.csv), on a
no-code row's saved page or next to the row's name on its developer's site,
is a find: kind `permit`, the number and validity in the Permit column,
Strong on developer pages, Possible on agent or landing pages. One find per
row and code. A code that matches no row is only printed in the log. Memory
is data/prelaunch_brochures.json. `--report FILE` (with `--only <developer>`)
writes nothing. The Myra trial (20 Nov) read the right code from 9 of its 10
project pages; MG1D's APDL is a scan. It needs real site addresses: 13
developer sites redirected to another host and lost their links until
the same-site test learned to ignore www and follow redirects (`site_of()`).

**Pre-launch pictures** (built 5 Nov 2026, her rules): each card can show one
picture of the **whole building, never a logo**, from **credible sources only**
-- the row's `official` pages in prelaunch_pages.csv, the developer's website
in prelaunch_sources.csv (not its front page), or an established news site
(`NEWS_OUTLETS` / `NEWS_HOSTS`). Never agent sites, portals, forums or social
media. Pictures are **linked to the source, never copied**, lazy-loaded on
the Pre-launch view only. `scripts/prelaunch_images.py` takes each page's
preview picture (og:image) and drops logo-named, event-named (opening
ceremony, award), small (<600px), square and shared pictures; a news story
must name the project and not be about an event. The first test turned up
The Eclipse's opening ceremony and an LBS awards photo for Sherwood -- that
is why the event rules exist -- and wrongly dropped EdgeProp's Selayang
Mulia render for "brand" in its name, so "brand" is not a logo word. Her
"Wrong picture? Remove" link files `data/prelaunch_images_removed/<id>`,
which triggers a rebuild-only refresh. `--report` writes nothing;
`.github/workflows/prelaunch-images-test.yml` runs it on any claude/ branch
push and shows the pictures on the run's Summary page.

Still to come: crt.sh and a search API. From GitHub,
PropertyGuru, iProperty, EdgeProp listings, Bursa and six developer sites
(Armani, UEM, Lagenda, Shang Height, Maxim, Majestic Gen) are blocked --
tested 29 Oct 2026 with scripts/probe_sources.py (Shang Height's address was
wrong then; shangheight.com is untested).

**Firecrawl test** (built 21 Dec 2026, her ask: "can I use firecrawl for the
pre-launch page?"). `scripts/firecrawl_test.py`, run by
`.github/workflows/firecrawl-test.yml` on a claude/ branch push or from the
Actions tab, **writes nothing**. It asks Firecrawl Cloud (firecrawl.dev) for
the developer pages the daily run skips (the same probe-word test) plus Mah
Sing and Titijaya, which GitHub has been refused (403) since 9 / 21 Dec
although marked ok. It also runs a web search for four no-code rows, and
puts the result on the run's Summary page next to a plain fetch from
GitHub. A page counts as read only when it names one of her projects. It asks
**without a key** (Firecrawl's keyless free tier) unless a
`FIRECRAWL_API_KEY` secret exists -- hers to set, never in the repository.
About 20 credits a run. Not expected to help with social media (Run C):
login walls stay. Not a watch step; nothing uses it until she decides.

Results, two runs on 21 Dec 2026 (35 credits, no key, never a 429):
Firecrawl read 23 of 24 pages (one 60 s timeout, CPI Land), always on its
basic proxy. From GitHub, **Mah Sing, UEM and Titijaya were refused both
times** and **Exsim** came back without its projects (it needs a browser);
Firecrawl read all four (Exsim: 19 of her projects). **Armani, Lagenda and
Maxim flip**: a 12-word page from GitHub in run 1, the real page in run 2.
**Sunway, Majestic Gen, Shang Height and CPI Land read fine from GitHub both
times**, so their "blocked" / "untested" probe notes are out of date. The
search found real leads the watch lacks: the Berita Harian article (the
news search is English only), agent pages, Facebook group posts. It also
returned much noise: resale listings in the old Taman Selayang Mulia
township, and 5-7 copies of one agent site's tag pages. "Majestic PD
Township" got 0 results. The watch's resale words miss Malay "dijual".
Same day, her call: those four probe notes were set to "ok -- read from
GitHub in the test runs of 21 Dec 2026", so the daily watch and the brochure
check read them now. (They first said "in the Firecrawl test", which became
a skip word an hour later; the stand-in run caught it, and selftest.py now
fails an "ok" note that contains any skip word.)

**Pre-launch via Firecrawl, every 2 days** (built 21 Dec 2026, her calls:
"Build it every 2 days", then "New-project notices").
`scripts/watch_firecrawl.py` is a step in watch-launches.yml after the
brochure check (8-minute cap, 420 s budget, `continue-on-error`).
- **Which sites**: prelaunch_sources.csv developer rows whose probe note
  contains `firecrawl` -- Mah Sing, Exsim, Titijaya, Armani (two rows), UEM
  Sunrise, Lagenda, Maxim Global. "firecrawl" is in `SKIP_WORDS`
  (watch_prelaunch.py, shared with the brochure check and the test), so
  GitHub no longer tries them. To move a site, edit its note.
- **When**: the script runs only when two days have passed since
  `last_run` in data/prelaunch_firecrawl.json (`--force` overrides) and
  stops asking at `MONTH_CAP` (800) credits in a month, under the keyless
  tier's 1,000. One credit a page, about 15 a run (~240 a month): each
  front page and up to three project lists (`listings()`: the daily watch's
  rule plus hyphenated lists such as Maxim's /project-portfolio/ and
  Lagenda's /our-development/). A list that leads to more lists is followed
  one step further (Maxim: /project-portfolio/ -> /ongoing-projects/); a
  completed-projects list never is (no launches there). A developer with no
  tracker (Titijaya) reads only the daily watch's lists. A page already read
  in the run is not asked again (Armani's front page lists its own
  our-developments row).
- **Finds on no-code rows**: the daily watch's own rule, ticks and Strong /
  Possible, source "<developer> website (via Firecrawl)". Links the daily
  watch already judged (prelaunch_seen.json) are not judged again.
- **New-project notices**: a same-site link under a project word
  (`PROJECT_PATH`: /project, /property, /development, /our-development,
  /project-portfolio...), no query or language copy, not a search, guide,
  loyalty or policy page, a state (/our-development/perak/), a region or
  category filter, or a /page/2/ (`project_link()`) -- or, on a site whose
  addresses carry no project word, a link on a project list that the front
  page does not carry (Maxim's /residensi-max-ii/) -- that was not on that page before and
  is not one of her projects (`tracked_as()`) becomes a finds line with no
  project on the developer's tracker -- the purple "Check: new in <tracker>"
  banner. Its note opens "Name (Developer) -- ...", so Accept adds a code-less
  row with both. A page's first read is silent (it only remembers the
  links), so nothing on the sites today is reported. More than `REDESIGN` (6)
  new project pages on one site in one run is taken as the site changing
  its addresses: remembered, named in the log, no notices. No notices for
  Titijaya (no tracker of its own) or for area trackers (the site does not
  show their notices).
- **Her project or a new one** (`tracked_as()`): the link's words or address
  are her name, or start or end with it where the rest is a place or a kind
  of home -- Mah Sing writes SEO addresses (/old-klang-road-condo-m-aurora,
  /penang-new-condo-m-zenni), Exsim adds the place (/the-queenswoodz-bukit-jalil),
  /mmira is M Mira. A number or phase word in the rest makes it new ("M
  Aurora 2", /allamanda-3-meridin-east). A one-word name (five letters up)
  counts this way only on its own developer's site: Exsim's Hanaz claims
  /hanaz-suites-kl-city-centre, Scientex's Jasmine never claims Mah Sing's
  /pasir-gudang-house-jasmine. Filler words (Residensi, Residences, Suites,
  The) are ignored: /hana-residences is Residensi Hana. On the 21 Dec 2026
  test runs this put 20 of Mah Sing's 42 pages, 24 of Exsim's 30, 7 of
  Armani's 9, 3 of UEM's 4, all 3 of Lagenda's and 3 of Maxim's 4 on her
  trackers; the rest are projects she does not track (and Exsim spells
  Causewayz Square without the z).
- Writes only data/prelaunch_finds.csv (appends), its memory and its
  "firecrawl" line in data/prelaunch_runs.csv. Never projects.csv. The key
  (if any) is the `FIRECRAWL_API_KEY` secret, never printed. A refusal
  (401, 402, a 403 about the key or address) stops asking at once and is
  logged; the run goes on.
- `--report FILE` reads and lists, writes nothing:
  `.github/workflows/firecrawl-watch-test.yml` runs it on a claude/ branch
  push. selftest.py runs it against a stand-in Firecrawl in a temp folder.

**New launches by developer, a test** (built 28 Dec 2026, her "Build the
test", after a hand search found 47 projects the watch had missed: it searches
news by the names of rows already listed, never by developer).
`scripts/find_new_launches.py`, run by `.github/workflows/new-launches-test.yml`
on a claude/ branch push or from the Actions tab, **writes only its report**;
no watch step runs it. Results that day:
- **News** (one Google News search a developer tracker, `NEWS_NAMES`): 22
  headlines flagged in 60 days, 13 in the last 30. One was a project she does
  not track (Setia EcoHill 2 Business Park, industrial); most of the rest were
  rows of hers the headline does not name (LBS "The Reserva" = Sherwood
  Residence, Paramount "Jalan Ampang" = The Ashbourne). Over a year of news it
  names about 10 of the 47. Headlines only: a site named inside a story is
  never seen. 64 searches in one run brought a 429 on the last.
- **Developers' own sites** (`own_page()`, which needs no project word in the
  address): 4 new pages in five weeks -- two hotels, a landing page and one new
  phase (The Ambers). It shows 2 of the 47 (Binastra Embassy, Tanjong Malim
  Hi-Tech Park); the other three it lists are older neighbours of the same
  name. Both pages were there when the watch first read the site, so a live
  check would have stayed silent on them.

**Opening the articles: Crawl4AI and Firecrawl compared** (28 Dec 2026, her
"cant just use it for articles?"). Nine developers, 32 of the 47 missed
projects; matches checked by eye. Headlines alone named 5. Crawl4AI (from a
Claude session, articles picked by hand) named 20. **Firecrawl named 21**,
without a key, from GitHub (a report-only test, since replaced by the live
script below), in two goes: 14 with web results only, 7 more for the five developers it had nothing for once news
results (`"sources": ["news", "web"]`) were asked for too. Neither found
SkyWorld's three or Radium's two.
- **Free tier speed limit**: refused (429) after 56 requests in one run. Do a
  few developers a day, never all 32 at once.
- **Credits**: a search is 2 a source (news + web = 4), an article 1, and
  Firecrawl's own list of the projects in an article 5. The two runs cost 177.
- **Its own list is good enough to use**: it had 13 of the first run's 14, the
  14th (Corus Hotel) without its name. A list entry with no name, or an
  existing township (Kulai, Kuantan), is noise.
- A place in the text proves nothing by itself: Alam Damai was Maxim D'Parc,
  Batu Kawan was Seiras, Putrajaya and Mont Kiara were sidebar links.

**Article check** (built 29 Dec 2026, her "Build article check").
`scripts/watch_articles.py` is a step in watch-launches.yml after the Firecrawl
site step (8-minute cap, 420 s budget, `continue-on-error`).
- **One developer a day**, the one checked longest ago (never checked: the
  biggest trackers first), so each about once a month. What to search for is
  `NEWS_NAMES` in find_new_launches.py; a new tracker not in it is searched by
  its label. When nothing is written about a developer the next is tried, up to
  three.
- One search (news + web, a year back the first time, then since a week before
  its last check), up to 4 articles opened (news outlets first), Firecrawl's
  list of projects from the 2 fullest. About 18 credits a day (15.5 on
  average in the first test).
- **Shares the 800 credits a month** with the site step and keeps 8 a day back
  for it (`SITE_DAILY`), so articles never cost that step a run.
- **A list is a machine's reading, so it is checked** (`judge()`): the name
  must stand in the article's own words; a GDV, land size, launch date or unit
  count is kept only within 300 letters of the name. "Completed" is not
  believed when TEDUH has a permit under 3 years old: the first test had M
  Astra (10168-4, permit Nov 2025) as completed.
- **What is hers already** (`Hers.project()`): the row's name, its bracketed
  names, TEDUH's names for its codes, on any tracker; accents, Roman numerals,
  "Residensi", "Taman" and the developer's own name ignored. A name that adds a
  number is new ("M Aurora 2"); **a phase or tower of a project of hers is
  not** ("M Legasi 1 Phase 3") -- the developer watch reports a new phase when
  TEDUH gives it its code. Earlier notices count, dismissed ones too, but one named "(commercial)"
  or "(industrial)" does not hide homes built there later. When the
  news calls a row by another name, add that name to its places in
  data/prelaunch_places.csv (The Reserva = Sherwood Residence). An unnamed site is taken as hers
  only when a row's name or TEDUH's name says that place and nothing else; next
  to a named project of hers it is a notice that names the row. The Actions log lists everything left out, with the reason.
- **Left out as noise** (the first run on Gamuda, UEM, Exsim and Chin Hin gave
  13 notices, about half of them this): a township one company has had three
  or more TEDUH phases of for over 3 years (Horizon Hills); a project "under
  construction" or "mixed" with no figure or date said of it (Gamuda Cove); an
  article whose own page is over 400 days old, whatever date the search gives
  (a 2021 story came dated March 2026); anything overseas.
- **Homes only**: an industrial or commercial project is left out, and the
  Firecrawl site step gives no notice for a page named so (`trade()` in
  watch_prelaunch.py). Lists call suites and serviced apartments commercial:
  those stay, as "homes on commercial title".
- **When in doubt it is a notice, not a skip**: "a site in SS15" is shown with
  "you already have 'Haus on 15' there". One tap dismisses it; a project
  dropped wrongly is never seen.
- **A find** is a purple "Check: new in <developer>" on the Pre-launch page
  (a data/prelaunch_finds.csv line, kind `news`, no project): type, place,
  launch, GDV, the article's own sentence, and the TEDUH code when the name is
  in data/projects_index.csv. Accept adds a **no-code** row even then: put the
  code in with Suggest a project. A site with no name yet is written her way,
  "Senawang (Lagenda site)", and needs a figure, a date or the word "upcoming"
  or the like. A new
  name in a place where she has a "(... site)" row says it may be that row.
- Another tracked developer's project goes to that developer's tracker; area
  trackers never get one. Never writes projects.csv.
- **Tested on 16 developers, 29 Dec 2026** (report only). The last run, on
  three it had never seen (Scientex, Malton, Platinum Victory), listed 11
  projects and gave 2 notices: Vista Danau Kota (9832-8), untracked, and
  Scientex Jawi, which is TEDUH's name for her Iris and Camellia. The news, TEDUH
  and her rows can hold three names for one project, so **look a new name up by
  its TEDUH code and company before calling it untracked**: Embun Hill is her
  Taman Bukit Embun, Aurora II may be one of her Setia Bayuemas rows.
- `--report FILE --only maxim,lbs` writes nothing:
  `.github/workflows/articles-watch-test.yml` runs it on a claude/ branch
  push, and judges the same lists on the projects.csv from before the 47 were
  added. selftest.py runs it against a stand-in Firecrawl.

## The Market page -- NAPIC (built 8 Dec 2026, live 10 Dec 2026)

Her calls, 8 Dec 2026: NAPIC (JPPH) recorded home sales get **their own page**
(`#market`, next to Analysis), because NAPIC is about areas, not her projects;
and her projects are linked to NAPIC **only where she confirms the match**.

- **Source**: NAPIC's open-data Tableau Public workbook (a .twbx; the data is a
  .hyper extract read with `tableauhyperapi`). Kept: KL, Selangor, Putrajaya,
  Johor; residential sales plus serviced apartments and SOHOs (NAPIC files
  those under Commercial). 266,134 sales, 2021 Q1 to 2026 Q3 when built.
- **The file thins out from Q4 2024**: about a quarter of the earlier sales
  per quarter, in every state. Prices still look sound; counts are not a
  trend. The page says so under the chart. Do not draw sales-count trends.
- **Areas**: KL and Johor Bahru by mukim, everything else by district (NAPIC's
  finest level is the mukim; TEDUH gives only a district).
- **Figures**: "typical" = median; RM psf on built-up for landed, the unit's
  own area for high-rise (NAPIC puts a strata unit's area in Land Area and
  leaves Main Floor Area blank). Quarters under 20 sales are drawn pale.
- **Updates**: a step in watch-launches.yml sends one HEAD request a day
  (`napic.py check`) and only downloads and rebuilds when the file's size
  changes, or once 30 days have passed since the last read. Tableau Public
  stamps the file with the time of each request and an ETag of "0", so the
  size is the only signal. The output is byte-identical for the same file
  (ties sort by name), so a re-read with nothing new commits nothing but
  napic_source.json. `.github/workflows/napic-check.yml` tests the full read on a
  claude/ branch without committing.
- **Matching** (`candidates()` in napic.py): her name and TEDUH's registered
  name (projects_index.csv, bracketed aliases too) against NAPIC's names in
  the same state. Type words are dropped (TAMAN, RESIDENSI...) but place
  words (INDAH, PERDANA) and phase numbers are kept -- MHP3 once matched
  "MH Platinum 2" and "Bestari Indah" matched "Bestari Perdana". Each
  candidate lists its checks: same name, same district, same kind of home,
  no NAPIC sale before the APDL date, no more NAPIC sales than units. The
  last two catch NAPIC's township-wide names (Taman Pulai Mutiara 2 has 1,592
  sales across every phase).
- **Her answers**: "Same project" / "Not this one" open GitHub's new-file page
  for `data/napic_resolved/<id>`; the file holds the answer *and* the match
  (tracker, project, NAPIC name, district), so a confirmed match survives any
  change to the matching rules. The push starts a rebuild-only refresh.
- The page's figures are `docs/market.json`, fetched when Market opens, so the
  tracker pages carry no extra weight. Nothing here touches projects.csv, the
  Excel trackers or the PDFs.

**Household income (DOSM), a section of the Market page** (her calls, 8 Dec
2026: a section of Market, keep the bands, no parliament seats). `scripts/dosm.py`
reads OpenDOSM's HIES datasets (hh_income_state / _district,
hh_poverty_district, hies_state / _district) for the four states; it follows
the area picker. KL and JB mukims take their district's figure (DOSM goes no
finer); KL and Putrajaya have no 2024 district row, so the state's stands in,
marked. Names are NAPIC's (DOSM's Ulu Langat = Hulu Langat).
**No price / income ratio** (her call, 10 Dec 2026: it was shown 8-10 Dec
with the median-multiple bands and taken off). Instead each area shows its
income (median and mean), spending, poverty, and **where its median
household sits**: the per cent of households in Malaysia and in its state it
out-earns (`above_malaysia`, `above_state`) with the B40 / M40 / T20 band of
each, plus the state's households split by Malaysia's lines
(`groups[state][year]["national"]`). **Exact figures only** (her call, 10 Dec
2026): a district's own B40 / M40 / T20 split is not published, and a fitted
income curve tried on the states missed the real split by up to 8 points, so
it is not estimated.
DOSM publishes the bands by state and for Malaysia only (income percentiles,
`hies_state_percentile` / `hies_malaysia_percentile`, each read whole --
DOSM's `filter=` came back without two of the five places), never by district, so the page says so and gives the national group
beside it. B40 = up to p40's maximum, M40 = p41's minimum to p80's maximum,
T20 = from p81's minimum; a group's average is the mean of its percentiles'
means (Malaysia 2022: B40 up to RM 5,251, average RM 3,401, as DOSM
publishes). Income is the newest survey not after the period picked.
NAPIC's whole-district price block (`districts` in napic_market.json) still
feeds the "Typical price" column of the every-district table.
watch-launches.yml asks DOSM once a month (`dosm.py due`);
the output is sorted, so unchanged figures commit only dosm_source.json.

The TEDUH price panel built the same day (scripts/prices.py,
scripts/fetch_details.py; panel only, no table columns -- her call) went live
with it on 10 Dec 2026. Its prices fill on the first scrape after that
(data/teduh_prices.csv), built % and handover over the following week, as
fetch_details.py reads a seventh of the codes each run.
**Wrong prices on TEDUH are flagged, not used** (her call, 24 Dec 2026): a list
or SPA price under RM 25,000 or over RM 100m, or an SPA price under a fifth of
its list price, is a typing mistake (Phase A2 lists units at RM 910 billion).
prices.py leaves it out of every price figure, the unit still counts, and the
site shows "RM !" and a short note in the panel. 24 projects when built.
The card sits under Weekly sales and follows the project picked there; while the
whole tracker is showing it has its own Choose a project list. Two ways in, her call 10 Dec 2026: a **Prices** link in the tracker page's top bar,
and a small gold **RM** tag after each name in the table and phone cards
(`priceTag()`; shown once a project has prices or built % read). The name
itself still opens Analysis.

## Market page tabs -- Prices | Supply | Buyers (built 21 Dec 2026)

Her calls, 21 Dec 2026, from drafts/market-supply-draft.html: the Market page
has **three tabs under its one area picker** (`tab=` in the address). Prices is
the page as it was plus two cards; Supply is new; Buyers is the DOSM income
section plus Bank Negara. `scripts/market.js` builds all three; their figures
are `docs/market-tables.json` (written by `market_tables()` in
build_dashboard.py, stamped `DATA.napic.tv`), fetched with market.json. Nothing
here touches projects.csv, the Excel trackers or the PDFs.

- **Source: NAPIC's quarterly tables** (`scripts/napic_tables.py`), free Excel
  files from napic.jpph.gov.my's archive pages (an October CMS AJAX call,
  `onFilterArchives`): property market status (unsold), new launches, stock,
  the state transaction tables and the MHPI. **From 2020 Q1** (her call), **KL,
  Selangor and Johor only** (her call; Putrajaya was asked about and not
  answered -- not read, and NAPIC has no Putrajaya price index).
- **Exact figures or none.** Every file is checked against NAPIC's own printed
  totals (17,598 checks when built); a file that does not add up is left out
  and shown as a gap with NAPIC's own numbers, never fixed or estimated. 13
  were left out when built; three show as state gaps: Johor unsold 2021 Q3, KL
  stock 2021 Q1, Selangor stock 2022 Q4. A later file restating a quarter
  fills it from there.
- **Areas**: NAPIC's tables stop at the district, so Johor Bahru's mukims show
  the district's figure, flagged on the Supply tab; KL stays by mukim.
- **Supply tab**: a quarter picker (newest first) and an **All | Homes |
  Serviced apartments** switch that **starts on All** (her call: in Johor Bahru
  serviced apartments are most of the unsold stock). Homes being built and
  approved are homes only (NAPIC files serviced apartments as commercial).
  Launch take-up is worked out from NAPIC's counts, not its printed
  percentages (a few are wrong). NAPIC followed each quarter's launches for 9
  months until 2023 and 12 from 2024; serviced-apartment launches are listed
  from the 2025 Q4 launches only, so earlier All is homes only, marked.
- **"Overhang" vs "unsold completed"**: NAPIC renamed it in its English tables
  from 2025 Q2 and its Malay ones from 2026 Q2; the count runs on unbroken, so
  it is one line with a "name changed" mark.
- **Prices tab, recorded sales**: NAPIC's full count beside the Market file's
  count (her call: show both). The file also holds serviced apartments and
  SOHOs, which NAPIC's home tables leave out -- in Johor Bahru in 2022 Q2,
  2022 Q3 and 2023 Q1 the file even holds more than NAPIC's home count
  (2022 Q2: 4,272 against 3,182). Newest quarters
  are NAPIC's preliminary figures, tagged. **House price index** by state.
- **Buyers tab, Bank Negara** (`scripts/bnm.py`): data.bnm.gov.my's
  `loans_purpose_monthly.csv`, institution `banking_system` (= commercial +
  Islamic + investment banks), July 2021 on. **Both** shares (her call): homes =
  residential approved / applied; all property adds non-residential (the
  papers' figure). Worked out from the amounts; Malaysia only. The page carries
  BNM's line "Data and information are subject to Terms of Use for BNM
  Datasets". curl gets an HTML page from that host where Python's request gets
  the CSV; a reply without the CSV's columns is refused and nothing is saved.
  The file also splits home loans by price band -- not used yet.
- **Buyers tab, OPR and SBR** (her call, 21 Dec 2026), a card under the loans:
  tiles for today's rate, the last change and the next decision; a step line
  of the OPR, one step per MPC meeting from 2020; a table of every meeting;
  and dashed lines on the loan-approval chart on the days the OPR changed
  (one axis -- no rate line on that chart). Decisions come from
  `api.bnm.gov.my/public/opr/year/YYYY` (Accept
  `application/vnd.BNM.API.v1+json`), every meeting since 26 May 2004; each
  must be the one before plus its change, and an answer that drops a saved
  decision is not saved. **The SBR is the OPR at every bank from 1 Aug 2022**
  (BNM's Reference Rate Framework; Quarterly Bulletin 2Q 2022 box article), so
  one line carries both; before that each bank had its own Base Rate, which
  the API no longer gives (`/public/base-rate`: "No records found"), so the
  SBR is shown from then only. Banks apply a change a few days after the
  decision. The API carries no future dates and its list lags: the 5 Nov 2026
  decision was stamped 10 Nov. **`data/bnm_mpc_dates.csv` is kept by hand**:
  each November BNM's Monetary Policy Statement prints next year's six dates
  (www.bnm.gov.my, which Cloudflare blocks for GitHub). Add them then; until
  they are in, the Next decision tile says the dates are not entered.
- **Updates**: watch-launches.yml runs `napic_tables.py check` daily (NAPIC's
  lists, about a minute) and `update` only when a file is new, installing
  xlrd 2.0.2 / openpyxl 3.1.5 then; a re-issued older table means reading all
  ~125 files again. `bnm.py due` reads Bank Negara's loans once a week, and
  `bnm.py opr` its OPR decisions every morning (two requests; the file only
  changes when a meeting is added). All `continue-on-error`. `.github/workflows/napic-tables-test.yml` does a full
  read on a claude/ branch without committing.
- **Section buttons** (her call, 29 Dec 2026): Market fills the sticky bar's
  second row like a tracker page, with a button per set of figures on the open
  tab (`NAV` / `nav()` in market.js), and the other two tabs beside the menu.
  A section with nothing for the area gets no button. A new card needs an id
  and a line in `NAV`.
- **"Sales with price details (NAPIC open data)"** is what the page calls the
  sales-by-sale open data (her call, same day; it was "This page's file", which
  she could not make out). NAPIC's own total is "NAPIC's full count".
- The site hides every `.sel` element (a phone's tracker menu): mark a picked
  row `isel`. A Supply row marked `sel` vanished while this was built;
  selftest.py checks.

## The Map page (built and live 10 Dec 2026)

Her calls, 10 Dec 2026, after the map draft of 8-10 Dec: a **Map** page next
to Market, on **Google Maps**; tap an area for its figures; a **circle**
around any spot; the **rail lines running today** with each project's nearest
station; and Market's area can be picked on a map too. `scripts/map.js` is
the page, `scripts/map_data.py` writes its `docs/map.json` (~580 KB, ~100 KB
gzipped) at each build, fetched only when Map opens, with the libraries in
`docs/lib/` -- the tracker pages carry none of it. Nothing here touches
projects.csv, the Excel trackers or the PDFs.

- **Pins**: one per tracked project (by its first code), at TEDUH's own
  `lat` / `lng` from `/api/projek-swasta/{code}`. fetch_details.py's
  rotation (each code about weekly) writes them to data/teduh_pins.csv at no
  extra request. No pin, with the reason under "Not on map": not read yet,
  TEDUH has no location, outside Malaysia, or more than 1 km outside the
  project's state (data/map_states.json against project_places.csv).
  Swapped lat / lng are put right. 691 of 839 were on the map when built.
- **Her pin wins**: "Wrong place? Set the pin" opens GitHub's new-file page
  for `data/map_pins/<code>` holding `lat, lng` as Google Maps copies it (a
  note may follow a third comma or go on the next line). The push starts a
  rebuild-only refresh. A file that is not a point in Malaysia is named in
  the log and TEDUH's pin stays; selftest fails it too.
- **Areas** are the Market page's (KL and JB by mukim, else district), shaded
  by NAPIC's typical RM psf or DOSM's median income, under the Market rules
  (exact figures, no price / income ratio). Outlines come from geoBoundaries
  gbOpen MYS (CC BY 3.0) via `scripts/map_areas.py`, run by hand (needs
  shapely) only if NAPIC adds an area. selftest fails when a Market area has
  no outline.
- **Google Maps**: Google's road map (or satellite) once her browser key is
  the Worker secret `GOOGLE_MAPS_KEY` in Cloudflare -- she makes and sets it
  herself, restricted in Google Cloud to the site's address and the Maps
  JavaScript API; never ask for it. worker.js hands it out at `/maps-key.js`,
  after the sign-in check, never cached, never in the repository. Without
  it, or if Google refuses it (`gm_authFailure`), the free OpenFreeMap
  street map shows; "Plain" (outlines only) always works. Street View opens
  in the page only with Google; otherwise a Google Maps link.
- **Circle**: 1 / 2 / 3 / 5 km round a tapped spot -- her projects inside,
  units, unsold, sold this week. NAPIC and DOSM give no exact locations, so
  prices and income stay by area, never by circle; the panel names the area
  the centre is in. Distances are straight lines.
- **Rail**: `scripts/rail.py` reads data.gov.my's GTFS Static: Rapid KL rail
  (Prasarana, with the track) and KTMB (no track, so drawn station to
  station, dashed). The launch watch reads it once a month (`rail.py due`);
  it refuses to save under 5 lines or 100 stations. KTM's short and odd
  names are written out (`SHORT`, `RENAME`: Bdr Tasek Selatan -> Bandar
  Tasik Selatan) so a shared station reads as one; a Rapid KL stop filed
  under route "MRT" is on the Kajang Line (`STOP_ROUTE`). Nearest station:
  within 5 km, with every line calling within 300 m of it.
- **Market picker**: market.js draws the same outlines under its area list
  (`MAP.outlines()`, one download). Klang Valley | Johor only moves the map.
- The address carries the view (`#map?c=3.148,101.698&r=2&sort=near`), so a
  map can be shared; "Open in <tracker>" jumps to the row, and Back returns
  to the same map.

**Search and zoom** (her calls, 14 Dec 2026, after "the map is too broad"):
- Map opens on **Klang Valley**, with **Klang Valley | Johor** buttons on the
  map (`REGIONS` in map.js, each framed on where the projects are; Market's
  small map uses the same two through `MAP.REGIONS`). `reg=jh` in the address.
- **Tapping an area zooms into it** as well as opening its figures, on both
  pages; Market's small map gets Zoom out. Tapping the picked area again keeps
  it (a tap that only closes a card must not drop it); a tap outside every
  area, or Close, drops it.
- **Taps on areas never reached the outlines** before this (found the same
  day): the pins and rail are drawn on canvases in panes above the areas, so
  Leaflet hands the tap to the map. `map.on('click')` looks up the area under
  the tap (`areaAt()`), and the hover label is done the same way. selftest
  checks the click handler keeps doing so.
- **The search box at the top of the site searches the page** while Map or
  Market is open (`MAP.search()` / `MK.search()`; elsewhere it searches the
  trackers as before). **Site data only** -- no place or address search (her
  call; Google's place search would need the Places API on her key).
  - Map: her projects (pin and card; one with no pin opens in its tracker),
    areas (zoom and figures), rail stations (zoom with a **1 km circle**,
    named in the panel, `at=` in the address), trackers, and "Every project
    matching ..." -- how a developer is found, since SPV names rarely carry
    the group's name. Places keep her filters; a tracker or name replaces them.
  - Market: areas, her projects (opens the area its pin is in -- market.json
    `places`, written by build_dashboard.py from the Map page's projects, so
    map_page() now runs first; no pin = the whole state, said so) and NAPIC
    developments (opens the area with its list narrowed to that name, in a
    period it sold in).

**Full screen and the panel** (her calls, 15 Dec 2026, after "the map is
small and half, blocked by the panel"):
- **Map opens full screen**: the site's header goes, and a thin bar holds
  Home, the same search box (moved onto the bar while Map is open, and back
  after: `MAP.chrome()`, called by the page's `render()` every time) and
  Exit full screen. Exit gives the old in-page map with a "Full screen"
  button on it. Remembered per device (`teduh.mapfull`, on by default).
- **The panel starts hidden** and has Hide panel / a "Panel" button on the
  map (`teduh.mappanel`, hidden by default). Open, it overlays the map's
  right side (380px) on a computer or iPad, and is the bottom sheet on a
  phone. Framing a pick leaves room for whichever is showing (`pad()`).
- **While it is hidden, a card** at the bottom left stands in for it
  (`mcard()`): an area's typical high-rise and landed sale, household
  income with its B40 / M40 / T20 band, and her projects there; a circle's
  projects, units, unsold and sold this week; or how many projects a filter
  leaves. "More" opens the panel on it; × clears the pick.
- **The pin colours' key** (`pinKey()`, 24 Dec 2026) is on the tag and the card
  with a count of each, following the filters; the full key is in the panel.
- map.js has its **own `render()`**: anything in it that leaves the Map page
  must call `window.render()` (the page's). Calling its own left "Full
  figures on the Market page" changing the address but not the page, live
  10-15 Dec 2026; selftest checks every `route(` line.

## Suggest a project -- filling a placeholder row

The site's "Suggest a project" form calls the `teduh-workflow-trigger` Worker
(`cloudflare-worker/src/index.js`), which opens a PR against projects.csv;
merging is the approval. Since 13 Oct 2026, once a tracker is picked the form
lists that tracker's rows with **no code** (not-yet-launched placeholders) and
she must say whether the find is one of them. Picking one fills the code into
that row -- her name, total units and remarks stay, a blank developer or
total comes from TEDUH -- instead of appending a duplicate row. Neither path
writes `apdl`: `fill_apdl.py` fills the earliest permit date on the next
refresh (the form used to put the permit *number* there). The same day the
stale-remark rule was extended to `note_prefix`, so a filled placeholder's
"Not launched yet." caveat stops printing once it records sales. Worker
changes only take effect after a `wrangler deploy` from a laptop.

## Sign-in and Log out (worker.js)

Since 19 Nov 2026 the site has its own sign-in page and a **Log out** button
(next to Dark), replacing the browser's Basic Auth pop-up -- a website cannot
sign out of Basic Auth, and iPad Safari keeps it until the app is closed.

- One shared username and password, `SITE_USER` / `SITE_PASSWORD` in
  Cloudflare as before. Nothing new to set up.
- Signing in sets an HttpOnly cookie that lasts **one hour from sign-in**
  (`SESSION_SECONDS`, her call). Then the sign-in page comes back on the next
  page load or download; a page already open keeps showing.
- `/logout` deletes the cookie on that device only.
- The cookie is signed with a key made from the username and password, so
  **changing the password signs every device out** -- the way to cut someone off.
- `PUBLIC_PATHS` (logo, icons, manifest) stay open; the sign-in page uses the logo.
- A wrong password waits 1s before answering, to slow guessing.
- 19 Nov 2026, her call: no "You stay signed in for one hour" line and no
  "You have been logged out" message -- Log out goes straight to a plain sign-in
  page. The logo is the one-line CPI Land | TEDUH Tracker (`docs/brand/logo.png`;
  `logo-dark.png` is the same with "cpi" in white).
- Logo URLs carry `?v=`: the Worker lets browsers keep the logo a day, so the
  new logo first showed as the old one. The dashboard's `?v=` is a fingerprint
  of the files (`logo_version()`), automatic; the sign-in page's is
  `LOGO_VERSION` in worker.js -- bump it when the logo changes.

## Website search, badges and code ranges

- The search box matches the marketing name, the **registered TEDUH name**
  (`teduh_name` from the scrape -- Trinity Sensoria is BAYU CERIA, Dawn KLCC
  is MENARA SENJA), every code, and the developer. Picking a result switches
  tracker and selects the project. On the Map and Market pages the same box
  searches that page instead (see the Map page's "Search and zoom").
- Multi-code projects display as a compressed range: `10279-5 ~ 8`, via
  `code_range()` in build_dashboard.py. projects.csv still stores every code
  in full -- only the display is compressed.

## block_groups.json

TEDUH's block names are not always the names in her report. This file rolls them
up, keyed by the project's first code:

| project | TEDUH | reported as |
|---|---|---|
| Parkland by the River | `1A` `1B` `2A` `2B` | `Phase 1`, `Phase 2` |
| Causewayz Square | `A` `B1` `B2` `D1` `D2` | `Block A`, `Block B`, `Block D` |

`label` is the word before the name, `"Block "` by default; Parkland sets it to
`""` because "Phase 1" already reads whole. A block that is not listed keeps its
own name, so a new tower appearing on TEDUH shows up rather than being silently
folded into another. Roll-ups never change the arithmetic — verified at the time
of writing: Parkland 667 + 391 = 1,058 and Causewayz 449 + 516 + 456 = 1,421,
both equal to Total Sold.

## TEDUH API

Undocumented JSON, no auth:

- `/api/projek-swasta/{code}` — project detail
- `/api/unit-projek-swasta/{code}` — unit list, each unit has `status: "sold" | "avail"`

**Sandboxed environments usually cannot reach `teduh.kpkt.gov.my`** (the proxy
returns `CONNECT tunnel failed, 403`). GitHub Actions can. That is why the runtime
is Actions rather than anything local. If you need to inspect unit numbers while
developing, a web-fetch tool sometimes gets through where curl does not.

### When new codes appear -- TEDUH copies HIMS once a night

Found 19 Dec 2026, from MABA SUITEZ (31419-1/-2, permit 18 Dec, found 19 Dec).
TEDUH is not live: it is a copy of KPKT's HIMS, reloaded once a night at about
**01:10-03:00 MYT**. A code or permit entered in HIMS on day D first shows on
TEDUH the next morning, whatever time of day it was entered. The evidence, all
in the `?page=` / `?q=` listing rows (the detail endpoint has no time stamps):

- every row has `updated_by: SYSTEM` at ~17:12 UTC and its current version
  `date_from` ~03:00:48 MYT on the same night;
- `version` = nights since `created_at` for new codes (31419 v1 created 18 Dec
  10:25 MYT; CapeHauz 31088-3 v5 created 14 Dec; 30688-3 v16 created 3 Dec);
- 31419's `dim_id` was numbered inside the 19 Dec 03:00 load, in code order
  between 31088-3 and 31434-1, not on 18 Dec when it was entered;
- in the watch file's history, all 54 permits that the phase walk or SPV sweep
  found were first seen the morning after the permit date. None was seen on the
  date itself. Every new code was first seen the morning after its `created_at`.
  On 28 Sep the afternoon watch (~15:50 MYT) still saw 30688-2 without its 28 Sep permit.

So the morning watch is already the first chance. Running later in the day
would gain nothing, and running at ~03:30 would gain about four hours. Permit dates are
always Monday to Friday, so a Friday permit shows up on Saturday morning.

The watch's `first_seen` is the **UTC** date (`date.today()` on the runner,
and the step starts just before 08:00 MYT), so it is one day before the
Malaysian morning it was found. That is why "Waiting since 18 Dec" shows on a
find made on 19 Dec.

### Scrape pace -- one request every 1.1s, shared

`scrape_teduh.py` fetches every code up front with four workers sharing one
clock: TEDUH sees one request every `PAUSE` (1.1s) seconds, whichever worker
sends it. That brought the scrape from ~34 minutes (one code at a time, ~2.4s
each) to ~16.

**The launch watch shares that pace since 24 Dec 2026** (`teduh_ahead.py`): its
~360 questions were asked one at a time, ~27 minutes a morning. It also runs
beside the pre-launch watch now, not before it, because a job is billed by the
clock.

**Actions minutes, measured 24 Nov - 24 Dec 2026: 2,817** -- launch watch 1,245,
morning refresh 650, 19 full scrapes after a project was added 424, test runs
174, self-tests 132, the rest 192. (The ~1,150 written here before was too
low.) A private repo gets 2,000 a month on GitHub Free. She made the repo
public when they ran out and wants it private again; the two changes above are
for that.

Do not raise the pace without a test run. TEDUH rate-limits: on 08 Oct 2026 a
first draft with four workers each pausing on their own (~1.7 requests a
second) was refused with 429 within 45 seconds. The second draft, this one,
ran clean at 15.5 minutes, and both test runs matched the 4pm run on all 778
rows. A 429 holds every worker for TEDUH's `Retry-After` and slows the pace
once per refusal (`push_back`); the circuit breaker (three dead codes in a row
-> exit 3, nothing written) is unchanged.

### TEDUH out of disk -- the 500s from 15 Nov 2026

From 15 Nov 2026 the unit list answered HTTP 500 for the same 45 codes (all
926+ units) every run. `probe-teduh-units.yml` read the error body: TEDUH's
own database is out of disk (`OS errno 28 - No space left on device`), so any
unit list big enough to need a temp file fails. Pace, paging and retries make
no difference, and TEDUH's public unit pop-up shows "Jumlah Unit: 0" for the
same projects. Nothing on our side can fix it; she was advised to report it
via MEJA BANTUAN. Re-run the probe from the Actions tab to see if it is back.

Two rules came out of it:

- **A project with any failed code gets no row** -- never a part sum.
  Causewayz Square (2 of 4 codes failing) was written as 561/1741 instead of
  1,629/4,525, and M Nova 669/832 instead of 1,900/2,080; those rows were
  deleted.
- **The site tags a coded project whose newest reading is older than today**
  "As at <date>" (`staleOf()` in build_dashboard.py), greys its Today
  figures, and the note above the table says how many and why -- so a held
  figure is never read as today's. The tag is short and nowrap on purpose:
  a wrapped tag made phone rows taller (her call, 17 Nov 2026).

## Unit numbers — read this before touching `block_of`

TEDUH uses two different shapes, and confusing them has caused two separate bugs.

**Three segments = BLOCK-FLOOR-UNIT.** `A-08-03`, `1A-07-01`, `D1-12-01`. The
prefix is a real block. These projects get a Remarks note breaking sales down by
block.

**Two segments = FLOOR-UNIT.** `9-1`, `10-3A`, `12-01`. Single-tower projects; the
prefix is a *floor*, not a block. These have no block breakdown and their Remarks
must stay blank.

Two further wrinkles:

- The unit segment is not always numeric — `A-08-03A` is real (Binastra Cochrane
  has one per floor). `block_of` must not require the segments to parse as
  integers. Requiring that dropped 11 sold units from Binastra's note while
  Total Sold stayed correct.
- Some unit numbers contain stray spaces — HillView Senibong Cove has `A- 01-02`.
  Strip before parsing.

So `block_of` requires **three segments** but does **not** require them to be
numbers. Anything unparseable is bucketed under `OTHER` so the note always sums to
Total Sold; if *every* unit lands in `OTHER` the note returns empty, which is the
correct outcome for a single-tower project.

Johor projects with no blocks: **The Asteriaz** and **Gen Sphere**. About 17 of the
Seputeh and Klang Valley projects are also single-tower, including Residensi Hana,
M Aurora, Arte Star Milano, Residensi Ambien, The Batai and ParkCity Residences.

Blanking a generated note never erases a seeded one — both `build_trackers.py` and
`build_dashboard.py` keep the last **non-empty** note per project code, so the
notes seeded from her Excel survive.

`classify()` is deliberately stricter than `block_of()`. Do not loosen it. It is
verified 100% against her own classified lists: Straits View 291/291, Permas
Heights 925/925, Parkland phase 1 666/666, phase 2 385/385. Exact-unit overrides
beat the general rule — that is what separates `A-6-3` (A2) from `A-7-3` (A).

## Settled data decisions — do not re-litigate

- **HillView Senibong Cove total units = 1500.** TEDUH says 416; her Excel had 383
  at one point. She chose 1500.
- **Parkland total units = 2156**, despite a 2152 conflict elsewhere. Her call.
- **54 totals now follow TEDUH** (her call, 24 Dec 2026: "fix the total follow
  teduh"): the 53 projects whose total was higher than TEDUH's although TEDUH
  shows every unit sold (BSP21 2602 -> 2149, 3,120 units in all), and Emilia
  24 -> 99. TEDUH drops some completed projects' units from its list, so these
  rows now read 100% sold. The other totals that differ (HillView, 20Trees, The
  Shang Residence, Sapphire Springs, Tamansari, Sentrio, Lavender, Taman Kinding
  Flora, Haus on 15) were left as they were. Accent Petaling Jaya followed on
  28 Dec 2026 (231 -> 258, TEDUH's count and the news both).
- **The June 19 / June 26 gaps stay as they are.** "Skip june gap."
- **Calia** is 281 on 31.07 and 284 on 07.08. An earlier 119 was a typo producing
  a false −156.
- **Binastra Cochrane** (`31332-1`, BINASTRA SYNERGY SDN. BHD., 830 units, permit
  02 Jul 2026) was added to Klang Valley as row 14 on 16 Aug 2026. Its 139 sold was
  seeded into `data/teduh_history.csv` dated 2026-08-14 as a baseline, so its first
  NEW SALES window is 5 days rather than 7. Deliberate, and she agreed to it.

- **Embun / Emery @ Kemensah (ukay tracker), settled 04 Sep 2026.** Titijaya's
  phase 1 is Embun, 12369-1, 51 units, completed Dec 2016. Phase 2 is
  **Emery**: its first 16 units are TEDUH's `12369-2` (registered as "EMBUN",
  APDL 2014-06-25, all sold), and the remaining 36 units are **not on TEDUH**
  -- no 12369-3 exists. Emery's tracker row carried total_units 52 on her
  instruction. Since then 12369-3 has registered (RESIDENSI EMERI, 70 units, its
  own row), and on 24 Dec 2026 her "follow teduh" made Embun 32 and Emery 7,
  the units TEDUH still lists. Emery's remark still says "First 16 units".
- **Aetas naming (avaland tracker), 04 Sep 2026.** `20017-1` (Residensi Aetas
  Damansara) is **Aetas Damansara** -- it was mislabelled "Aetas Taman Desa" in
  an earlier sheet. Aetas Taman Desa is a separate, not-yet-launched Avaland
  project tracked with a blank code; the name watch searches for it daily.

## Verification habits that have paid off

- After any change to note generation, check the note sums to Total Sold. The
  scraper prints a `WARN` line when it does not.
- After any change to `unit_types.py`, re-run the classification check against her
  workbook before claiming anything is fixed.
- openpyxl writes formulas, not values. Set `fullCalcOnLoad = True` and verify with
  a recalc pass rather than assuming.
- When rebuilding a file she supplied, diff it cell-for-cell against her upload.

## Charts

The dashboard uses a validated two-colour palette, `#2a78d6` blue and `#eb6834`
orange. Bars are weekly sales, the overlaid dark grey line is the 4-week average
pace — same units, **one axis**. Never introduce a dual axis. Orange means units
put back to unsold.

**Every chart must answer a tap** (24 Dec 2026, from the whole-site check in
drafts/visual-draft.html). The tracker charts hid their figures on every
`pointerleave`, which a touch screen sends as the finger lifts, so on an iPad
they never showed one. Use `onHit()` for a chart's hit areas, never a bare
`pointerleave` or an SVG `<title>`.

**PDF headings**: "+N over these 4 weeks" is the sum of the NEW figures printed
under it (`new_figures()` in build_pdf.py). Until 24 Dec 2026 it was last
column less first, which dropped the first week: Johor said +303 for +396, and
Armani +484 for +101 because of the Hallson KLCC glitch.

## Table colours

Her calls, 19 Dec 2026, on the weekly tracker table and its phone cards:

- **NEW figures**: a rise in green, a fall in red, nought plain; more than
  `BIG_NEW` (5) units in a bright green pill. Same rule for the TODAY column
  and every weekly column. All of it goes through `newTd()` in
  build_dashboard.py (selftest checks). "As at" rows keep their grey.
- **Sold-out rows are faded right back** (text at half the muted grey,
  column tints washed out, RM and #N tags at 45%), so the projects still
  selling carry the eye. The "Sold out" tag itself stays readable.
- The 16 Dec redesign was ported from her TEDUH_Interface_Draft.html, which
  is not in the repository; the coloured NEW figures she remembered from it
  had not been carried over.
- Website only: the Excel trackers and PDFs are unchanged.

## Mobile

The website has to work on a phone. Frozen columns are `position: sticky`; note
that sticky on a `<td>` with a large `colspan` does not keep contents in view — the
inner div has to be the sticky element. On screens under 640px the Remarks and `#`
columns are hidden and the note moves to its own row.

Since 05 Nov 2026 a phone has two layouts for the weekly tracker, switched by a
**Table | Cards** button above it (phones only): **Table first** (her call), with
a 100 / 75 / 55% zoom; Cards is one card per project with Today and the newest
week, the rest one tap away. The choice is remembered per device
(`teduh.pview2`). Row 2 of the sticky header is measured into `--r1h` by
`fixHead()`, because a fixed 34px left a slit on phones. Grid columns
that hold nowrap text are `minmax(0,1fr)`: plain `1fr` lets them push the whole
page wider than the phone. Pre-launch shows the first 3 purple Check
banners and folds the rest behind "Show N more to check". `docs/mobile-draft.html`
is the static draft these came from; it is not rebuilt by the daily run.

**Phone, iPad and touch fixes, 21 Dec 2026** (found on the live site, shown to
her in a device draft first; the CSS block is at the end of the page's styles,
selftest checks each):

- **iPad widths (641-1100px)** take the phone's remark line under each row
  instead of Remarks pinned on the right, and start in Compact columns
  (every screen does since 22 Dec 2026, see below). Four frozen columns plus Remarks left -5px
  for the figures at 768px and 47px at 820px. Wider screens are unchanged.
- **Headings stay under the menu bar.** The table scrolls in its own box, so
  its sticky headings only stuck inside it and `#secnav` covered them once the
  page scrolled. `fixHead()` now also runs on page scroll, works out how far
  the box is under the bar and moves each heading (and the pinned rows) down
  by that much, writing only when the figure changes. `fixHead(true)`
  re-measures (render, zoom, resize, Compact, About).
- **Phones fold** the table's intro and the blue Seen lines behind "About this
  table · N seen" (`#aboutbtn`); the first row had started 783px down an 812px
  screen. Check and Auto banners stay open.
- **Touch screens** (`@media (pointer:coarse)`): bigger tap areas (a
  heading's whole cell sorts, name, RM tag, Seen and See more links, map
  buttons), and every box at 16px so Safari does not zoom on focus.
- **Small blue / orange text** uses `--blue-ink` / `--orange-ink` (#256BBF /
  #BB4414 light; dark mode keeps --blue / --orange, which pass). Chart colours
  are untouched.
- **Pre-launch Check banners** name a project only when Accept's own rule
  (`name_from_note`) finds one -- build_dashboard.py marks each new-in-area
  find `named`. Otherwise "no project name in the source yet", and the accept
  link says to type the name.

**Table columns, her calls 22 Dec 2026.** Every screen starts in **Compact
columns** (Code and Developer hidden); "Show all columns" brings them back.
**Full table view**, the button beside it, leaves only the project name and the
figures: `#`, APDL date, Total units, Code, Developer, Remarks and the note
lines all go. Leaving it restores the columns showing before. Both hold across
trackers and start afresh on the next visit (`applyCols()`). Website only.

## Practical constraints

Samantha often works from an iPad, editing files directly in the GitHub web UI.
When handing her a change, give a **whole file to select-all-and-paste** rather
than a partial edit — a half-pasted workflow file broke the repo twice. Tell her
explicitly to select all, delete, confirm the box is empty, then paste.
