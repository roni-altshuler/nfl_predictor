# <img src="docs/gridiron-mark.png" alt="American football with yard lines and a rising probability curve" width="72" height="72" align="middle"> Gridiron

[**Open the Gridiron forecast guide**](https://roni-altshuler.github.io/nfl_predictor/)

Score your own football predictions and learn how kickoff times, ties and playoff seeding affect forecast evaluation.

**The public site is a guide and calculator only.** It has no current forecasts, game schedule, results or playoff projections.

- [Score a prediction](https://roni-altshuler.github.io/nfl_predictor/#score) · Enter your pregame percentages for a home win, tie and away win, then choose the final outcome. The calculator runs in your browser without sending or saving your entries.
- [Check the kickoff cutoff](https://roni-altshuler.github.io/nfl_predictor/#kickoff) · Learn what evidence establishes that a pick was available before kickoff.
- [Follow the playoff rounds](https://roni-altshuler.github.io/nfl_predictor/#playoffs) · See how byes and reseeding work and how a clinched berth differs from a simulated path.
- [Read the scorecard](https://roni-altshuler.github.io/nfl_predictor/#method) · Compare pick accuracy with Brier score and log loss, and learn why one game cannot establish calibration.

## Experimental models and validation

The repository also contains a local Next.js research app and Python models. The NFL model estimates scoring margins from Elo strength, recent form, rest, venue and schedule context. Whole-point margins give ties their own probability. Season simulations approximate some tiebreakers. FBS uses a separate model and competition format.

The [scoring review](docs/FORECAST_COMPARISON_2026-10.md#selection-and-scoring) separates the earliest retained pick from later revisions. The unique highest probability determines the three-way pick. On decided games, Brier score and log loss use the home win probability divided by the sum of both teams’ win probabilities. The calculator withholds both scores if that sum is zero.

The [historical benchmark](docs/FORECAST_OPERATIONS.md#model-and-evidence) compares the margin model with Elo and a home-win baseline on the same decided games, using earlier games for training. A retrospective replay cannot establish when a pick was publicly available.

## Run the research app locally

Use Node.js 20. The saved seasons work without a database download. Optional live scores and game details may contact ESPN.

```bash
npm ci
npm run dev
```

Open `http://localhost:3000/` to explore the research app. Its schedule, Forecast Lab and season archives are separate from the public guide.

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

For the research app’s browser tests, follow the [frontend checks](.github/actions/frontend-checks/action.yml) to use the same offline fixtures and browser settings as CI.

To test the public guide locally after `npm ci`, install Chromium with `npx playwright install chromium` if needed. Stage only the guide files and project mark in a temporary directory.

```bash
site=$(mktemp -d)
install -m 644 methods-guide/{index.html,404.html,guide.css,score.js} "$site/"
install -m 644 docs/gridiron-mark.png "$site/mark.png"
touch "$site/.nojekyll"
node scripts/methods_guide_audit.cjs "$site"
```

## Research data and limits

For the research app, [ESPN](https://www.espn.com/nfl/) supplies schedules, results and available game details. [NFL standings](https://www.nfl.com/standings/) and league announcements provide cross-checks. The [source guide](docs/FORECAST_OPERATIONS.md) lists college schedule corrections and playoff rules. Historical injury reports, odds timestamps and venue evidence are incomplete. A small playoff sample limits precision. This independent analysis does not provide betting advice.

[Publication safeguards](docs/FORECAST_OPERATIONS.md#nfl-publication-checks) · [Design system](docs/DESIGN.md)
