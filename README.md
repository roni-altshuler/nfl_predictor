# Gridiron

Explore NFL and FBS forecasts, postgame stats, past seasons and championship paths.

## College football

- `/college` opens the latest FBS season. `/college/2025?view=results` opens game reviews. Filter by school, week, conference title, bowl, playoff round or national title. The schedule includes FBS games with lower-division opponents. Standalone FCS and lower-division seasons are outside this archive.
- `/college/2026?view=playoff` shows title chances and a path for each team. Before selection, the projected field uses power ratings and reserved conference spots. When seeds are available the model uses the seeded bracket, carries forward confirmed wins and weights every possible remaining matchup. The [2026 bracket](https://collegefootballplayoff.com/sports/2024/5/29/12-team-format) and [2027 expansion](https://collegefootballplayoff.com/sports/2026/11/9/24-team-format) have separate bye and venue rules. Historical seasons show the games that took place.
- `?view=ratings` shows Elo ratings, season records and point differentials by conference. `?view=model` separates saved pregame forecasts from historical replays. The college model fits a ridge regression on earlier seasons using rating difference, recent scoring margin and venue. A normal residual approximation converts the margin to a win probability. The 2002 season initializes the model. There are no reconstructed calls in its saved record.
- Run `python -m backend.scripts.build_college` for the current season or add `--all` to rebuild from 2002. Each run replays the earlier seasons and preserves saved pregame calls for matching fixtures. The daily publication workflow refreshes FBS during the NFL schedule cycle. A feed outage retains the previous dated snapshot. ESPN weekly results are checked for duplicates, with historical gaps reconciled against [Hawai‘i](https://hawaiiathletics.com/sports/football/schedule/2006) and [Eastern Michigan](https://emueagles.com/news/2014/8/30/FB_0830140045). Team box scores load on demand when the final, both school IDs and home/away assignments match. Earlier seasons have uneven detail coverage.

## NFL

- `/games` and `/lab` show pregame score estimates, margin distributions and conditional scenarios for the next available week.
- `/results/<season>` covers preseason, regular season and playoffs from 2002 onward. Share a specific game with `?game=<id>` or filter by team, stage and week. Scores come from the archive. The daily job caches verified final summaries and retries missing ones. Older box scores and player lines depend on ESPN availability.
- `/bracket?team=BUF#journey` links to a team’s remaining games, chances by round, and playoff frequency at different final win totals. The field is a simulated seeding with the highest expected number of correct placements among sampled fields. Finalists are counted together in each simulation. A leading pair can still be unlikely.
- `/accuracy` grades saved first calls against outcomes. Historical backtests are labeled separately. The daily workflow preserves first publication bytes, comparison evidence, reviews and season projections at rollover.

The model trains on competitive games. Exhibitions stay separate in `history/preseason_<year>.json`. Regenerate the preseason archive with `python -m backend.scripts.build_preseason --all`. New seasons use the NFL start year and require a complete regular schedule before publication. After the regular season, the simulator checks the ESPN seeds and locks completed playoff games. It rejects inconsistent fields and excludes ties from postseason forecasts. Deeper regular-season tiebreakers are approximate. These are published snapshots, with no live-game feed or claim of increased accuracy.

## Earlier releases

[October 12 homepage slate](docs/HOME_SLATE_2026-10-12.md) puts the published
week's existing matchup cards first. The briefing and Forecast Lab are available
in a native disclosure; exact publication/results timestamps and stale-source
warnings remain above the games. This changes browsing, not forecasts or live
score coverage.

[October 12 static backgrounds](docs/STATIC_BACKGROUNDS_2026-10-12.md) removes
all decorative field rendering, its animation controls and body gradient layers.
Every page uses a flat backdrop with the existing dark-green/cream palette.
Scores, schedules, team/player links, charts and loading/status feedback remain.
Small red loss/status text uses the existing accessible text token, with strict
zero-violation browser assertions and measured table/availability contrast.

[October 11 team matchup exploration](docs/TEAM_MATCHUP_2026-10-11.md) brings
the first matchup in each team's retained publication above season projections,
with both win chances, projected points, a separate tie chance, and distinct
matchup/player/schedule links. Kickoff dates remain visible on phones. The
review reads the **October 10** forecast publication, with results used through
**October 9**; it adds no live status, new data collection or accuracy claim.

[October 10 framework maintenance](docs/NEXT_MAINTENANCE_2026-10-10.md)
pins Next.js and its lint package to 15.5.27, with registry audit snapshots and
responsive production-browser evidence. The two targeted cache advisories are
absent after the patch; the audit still reports 14 affected-package entries.
The Accuracy review reads the October 9 publication and its 65 paired games;
it adds no forecasts, source collection, training or accuracy claim.

[Forecast Lab and reliability improvements](docs/IMPROVEMENT_AUDIT_2026-09-18.md)
adds interactive matchup exploration, record scenarios, safer forecast history,
and a measured recency experiment. See the [verification report](docs/VERIFICATION_2026-09-18.md)
for results and reproduction commands. Historical price timestamps are not
verified closes. The dated evidence below is reproducible from committed artifacts.

A sibling of [`../nba_predictor`](../nba_predictor) (Hardwood) and
[`../soccer_predictor`](../soccer_predictor) (Pitchverse) — same architecture,
same evidence discipline, same design language. Several of the measured
conclusions differ, deliberately. See [CLAUDE.md](CLAUDE.md).

The [published week browser](docs/WEEK_BROWSING_2026-10.md) connects week/team
filters to matchup detail and preserves them on return. Both views display
publication and results-cutoff timestamps; team abbreviations remain visible
while remote marks load or if the CDN fails. The app's Games/Schedule link resets
the slate to its default filters; browser Back/Forward restores each URL's filters.
The October 8 cloud review reads the committed **2026-10-07T17:43:07Z**
publication (results through **2026-10-06T00:15:00Z**). Its 208 fixtures
include retained pre-game snapshots; the published slate is not a live schedule.

[Player exploration](docs/PLAYER_PROFILES_2026-10.md) connects team matchups and
available ESPN leaders/availability entries to profiles keyed by provider and
athlete ID. Profiles show the selected game's fields, source update and report
dates; full rosters and career records remain unavailable. No athlete portrait
has verified display permission, so profiles retain names with initials/number
fallbacks and make no portrait requests.
Archived profiles preserve the published calendar date and explicitly mark
kickoff time unavailable when the archive supplies no timestamp. Historical
OAK/LV context requires the matching ESPN franchise ID; the review's archive
and delayed-navigation checks use documented controlled responses.

[Game leader comparison](docs/LEADER_COMPARISON_2026-10.md) pairs away/home
leaders in the same ESPN category on existing matchup pages. Category links
retain selection on profile/team return. Raw reported lines and actual supplied
positions stay separate from forecast probabilities; missing or ambiguous
identity/statistics remain unknown, and statistic period is unverified.
This cloud review reuses the recorded
October 4 summary for browser QA and makes no new source-freshness claim.

[Close-game paths](docs/PREDICTION_PATHS_2026-10.md) adds narrow/wider win
probabilities to published matchup pages and Forecast Lab. The 1–3, 1–7 and
1–8 point controls sum stored margin cells; wider wins use the remainder of
each team's published win chance, with ties separate. Share links preserve the
selected margin band. Unsupported or inconsistent distributions are withheld;
archived matchups without a retained forecast show explicit missing coverage.
The view links directly to the existing forward-published record, which remains
separate from historical evaluation. No model, scouting grade or accuracy
improvement is claimed. The October 8 evidence check finds **64** settled,
first-published forecasts, all at least seven days before kickoff.

[Cross-page appearance and preference QA](docs/THEME_JOURNEY_2026-10.md)
checks the homepage, schedule, matchups, Close-game paths, Forecast Lab and
profiles under light/dark system preferences. NFL intentionally retains its
dark-green palette and cream logo plates. The October 12 removal supersedes
that review's animation controls; legacy choices are now ignored. Manifest
colours continue to match the static background.

## What it does

1. **Game prediction** — win probability, expected margin and total for every fixture.
2. **Season projection** — record, division, seed distribution, playoff and Super Bowl odds.
3. **A value surface** — model probability against the no-vig implied probability.
4. **The playoff picture** — who makes the field and who hosts.

The schedule opens on a published week, with season/archive, team and local
watchlist filters. [Week and game browsing](docs/WEEK_BROWSING_2026-10.md)
documents the implementation, screenshots and verification limits.
Every fixture is explorable: a game page carries the margin lattice, the cover/push/lose surface
at each key number, the injury report and the head-to-head; a team page carries
twenty-four seasons of rating against the league. `/season` draws the
conference race as a line — the one question on the site that a table cannot
answer. `/bracket` prices the road to the Super Bowl, and `/seasons` is the
24-season archive: standings, the bracket that was actually played, every game
and where the model was most wrong.

## The interesting part: football margins are lumpy

Margin skewness is +0.07 and excess kurtosis is +0.20 — every summary
statistic says a normal distribution is an excellent fit. It is not, because
football scores are built out of 3s and 7s:

| \|margin\| | actual | a normal expects |
|---|---|---|
| 3 | **14.82%** | 5.4% |
| 7 | 9.08% | 5.2% |
| 5 | 3.57% | 5.4% |
| 9 | 1.54% | 4.9% |

A three-point game is nine times more likely than a nine-point game, and no
moment up to fourth order can see it — the lumpiness is periodic rather than
skewed or heavy-tailed.

So the model is a normal kernel modulated by a measured lattice weight:

```
P(margin = k)  ∝  w(k) · N(k; mu, sigma)
```

`w(0) = 0.13` is the one to read twice: a fitted normal expects 168 ties in
this corpus, and there were 15.

This buys two things a continuous model cannot have — a real tie probability,
and **honest pushes on the spread**. At a line of exactly −3, win, push and
lose are three different outcomes and the push is worth about one game in
twelve. A continuous model assigns it zero mass by construction and splits it
between the two sides, on the most heavily traded number in the sport.

## The record

The [October quality roadmap](docs/QUALITY_ROADMAP_2026-10.md) prioritizes
temporal evaluation and a clearer weekly game-browsing flow.

The historical artifact generated **2026-09-29** scores 5,732 decided games,
walk-forward, refit weekly on an expanding window from 2005 after a three-season
warm-up. Week grouping includes season and season type. The market row uses
3,855 priced decided games; rows with different sample sizes are not paired
comparisons.

| forecaster | Brier | log loss | accuracy | ECE | n |
|---|---|---|---|---|---|
| Market (retained historical prices) | **.21196** | .61152 | .66355 | .01230 | 3,855 |
| Elo only | .21990 | .62933 | .64445 | .01291 | 5,732 |
| Margin model | .22002 | .62945 | .64079 | .02015 | 5,732 |
| Constant base rate (training-only) | .24665 | .68643 | .55967 | .01355 | 5,732 |

The artifact's paired margin-minus-market Brier gap is **+.00876, 95% CI
[+.00569, +.01177]**. Lower is better, so retained prices lead on this sample.
Their closing timestamps are unverified; this is not evidence about beating a
verified closing line. These are existing artifact results, not a new model run.

**The margin model has not established an improvement over Elo alone.** Its
current point estimates are slightly worse on Brier and calibration. Elo-only
stays available as the yardstick for future measured changes.

The separately published live artifact generated **2026-10-04** has **49**
settled first forecasts: Brier **.23629**, accuracy **63.265%**. All 49 were
published at least seven days before kickoff. This early, long-horizon sample
does not measure last-day prediction quality and is not merged with the
historical record.

Read the current committed evidence and independently recompute live Brier,
accuracy and horizon counts without network access or training. The dated
figures above are retained from the earlier review; later automated artifact
publications can produce different current counts and scores:

```bash
python -m backend.scripts.report_evidence
python -m pytest backend/tests/test_evidence_report.py -q
```

Dated sources: [September 29 historical artifact](https://github.com/roni-altshuler/nfl_predictor/blob/ecd9b1d6b9948394557b2db9916a10717b110fdc/backend/data/diagnostics/market_benchmark.json)
and [October 4 published forecast log](https://github.com/roni-altshuler/nfl_predictor/blob/ecd9b1d6b9948394557b2db9916a10717b110fdc/backend/data/predictions/forecast_log.json).
Current files: [historical artifact](backend/data/diagnostics/market_benchmark.json)
and [forecast log](backend/data/predictions/forecast_log.json).
The report rejects duplicate games, post-kickoff forecasts, invalid
probabilities, and inconsistent live headline/cohort counts. Stored results
remain the outcome source; the report does not independently fetch outcomes.

The separate [first-versus-latest comparison](backend/data/predictions/forecast_comparison.json)
on `/accuracy#forecast-comparison` leaves that original first-publication record
unchanged. Scored October 9 from the immutable October 8 warehouse backup, it
contains **64 identical decided games**: first Brier **.23030**, latest Brier
**.22862**. Latest forecasts cover **62 games under 24 hours** and **2 at 1–7
days** before stored result kickoff; all 64 first publications were at least
seven days ahead. Those two games lack a valid retained last-day forecast.
These small descriptive cohorts establish no accuracy gain or model promotion.

Selection uses timestamp instants strictly before the result warehouse's
kickoff, including reschedules. Equal instants use a documented lexical model
version tie-break, never an inferred version rank. Full-precision conditional
probabilities are rescored against the same stored results; ties are counted
and excluded. No new outcomes, forecasts or training are fetched. The existing
daily pipeline will produce and independently audit this separate artifact
after scoring the first record; no job was manually dispatched for this change.

```bash
# An existing restored warehouse is required; both inputs remain read-only.
python -m backend.scripts.compare_forecasts --db /path/to/warehouse.sqlite
python -m backend.scripts.verify_forecast_comparison --db /path/to/warehouse.sqlite
# Without the warehouse, independently check the committed rows and cohorts.
python -m backend.scripts.verify_forecast_comparison
```

See [selection rules, source hashes and browser evidence](docs/FORECAST_COMPARISON_2026-10.md).

## Setup

```bash
python3 -m venv .venv && ./.venv/bin/pip install -r requirements.txt
npm install
```

## Running it

```bash
# Build the warehouse from ESPN (2002-present, ~10 minutes)
PYTHONPATH=. ./.venv/bin/python -m backend.scripts.build_warehouse --all

# Backfill sportsbook lines (~45 minutes; nothing exists before ~2011)
PYTHONPATH=. ./.venv/bin/python -m backend.scripts.backfill_odds --seasons 2011-2026

# Score against the market
PYTHONPATH=. ./.venv/bin/python -m backend.scripts.benchmark_market

# Publish the forecast artifacts the site reads
PYTHONPATH=. ./.venv/bin/python -m backend.scripts.forecast_season --sims 20000

# Game context, the 992-pair matchup grid and the team archive
PYTHONPATH=. ./.venv/bin/python -m backend.scripts.build_game_context

# One point on the conference-race line (daily), or a whole season replayed
PYTHONPATH=. ./.venv/bin/python -m backend.scripts.conference_race --track
PYTHONPATH=. ./.venv/bin/python -m backend.scripts.conference_race --replay 2025

# Tests, lint, dev server
PYTHONPATH=. ./.venv/bin/python -m pytest backend/tests/
npx next lint
npm run dev
```

## Standing rules

- The market is the benchmark. Accuracy claims are paired comparisons on named games.
- Baselines are never deleted.
- No fabricated data — sparse coverage stays genuinely missing.
- If a model beats the closing line, suspect the harness first.

Not betting advice. These are model probabilities published for their own
sake, and the accuracy page says with a confidence interval that the market
is better.

The continued improvement pass adds conditional playoff scenarios, a weekly fan briefing, and an evidence ledger: [implementation and model results](docs/CONTINUED_IMPROVEMENTS_2026-09-18.md).
