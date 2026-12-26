"""Publish the forecast artifacts the frontend reads.

    python3 -m backend.scripts.forecast_season --sims 20000
    python3 -m backend.scripts.forecast_season --season 2026 --sims 5000
    python3 -m backend.scripts.forecast_season --season 2026 --games-only --db /path/to/local-copy.sqlite

--games-only runs a read-only regular-season dry run. Its stdout is a
per-game review, never an aggregate or a published prediction record.

Writes to `backend/data/predictions/`:

* `game_forecasts.json`   — one complete, verified pregame slate
* `season_projections.json` — the Monte Carlo output per franchise
* `power_ratings.json`    — current Elo, by team
* `playoff_picture.json`  — modal seeding and round-by-round probabilities

Two things here are easy to get wrong and expensive to get wrong
----------------------------------------------------------------

1. **`regress_to_season` must be called, and only here.** Elo applies its
   offseason carryover lazily, when the first game of a new season arrives.
   That is correct while walking a corpus and wrong the moment you stop
   walking and start projecting: this script fits on every game ever played
   and then asks for ratings for a season whose first game does not exist
   yet. Without the explicit call, the projection runs on END-OF-LAST-SEASON
   ratings and skips the single most valuable Elo setting the sweep found.
   **A forecaster must call it; a backtest must not.**

2. **The serving path is `FeatureBuilder.vector_for`, never
   `predict_from_elo`.** The sibling NBA project shipped a bug where the
   forecaster called the ratings-only shortcut against a 19-feature model, so
   eighteen features fell back to the intercept and it published an expected
   total of 14.1 points. That was caught only because a basketball game
   obviously does not end 6-8. The football version of the same bug publishes
   a total near 44 and a margin near 2 — completely plausible, and wrong.

   Independently check each served feature against the completed scores,
   current ratings and actual schedule before publication.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import shutil
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from sqlite3 import Row
from tempfile import TemporaryDirectory
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from backend.services.data.kickoffs import eligible_kickoff
from backend.services.data.venues import check_stored_venue
from backend.services.data.warehouse import (
    SEASON_TYPE_POSTSEASON,
    SEASON_TYPE_REGULAR,
    Warehouse,
    get_warehouse,
)
from backend.services.espn.client import ESPNClient, current_season, expected_regular_games, regular_season_weeks
from backend.services.playoffs.bracket import seeds_per_conference
from backend.services.prediction.feature_builder import (
    FEATURE_NAMES,
    FeatureBuilder,
    constant_features,
    validate_served_features,
)
from backend.services.prediction.margin_model import MarginModel
from backend.services.prediction.slate import check_results, preview_slate
from backend.services.ratings.elo import EloConfig, EloRatingSystem
from backend.services.simulation.season_simulator import Fixture, SeasonSimulator
from backend.scripts.build_playoff_scenarios import scenario_ids, scenario_payload, SIMULATION_VERSION

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s"
)
logger = logging.getLogger("forecast_season")

OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "predictions"
MODEL_VERSION = "nfl-margin-lattice-1"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _schedule(warehouse: Warehouse, season: int) -> List[Row]:
    return list(warehouse.iter_scheduled(
        seasons=(season,), season_types=(SEASON_TYPE_REGULAR, SEASON_TYPE_POSTSEASON)
    ))


def _verified_schedule(warehouse: Warehouse, season: int, cutoff: datetime) -> List[Row]:
    """Aggregate publication requires every remaining game."""
    fixtures = _schedule(warehouse, season)
    blocked = []
    for fixture in fixtures:
        check_stored_venue(fixture)
        if eligible_kickoff(fixture, cutoff) is None:
            blocked.append(str(fixture["game_id"]))
    if blocked:
        raise ValueError(
            "Cannot publish a partial season. Unverified or elapsed kickoff for fixture(s): "
            + ", ".join(blocked) + ". Use --games-only with a local --db for a separate dry run."
        )
    return fixtures


def _publish(
    warehouse: Warehouse, season: int, fixtures: List[Row],
    artifacts: Dict[str, bytes], snapshots: List[Dict[str, Any]],
) -> None:
    """Check the clock and the exact source rows again after all slow work."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUT_DIR) as staging:
        backup = Path(staging) / "prior"
        backup.mkdir()
        for filename, payload in artifacts.items():
            (Path(staging) / filename).write_bytes(payload)
            if (OUT_DIR / filename).exists():
                shutil.copy2(OUT_DIR / filename, backup / filename)

        # Preflight again after serialization. The final clock sample belongs
        # *after* SQLite acquired the write lock and any filesystem latency.
        def check_clock() -> None:
            now = _now()
            for row in fixtures:
                if eligible_kickoff(row, now) is None:
                    raise ValueError(f"Reached kickoff or lost timing proof for fixture {row['game_id']}.")

        replaced: List[str] = []
        try:
            with warehouse.stage_predictions(snapshots):
                if _verified_schedule(warehouse, season, _now()) != fixtures:
                    raise ValueError("Schedule changed during simulation. Refusing to publish.")
                check_clock()
                for filename in artifacts:
                    (Path(staging) / filename).replace(OUT_DIR / filename)
                    replaced.append(filename)
                check_clock()
        except Exception:
            # SQLite rolls back the append. Restore any already-swapped files.
            # A process crash still requires the workflow's retained backup.
            for filename in reversed(replaced):
                if (backup / filename).exists():
                    (backup / filename).replace(OUT_DIR / filename)
                else:
                    (OUT_DIR / filename).unlink()
            raise


async def postseason_seeds(season, franchises):
    """Use the league standings once the regular schedule is settled."""
    client = ESPNClient()
    try:
        standings = await client.get_standings(season=season, level=3)
    finally:
        await client.close()
    ranks = {}
    for conference in (standings or {}).get("children", []):
        for division in conference["children"]:
            for entry in division["standings"]["entries"]:
                for stat in entry["stats"]:
                    if stat["name"] == "playoffSeed":
                        ranks[str(entry["team"]["id"])] = int(stat["value"])
    fields = {}
    for team in franchises:
        rank = ranks.get(str(team["espn_id"]))
        if rank is None or rank < 1:
            raise ValueError("missing postseason standings")
        fields.setdefault(team["conference"], {})[rank] = int(team["team_id"])
    if len(fields) != 2 or any(set(r) != set(range(1, 17)) for r in fields.values()):
        raise ValueError("incomplete playoff standings")
    return {conf: [order[i] for i in range(1, seeds_per_conference(season)+1)]
            for conf, order in fields.items()}


def run(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=None)
    parser.add_argument("--sims", type=int, default=20000)
    parser.add_argument("--db")
    parser.add_argument("--games-only", action="store_true",
                        help="Read-only individual game review on a local regular-season warehouse")
    args = parser.parse_args(argv)

    season = args.season or current_season()
    if args.games_only:
        if not args.db:
            parser.error("--games-only requires an explicit local --db")
        with closing(Warehouse(Path(args.db), read_only=True)) as warehouse:
            return _run(warehouse, season, args.sims, games_only=True)
    warehouse = get_warehouse(args.db) if args.db else get_warehouse()
    return _run(warehouse, season, args.sims, games_only=False)


def _run(warehouse: Warehouse, season: int, sims: int, *, games_only: bool) -> int:
    cutoff = _now()
    if games_only:
        version = warehouse.conn.execute("PRAGMA data_version").fetchone()[0]
        schedule = _schedule(warehouse, season)
    else:
        fixtures = _verified_schedule(warehouse, season, cutoff)

    # ---- 1. fit on everything that has been played
    rows = list(warehouse.iter_games(
        season_types=(SEASON_TYPE_REGULAR, SEASON_TYPE_POSTSEASON)
    ))
    check_results(rows, season, cutoff)
    franchises = warehouse.franchises()
    team_rows = {int(t["team_id"]): t for t in franchises}
    played = [dict(r) for r in rows if r["season"] == season and r["season_type"] == SEASON_TYPE_REGULAR]
    playoffs = [r for r in rows if r["season"] == season and r["season_type"] == SEASON_TYPE_POSTSEASON]
    if games_only:
        fixtures, deferred = preview_slate(schedule, rows, team_rows, season, cutoff)
        if not fixtures:
            raise ValueError("No verified games with complete rest history at the cutoff")
    else:
        regular = [r for r in fixtures if r["season_type"] == SEASON_TYPE_REGULAR]
        if len(played) + len(regular) != expected_regular_games(season):
            raise ValueError("Incomplete regular season. Cannot simulate an aggregate.")
        if regular and (playoffs or len(regular) != len(fixtures)):
            raise ValueError("Cannot lock the postseason with regular-season games still pending")

    logger.info("fitting on %d played games", len(rows))
    elo = EloRatingSystem(EloConfig())
    rated = elo.run(rows)
    divisions = {int(t["team_id"]): t["division"] for t in franchises}

    builder = FeatureBuilder()
    builder.set_divisions(divisions)
    weeks_map = {s: regular_season_weeks(s) for s in range(2002, season + 2)}
    X, margins, totals, _meta = builder.build(
        rated, rows, weeks_in_season_for=weeks_map
    )

    dead_in_training = constant_features(X)
    if dead_in_training:
        logger.error("features constant in TRAINING: %s", dead_in_training)
        return 1

    model = MarginModel()
    params = model.fit(X, margins, totals, FEATURE_NAMES, trained_through=max(str(r["date_utc"]) for r in rows))
    logger.info(
        "fitted on %d games: margin_sd %.3f, total_sd %.3f, home advantage %+.2f pts",
        params.n_train, params.margin_sd, params.total_sd, model._margin_coef[0],
    )

    # ---- 2. the offseason regression. Forecaster-only. See the docstring.
    if elo.regress_to_season(season):
        logger.info(
            "applied offseason regression to %s at carryover %.2f",
            season, elo.config.carryover,
        )

    # ---- 3. price every remaining fixture, through the SERVING path
    logger.info("pricing %d remaining fixtures", len(fixtures))

    served_vectors: List[np.ndarray] = []
    forecasts: List[Dict[str, Any]] = []
    sim_fixtures: List[Fixture] = []
    playoff_fixtures: List[Fixture] = []

    for row in fixtures:
        home_id, away_id = int(row["home_team_id"]), int(row["away_team_id"])
        if home_id not in team_rows or away_id not in team_rows:
            raise ValueError(f"unknown team in fixture {row['game_id']}")
        # Training can run past kickoff. Never advance the rest clock on that game.
        kickoff = eligible_kickoff(row, _now())
        if kickoff is None:
            raise ValueError(f"fixture {row['game_id']}: kickoff unverified or elapsed before pricing")
        vector = builder.vector_for(
            home_team_id=home_id,
            away_team_id=away_id,
            home_elo=elo.get(home_id),
            away_elo=elo.get(away_id),
            kickoff=kickoff,
            week=int(row["week"]),
            weeks_in_season=weeks_map.get(season, 18),
            neutral_site=bool(row["neutral_site"]),
        )
        served_vectors.append(vector)
        forecast = model.predict(vector[None, :])[0]

        postseason = int(row["season_type"]) == SEASON_TYPE_POSTSEASON
        if postseason:
            forecast.require_winner()

        # The spread surface is published at the KEY NUMBERS plus the
        # market's own line. Football's margin lattice makes -3 and -7
        # qualitatively different from -4 and -8, so a page that shows only
        # the market line hides the thing this model knows.
        lines = sorted({
            -14.0, -10.0, -7.0, -6.0, -4.0, -3.0, 0.0,
            3.0, 4.0, 6.0, 7.0, 10.0, 14.0,
            *([float(row["spread_home"])] if row["spread_home"] is not None else []),
        })

        forecasts.append({
            "game_id": row["game_id"],
            "competition_id": row["competition_id"],
            "postseason": postseason,
            "round": row["postseason_round"],
            "season": season,
            "week": int(row["week"]),
            "date_utc": row["date_utc"],
            "kickoff_verified": True,
            "home_team_id": home_id,
            "away_team_id": away_id,
            "home": team_rows[home_id]["abbreviation"],
            "away": team_rows[away_id]["abbreviation"],
            "home_name": team_rows[home_id]["display_name"],
            "away_name": team_rows[away_id]["display_name"],
            "neutral_site": bool(row["neutral_site"]),
            "venue": row["venue"],
            **forecast.as_dict(),
            "margin_distribution": forecast.margin_distribution(),
            "spread_surface": forecast.spread_surface(lines),
            "market": {
                "ml_home": row["ml_home"],
                "ml_away": row["ml_away"],
                "spread_home": row["spread_home"],
                "total_points": row["total_points"],
                "provider": row["odds_provider"],
            },
        })
        (playoff_fixtures if postseason else sim_fixtures).append(Fixture(
            home_team_id=home_id,
            away_team_id=away_id,
            p_home=forecast.p_home,
            p_tie=forecast.p_tie,
            neutral=bool(row["neutral_site"]),
            game_id=str(row["game_id"]),
        ))

        # Advance the schedule clock. `iter_scheduled` yields in date order,
        # so this makes week 5's rest measure from week 4 rather than from
        # the team's last real game months ago. Without it every fixture in
        # the season sees the same offseason gap and `rest_diff` is
        # identically zero.
        builder.observe_scheduled(home_id, away_id, kickoff)

    # ---- 4. the train/serve guard. Refuse to publish a hollow model.
    if served_vectors:
        served = np.vstack(served_vectors)
        validate_served_features(
            served, fixtures, rows, {tid: elo.get(tid) for tid in team_rows},
            divisions, weeks_map.get(season, 18),
        )
        logger.info("train/serve check passed on %d features", served.shape[1])

    if games_only:
        # Do not share the published schema, output directory or snapshot table.
        # A flex or new final during the run invalidates the preview, even if
        # the eligible ID set looks unchanged.
        report = json.dumps({
            "kind": "regular_season_dry_run", "publishable": False,
            "season": season, "as_of": cutoff.isoformat(), "model_version": MODEL_VERSION,
            "trained_through": params.trained_through, "candidates": forecasts,
            "deferred": deferred, "aggregates_withheld": True,
        }, allow_nan=False)
        if (_schedule(warehouse, season) != schedule
                or version != warehouse.conn.execute("PRAGMA data_version").fetchone()[0]):
            raise ValueError("Warehouse changed during the dry run")
        now = _now()
        if now < cutoff or any(eligible_kickoff(r, now) is None for r in fixtures):
            raise ValueError("Clock changed or reached kickoff during the dry run")
        print(report)
        return 0

    # ---- 5. simulate the entire season, using the same results used for fitting
    teams_payload = [
        {
            "team_id": int(t["team_id"]),
            "display_name": t["display_name"],
            "abbreviation": t["abbreviation"],
            "conference": t["conference"],
            "division": t["division"],
            "elo": elo.get(int(t["team_id"])),
        }
        for t in franchises
    ]

    final_seeds = asyncio.run(postseason_seeds(season, franchises)) if played and not sim_fixtures else None
    # Standings only become observed once the fetch has completed.
    as_of = _now() if final_seeds is not None else cutoff
    if as_of < cutoff:
        raise ValueError("Clock moved backwards while observing postseason standings")
    generated_at = as_of.isoformat(timespec="microseconds")
    simulator = SeasonSimulator(simulations=sims)
    result = simulator.run(
        season, teams_payload, played,
        sim_fixtures,
        final_seeds=final_seeds,
        playoff_results=playoffs,
        playoff_fixtures=playoff_fixtures,
        generated_at=generated_at,
        scenario_game_ids=scenario_ids({"games": forecasts, "generated_at": generated_at}),
    )
    logger.info(
        "simulated %d seasons: %d played, %d remaining",
        sims, result.games_played, result.games_remaining,
    )

    # ---- 6. Prepare the whole publication in memory, including the exact
    # bytes that bind the scenario artifact. Revalidate before any output.
    staged: Dict[str, bytes] = {}

    def stage(filename: str, payload: Any) -> None:
        staged[filename] = json.dumps(payload, indent=2, allow_nan=False).encode()

    stage("game_forecasts.json", {
        "season": season,
        "generated_at": generated_at,
        "model_version": MODEL_VERSION,
        "trained_through": params.trained_through,
        "training_games": params.n_train,
        "season_start": min(
            (f["date_utc"] for f in forecasts), default=None
        ),
        "weeks_in_season": weeks_map.get(season, 18),
        "games": forecasts,
    })

    stage("season_projections.json", {
        **result.as_dict(),
        "seeds_final": final_seeds is not None,
        "seeds_observed_at": generated_at if final_seeds is not None else None,
        "postseason_games_played": len(playoffs),
        "postseason_results": [
            dict(game_id=r["game_id"], season=season, competition_id=r["competition_id"],
                 week=r["week"], round=r["postseason_round"], neutral=bool(r["neutral_site"]),
                 home=team_rows[r["home_team_id"]]["abbreviation"],
                 away=team_rows[r["away_team_id"]]["abbreviation"],
                 home_score=r["home_score"], away_score=r["away_score"],
                 actual_kickoff_utc=r["date_utc"], fetched_at=r["fetched_at"])
            for r in playoffs
        ],
        "simulation_version": SIMULATION_VERSION,
        "model_version": MODEL_VERSION,
        "seeds_per_conference": seeds_per_conference(season),
    })

    stage("playoff_scenarios.json", scenario_payload(result, staged["game_forecasts.json"]))

    stage("power_ratings.json", {
        "season": season,
        "generated_at": generated_at,
        "carryover_applied": True,
        "teams": sorted(
            [
                {
                    "team_id": int(t["team_id"]),
                    "name": t["display_name"],
                    "abbreviation": t["abbreviation"],
                    "conference": t["conference"],
                    "division": t["division"],
                    "elo": round(elo.get(int(t["team_id"])), 1),
                }
                for t in franchises
            ],
            key=lambda t: -t["elo"],
        ),
    })

    stage("playoff_picture.json", {
        "season": season,
        "generated_at": generated_at,
        "seeds_per_conference": seeds_per_conference(season),
        "byes_per_conference": 1 if season >= 2020 else 2,
        "conferences": {
            conf: [
                {
                    "team_id": t.team_id,
                    "abbreviation": t.abbreviation,
                    "name": t.name,
                    "division": t.division,
                    "wins": round(t.wins, 1),
                    "losses": round(t.losses, 1),
                    "p_division": round(t.p_division, 4),
                    "p_playoffs": round(t.p_playoffs, 4),
                    "p_bye": round(t.p_bye, 4),
                    "p_conference_title": round(t.p_conference_title, 4),
                    "p_championship": round(t.p_championship, 4),
                    "seed_distribution": {
                        str(k): round(v, 4) for k, v in t.seed_distribution.items()
                    },
                }
                for t in sorted(
                    [x for x in result.teams if x.conference == conf],
                    key=lambda x: -x.p_playoffs,
                )
            ]
            for conf in sorted({t.conference for t in result.teams if t.conference})
        },
    })

    # ---- 7. record what was claimed, in advance. See `record_predictions`.
    _publish(warehouse, season, fixtures, staged, [
        {
            "fixture_uid": f["game_id"],
            "generated_at": generated_at,
            "model_version": MODEL_VERSION,
            "competition_id": f["competition_id"],
            "season": season,
            "week": f["week"],
            "kickoff_utc": f["date_utc"],
            "home_team": f["home"],
            "away_team": f["away"],
            "p_home": f["p_home"],
            "p_away": f["p_away"],
            "p_tie": f["p_tie"],
            "exp_margin": f["exp_margin"],
            "exp_total": f["exp_total"],
        }
        for f in forecasts
    ])
    logger.info("recorded %d pre-kickoff forecasts", len(forecasts))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
