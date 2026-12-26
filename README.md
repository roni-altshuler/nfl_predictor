# <img src="docs/gridiron-mark.png" alt="American football with yard lines and a rising probability curve" width="72" height="72" align="middle"> Gridiron

Explore pregame win probabilities for NFL and FBS football, follow playoff scenarios and check how the earliest saved picks performed.

[Hosted demo](https://nfl-predictor-five.vercel.app/) · [Schedule](https://nfl-predictor-five.vercel.app/games) · [Accuracy](https://nfl-predictor-five.vercel.app/accuracy) · [Forecast guide](docs/FORECAST_OPERATIONS.md)

**Deployment status** · At the December 26, 2026 review, the demo served [an older revision](https://github.com/roni-altshuler/nfl_predictor/commit/cd561686f1bf2c47a759a1f8d637c888cc9baada). The shared-link fix below describes this repository. Automatic Git deployments are disabled. Publishing the website requires a separate release.

## What the snapshot covers

The [NFL forecast file](backend/data/predictions/game_forecasts.json) was generated **December 24, 2026 at 17:35 UTC**. It contains 48 matchups. The training cutoff is the latest included game’s scheduled start, December 22 at 01:15 UTC. New scores can appear before forecasts and standings refresh. Check the timestamp on each page.

The [NFL confirmed Week 17 times](https://media.nfl.com/news-and-releases/nfl-finalizes-week-17-schedule--broncos-patriots-to-sunday-night). All 16 [Week 18](https://www.nfl.com/schedules/2026/by-week/week-18) kickoffs were unassigned at the December 26 review. **Kickoff TBD** applies to all 16, even where the saved schedule displays a placeholder date. This version can list those games as upcoming. Check the official schedule before relying on a displayed time. Playoff paths are simulations until the field and results are verified.

Forecast Lab reads the game ID and browser clock before displaying a shared matchup. If the requested game is missing or its saved kickoff has passed, you can return to the schedule without seeing another game’s probabilities in its place.

## How forecasts are checked

The NFL model estimates scoring margins from Elo strength, recent form, rest, venue and schedule context. It assigns probability to whole-point margins, including ties. Season simulations apply division and playoff rules with approximate tiebreaks. FBS uses a separate model and competition format. The Next.js site reads saved forecasts. Opening a page never trains the model.

- **Saved picks** · In the December 24 snapshot, the [first-pick record](backend/data/predictions/forecast_log.json) covers 224 finals, including two ties. Of 222 decided games, 133 were correct (59.9%). The conditional Brier score was 0.22803. The [comparison](backend/data/predictions/forecast_comparison.json) keeps later revisions separate.
- **Historical replay** · The [December 16 weekly benchmark](backend/data/diagnostics/market_benchmark.json) compared the same 5,834 decided games. Brier scores were 0.21988 for the margin model, 0.21978 for Elo and 0.24692 for the training-period home win rate. Lower is better. This retrospective comparison shows no clear advantage over Elo and is separate from the saved picks.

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
