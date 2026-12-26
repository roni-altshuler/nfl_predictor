"""Publish conditional playoff outlooks from one coherent forecast snapshot.

No new game predictions, no warehouse writes. This can rebuild the outlook from
committed game forecasts, ratings and actual results when a warehouse release is
unavailable. The daily forecaster calls scenario_payload on its own simulation.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from backend.services.data.kickoffs import parse_kickoff
from backend.services.data.venues import require_fixture_venue
from backend.services.espn.client import (
    NFL_COMPETITION_ID, NFL_PLAYOFFS_COMPETITION_ID, expected_regular_games,
    postseason_round, regular_season_games, regular_season_weeks, season_bounds,
)
from backend.services.simulation.season_simulator import Fixture, SeasonSimulator

SIMULATION_VERSION = 'nfl-season-h2h-2'
SEEDING_NOTE = 'Head-to-head, division and conference records are applied. Common-games and deeper tiebreakers remain approximated.'


def scenario_ids(forecasts):
    upcoming = [g for g in forecasts['games'] if datetime.fromisoformat(g['date_utc'].replace('Z', '+00:00')) > datetime.fromisoformat(forecasts['generated_at'].replace('Z', '+00:00'))]
    if not upcoming:
        return []
    week = min(upcoming, key=lambda g: g['date_utc'])['week']
    return [str(g['game_id']) for g in upcoming if g['week'] == week]


def scenario_payload(result, forecast_bytes):
    forecast = json.loads(forecast_bytes)
    if result.season != forecast['season'] or result.generated_at != forecast['generated_at']:
        raise ValueError('simulation and forecast snapshots must match')
    return dict(season=result.season, generated_at=result.generated_at,
        computed_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
        model_version=forecast['model_version'], simulation_version=SIMULATION_VERSION,
        forecast_sha256=hashlib.sha256(forecast_bytes).hexdigest(),
        simulations=result.simulations, min_branch_samples=200,
        method='conditional_simulation', seeding_note=SEEDING_NOTE,
        note='Conditional frequencies in the same simulated seasons, with shared team-strength uncertainty. These are not causal effects or live updates. Intervals measure Monte Carlo precision only.',
        baseline=[dict(team_id=t.team_id, abbreviation=t.abbreviation, name=t.name,
                       p_playoffs=round(t.p_playoffs, 6), p_division=round(t.p_division, 6),
                       p_championship=round(t.p_championship, 6)) for t in result.teams],
        games=result.scenarios)


def _indexed(rows, label):
    if not isinstance(rows, list):
        raise ValueError(f'missing {label} rows')
    result = {}
    for row in rows:
        uid = row.get('game_id') if isinstance(row, dict) else None
        if not isinstance(uid, str) or not uid or uid.strip() != uid or uid in result:
            raise ValueError(f'invalid or duplicate {label} game ID')
        result[uid] = row
    return result


def _require_match(row, expected, label):
    for key, value in expected.items():
        if key not in row or type(row[key]) is not type(value) or row[key] != value:
            raise ValueError(f'{label} disagrees on {key}')


def _check_stage(game, season, *, fixture=False):
    post, week = game.get('postseason'), game.get('week')
    if type(post) is not bool or type(week) is not int or week < 1:
        raise ValueError('invalid competition stage or week')
    if post:
        if week not in (1, 2, 3, 5 if season >= 2009 else 4):
            raise ValueError('invalid postseason week')
        competition, slug = NFL_PLAYOFFS_COMPETITION_ID, postseason_round(week)
    else:
        if week > regular_season_weeks(season):
            raise ValueError('invalid regular-season week')
        competition, slug = NFL_COMPETITION_ID, None
    # Archive rows identify the season in the envelope and competition via
    # postseason. Published future fixtures carry all three fields explicitly.
    stage = dict(round=slug)
    if fixture or 'season' in game:
        stage['season'] = season
    if fixture or 'competition_id' in game:
        stage['competition_id'] = competition
    _require_match(game, stage, 'competition stage')
    return competition


def _validate_as_of(root, forecast, projection, archive, by_abbr):
    """Prove the inputs were available when the source forecast was made.

    The archive and comparison are written later in the daily workflow.
    Their file times cannot establish when a final was known. Match each
    result to its ESPN observation and each playoff lock to the projection.
    """
    season = forecast['season']
    cutoff = parse_kickoff(forecast['generated_at'])
    if cutoff is None:
        raise ValueError('invalid source forecast cutoff')
    start, end = season_bounds(season)
    outcomes = _indexed(archive.get('games'), 'archive')
    scheduled = _indexed(forecast.get('games'), 'forecast')
    if outcomes.keys() & scheduled.keys():
        raise ValueError('a settled game is also scheduled')
    post_ids = {uid for uid, g in outcomes.items() if g.get('postseason') is True}
    n_regular = len(outcomes) - len(post_ids)
    _require_match(projection, dict(games_played=n_regular, postseason_games_played=len(post_ids)),
                   'projection result counts')
    if outcomes:
        _require_match(archive, dict(regular_season_games=n_regular, postseason_games=len(post_ids)),
                       'archive result counts')
    locks = _indexed(projection.get('postseason_results', []), 'playoff lock')
    if locks.keys() != post_ids:
        raise ValueError('archive postseason results differ from the frozen playoff locks')

    evidence = {}
    if outcomes:
        try:
            comparison = json.loads((root / 'forecast_comparison.json').read_bytes())
        except FileNotFoundError as exc:
            raise ValueError('missing result observation evidence') from exc
        _require_match(comparison, dict(season=season, settled_games=len(outcomes)), 'comparison')
        evidence = _indexed(comparison.get('games'), 'comparison')
        if evidence.keys() != outcomes.keys():
            raise ValueError('comparison result identities differ from archive')

    last_regular, first_playoff = None, None
    regular_counts = Counter()
    for uid, game in outcomes.items():
        competition = _check_stage(game, season)
        if (game.get('home') not in by_abbr or game.get('away') not in by_abbr
                or game['home'] == game['away'] or type(game.get('neutral')) is not bool
                or any(type(game.get(k)) is not int or game[k] < 0 for k in ('home_score', 'away_score'))):
            raise ValueError(f'{uid}: invalid archived participants, venue or score')
        observed = evidence[uid]
        identity = {k: game[k] for k in ('week', 'home', 'away', 'home_score', 'away_score')}
        _require_match(observed, dict(source='espn', **identity), f'{uid} result evidence')
        kickoff = parse_kickoff(observed.get('actual_kickoff_utc'))
        fetched = parse_kickoff(observed.get('fetched_at'))
        if (kickoff is None or fetched is None or not start <= kickoff < end
                or not kickoff < fetched <= cutoff or game.get('date') != kickoff.date().isoformat()):
            raise ValueError(f'{uid}: result unavailable at the forecast cutoff')
        if not game['postseason']:
            regular_counts.update((game['home'], game['away']))
            last_regular = max(last_regular or kickoff, kickoff)
            continue
        first_playoff = min(first_playoff or kickoff, kickoff)
        lock = locks[uid]
        _require_match(lock, dict(season=season, competition_id=competition, round=game['round'],
                                  neutral=game['neutral'], **identity), f'{uid} playoff lock')
        if (parse_kickoff(lock.get('actual_kickoff_utc')) != kickoff
                or parse_kickoff(lock.get('fetched_at')) != fetched
                or game['home_score'] == game['away_score']
                or (game['round'] == 'super-bowl' and not game['neutral'])):
            raise ValueError(f'{uid}: unverified playoff kickoff, observation, venue or winner')

    regular_remaining = 0
    for uid, game in scheduled.items():
        _check_stage(game, season, fixture=True)
        kickoff = parse_kickoff(game.get('date_utc'))
        if (game.get('kickoff_verified') is not True or kickoff is None
                or not start <= kickoff < end or kickoff <= cutoff):
            raise ValueError(f'{uid}: unverified or elapsed fixture at forecast cutoff')
        require_fixture_venue(uid, game.get('venue'), game.get('neutral_site'), game['round'])
        if game.get('home') == game.get('away'):
            raise ValueError(f'{uid}: fixture requires distinct participants')
        for side in ('home', 'away'):
            if game.get(side) not in by_abbr:
                raise ValueError(f'{uid}: forecast participant mismatch')
            _require_match(game, {side + '_team_id': by_abbr[game[side]]['team_id']},
                           f'{uid} forecast participant')
        if not game['postseason']:
            regular_counts.update((game['home'], game['away']))
            regular_remaining += 1
    _require_match(projection, dict(games_remaining=regular_remaining), 'remaining schedule')
    if (n_regular + regular_remaining != expected_regular_games(season)
            or any(count > regular_season_games(season) for count in regular_counts.values())):
        raise ValueError('incomplete or inconsistent regular-season coverage')
    if projection.get('seeds_final') is True:
        observed = parse_kickoff(projection.get('seeds_observed_at'))
        if (regular_remaining
                or not projection.get('projected_seeds') or observed is None
                or not last_regular < observed <= cutoff
                or (first_playoff is not None and first_playoff <= last_regular)):
            raise ValueError('final playoff field unavailable at the forecast cutoff')
    elif (projection.get('seeds_final') is not False or locks or regular_remaining != len(scheduled)):
        raise ValueError('postseason requires final seeds observed by the forecast cutoff')


def run(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-dir', type=Path, default=Path('backend/data'))
    p.add_argument('--sims', type=int, default=20000)
    p.add_argument('--output', type=Path)
    args = p.parse_args(argv)
    root = args.data_dir / 'predictions'
    raw = (root / 'game_forecasts.json').read_bytes()
    forecast = json.loads(raw)
    ratings = json.loads((root / 'power_ratings.json').read_text())
    projection = json.loads((root / 'season_projections.json').read_text())
    archive = json.loads((args.data_dir / 'history' / f"season_{forecast['season']}.json").read_text())
    for data in (ratings, projection):
        if (data['season'], data['generated_at']) != (forecast['season'], forecast['generated_at']):
            raise ValueError('ratings, projection and forecasts must share one publication')
    if archive['season'] != forecast['season']:
        raise ValueError('archive season mismatch')
    teams = ratings['teams']
    by_abbr = {t['abbreviation']: t for t in teams}
    if (len(teams) != 32 or len(by_abbr) != 32 or len({t['team_id'] for t in teams}) != 32
            or len(projection['teams']) != 32 or {t['abbreviation']: t['team_id'] for t in projection['teams']}
            != {abbr: t['team_id'] for abbr, t in by_abbr.items()}):
        raise ValueError('ratings and projection must identify the same 32 unique franchises')
    _validate_as_of(root, forecast, projection, archive, by_abbr)
    played = []
    playoffs = []
    records = {t['team_id']: [0, 0, 0] for t in teams}
    for g in archive['games']:
        h, a = by_abbr[g['home']]['team_id'], by_abbr[g['away']]['team_id']
        hs, aw = g['home_score'], g['away_score']
        game = dict(home_team_id=h, away_team_id=a, home_score=hs, away_score=aw)
        if g['postseason']:
            playoffs.append(game)
            continue
        played.append(game)
        records[h][2 if hs == aw else 0 if hs > aw else 1] += 1
        records[a][2 if hs == aw else 0 if aw > hs else 1] += 1
    for t in projection['teams']:
        if records[t['team_id']] != [t['current_wins'], t['current_losses'], t['current_ties']]:
            raise ValueError('archive team record differs from the forecast snapshot')
    remaining = [Fixture(g['home_team_id'], g['away_team_id'], g['p_home'], g['p_tie'], g['neutral_site'], g['game_id']) for g in forecast['games']]
    fixtures = [f for f,g in zip(remaining, forecast['games']) if not g.get('postseason')]
    post = [f for f,g in zip(remaining, forecast['games']) if g.get('postseason')]
    result = SeasonSimulator(simulations=args.sims).run(forecast['season'], teams, played, fixtures,
        final_seeds=projection['projected_seeds'] if projection.get('seeds_final') else None,
        playoff_results=playoffs, playoff_fixtures=post,
        generated_at=forecast['generated_at'], scenario_game_ids=scenario_ids(forecast))
    out = args.output or root / 'playoff_scenarios.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(scenario_payload(result, raw), indent=2, allow_nan=False) + '\n')
    tmp.replace(out)
    print(f'{len(result.scenarios)} fixture scenarios, {args.sims} simulations, {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(run())
