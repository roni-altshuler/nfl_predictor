# <img src="docs/gridiron-mark.png" alt="American football with yard lines and a rising probability curve" width="72" height="72" align="middle"> Gridiron

Explore pregame win probabilities for NFL and FBS football, follow playoff scenarios and check how the earliest saved picks performed.

[Open Gridiron](https://nfl-predictor-five.vercel.app/) · [Schedule](https://nfl-predictor-five.vercel.app/games) · [Forecast Lab](https://nfl-predictor-five.vercel.app/lab) · [Accuracy](https://nfl-predictor-five.vercel.app/accuracy) · [Forecast guide](docs/FORECAST_OPERATIONS.md)

**Live release · December 26, 2026** — [Revision `281b7158`](https://github.com/roni-altshuler/nfl_predictor/commit/281b715828bf0dc189a1b1f37df7daba9b5ca206) corrected kickoff displays and shared matchup links. The release reused saved forecasts without retraining the model. Automatic deployments are off, so the repository can contain newer data than the website.

## What the live release shows

The [December 24, 2026 NFL snapshot](https://github.com/roni-altshuler/nfl_predictor/blob/281b715828bf0dc189a1b1f37df7daba9b5ca206/backend/data/predictions/game_forecasts.json) contains 48 matchups. It was generated at **17:35 UTC**. The training cutoff is the latest included game’s scheduled kickoff, December 22 at 01:15 UTC. Scores can update before forecasts and standings.

The [Week 17 schedule](https://nfl-predictor-five.vercel.app/games?week=17) shows all 16 [NFL-confirmed kickoff times](https://media.nfl.com/news-and-releases/nfl-finalizes-week-17-schedule--broncos-patriots-to-sunday-night) in Eastern time. At release, the NFL had not assigned [Week 18 kickoff times](https://www.nfl.com/schedules/2026/by-week/week-18). The [schedule for Week 18](https://nfl-predictor-five.vercel.app/games?week=18) groups all 16 games under **Date and time TBD**. Their saved picks remain available on the schedule.

Forecast Lab opens a shared game only if its exact ID matches a saved forecast with a confirmed future kickoff. If the game is missing, unconfirmed or already underway, the link offers a return to the schedule without substituting another matchup. Playoff paths are simulations.

## How forecasts are checked

The NFL model estimates scoring margins from Elo strength, recent form, rest, venue and schedule context. It assigns probability to whole-point margins, including ties. Season simulations apply division and playoff rules with approximate tiebreaks. FBS uses a separate model and competition format. The Next.js site reads saved forecasts. Opening a page never trains the model.

- **Saved picks** · The [release record](https://github.com/roni-altshuler/nfl_predictor/blob/281b715828bf0dc189a1b1f37df7daba9b5ca206/backend/data/predictions/forecast_log.json) includes 224 finals. The site counts ties as outcomes and shows **133 of 224 correct (59.4%)**. Excluding the two ties, 133 of 222 picks were correct (59.9%) and the conditional Brier score was 0.22803. The [comparison](https://github.com/roni-altshuler/nfl_predictor/blob/281b715828bf0dc189a1b1f37df7daba9b5ca206/backend/data/predictions/forecast_comparison.json) keeps later revisions separate.
- **Historical replay** · The [December 16 weekly benchmark](https://github.com/roni-altshuler/nfl_predictor/blob/281b715828bf0dc189a1b1f37df7daba9b5ca206/backend/data/diagnostics/market_benchmark.json) compared the same 5,834 decided games. Brier scores were 0.21988 for the margin model, 0.21978 for Elo and 0.24692 for the training-period home win rate. Lower is better. This retrospective comparison shows no clear advantage over Elo and is separate from the saved picks.

## Run locally

Use Node.js 20. The saved seasons work without a database download. Optional live scores and game details may contact ESPN.

```bash
npm ci
npm run dev
```

Open [the home page](http://localhost:3000/), [Forecast Lab](http://localhost:3000/lab), [the playoff bracket](http://localhost:3000/bracket), [past seasons](http://localhost:3000/seasons) or [college football](http://localhost:3000/college).

## Verify the project

Use Python 3.12 in a virtual environment for backend checks.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest backend/tests/ -q
.venv/bin/python -m backend.scripts.verify_forecast_comparison
npm test
npm run lint
npm run typecheck
npm run build
```

For browser checks, start the built site with `npm run start -- -p 3012`. In a second terminal, install Chromium with `npx playwright install chromium` if needed and run `AUDIT_USE_PUBLICATION_TIME=1 npm run test:browser`. The suite checks shared links before and after the page becomes interactive.

## Data and limits

[ESPN](https://www.espn.com/nfl/) supplies schedules, results and available game details. [NFL standings](https://www.nfl.com/standings/) and league announcements provide cross-checks. The [source guide](docs/FORECAST_OPERATIONS.md) lists college schedule corrections and playoff rules. Historical injury reports, odds timestamps and venue evidence are incomplete. A small playoff sample limits precision. This independent analysis does not provide betting advice.

[Publication safeguards](docs/FORECAST_OPERATIONS.md#nfl-publication-checks) · [Design system](docs/DESIGN.md)
