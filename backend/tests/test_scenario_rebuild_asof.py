"""Synthetic replay at a fixed cutoff. Never fit a model or run a simulation."""
from datetime import datetime, timedelta, timezone
import json
from unittest.mock import patch

import pytest

from backend.scripts import build_playoff_scenarios as rebuild


EARLY = '2027-01-14T12:00:00Z'
FINAL = '2027-01-16T23:00:00Z'
OBSERVED = '2027-01-17T05:10:00Z'
CUTOFF = '2027-01-17T12:00:00Z'


def empty(cutoff=EARLY):
    teams = [dict(team_id=i, abbreviation=f'T{i:02}', current_wins=0, current_losses=0,
                  current_ties=0, conference='AFC' if i <= 16 else 'NFC',
                  division=str((i-1)//4)) for i in range(1, 33)]
    common = dict(season=2026, generated_at=cutoff)
    return dict(
        game_forecasts=dict(**common, games=[]),
        power_ratings=dict(**common, teams=teams),
        season_projections=dict(**common, teams=[dict(t) for t in teams], games_played=0,
                                games_remaining=0, postseason_games_played=0, seeds_final=False),
        season_2026=dict(season=2026, generated_at='2027-01-17T13:00:00Z', games=[]),
    )


def regular_snapshot(cutoff=EARLY):
    data = empty(cutoff)
    projection = data['season_projections']
    archive = data['season_2026']
    evidence = []
    # A complete synthetic regular season. Every game ties, so the playoff
    # result must not count as a regular-season win or loss.
    order = [t['abbreviation'] for t in projection['teams']]
    for week in range(1, 18):
        start = datetime(2026, 9, 1, 18, tzinfo=timezone.utc) + timedelta(weeks=week-1)
        for i in range(16):
            result = dict(game_id=f'r{week}-{i}', home=order[i], away=order[-i-1],
                          week=week, home_score=10, away_score=10)
            archive['games'].append(dict(**result, postseason=False, round=None, neutral=False,
                                         date=start.date().isoformat()))
            evidence.append(dict(**result, source='espn', actual_kickoff_utc=start.isoformat(),
                                 fetched_at=(start + timedelta(hours=4)).isoformat()))
        order = [order[0], order[-1], *order[1:-1]]
    for team in projection['teams']:
        team['current_ties'] = 17
    archive.update(regular_season_games=272, postseason_games=0)
    data['forecast_comparison'] = dict(season=2026, generated_at='2027-01-17T12:00:05Z',
                                       settled_games=272, games=evidence)
    projection.update(games_played=272, postseason_results=[], seeds_final=True,
                      seeds_observed_at='2027-01-12T12:00:00Z',
                      projected_seeds={'AFC': [1, 5, 9, 13, 2, 3, 4],
                                       'NFC': [17, 21, 25, 29, 18, 19, 20]})
    return data


def playoff_snapshot(cutoff=CUTOFF):
    data = regular_snapshot(cutoff)
    projection = data['season_projections']
    archive = data['season_2026']
    comparison = data['forecast_comparison']
    result = dict(game_id='wild', week=1, home='T05', away='T04', home_score=21, away_score=17)
    archive['games'].append(dict(**result, postseason=True, round='wild-card', neutral=False,
                                 date='2027-01-16'))
    archive['postseason_games'] = 1
    # The original schedule was moved. Only the result's stored kickoff counts.
    comparison['games'].append(dict(**result, source='espn', actual_kickoff_utc=FINAL,
                                    fetched_at=OBSERVED, first={'scheduled_kickoff_utc': '2027-01-13T23:00:00Z'}))
    comparison['settled_games'] = 273
    lock = dict(**result, season=2026, competition_id='nfl.playoffs', round='wild-card',
                neutral=False, actual_kickoff_utc='2027-01-16T18:00:00-05:00',
                fetched_at='2027-01-17T00:10:00-05:00')
    projection.update(postseason_games_played=1, postseason_results=[lock])
    return data


class ReachedSimulation(Exception):
    pass


def intercept(tmp_path, data, *, reject=None):
    root = tmp_path / 'predictions'
    root.mkdir(exist_ok=True)
    history = tmp_path / 'history'
    history.mkdir(exist_ok=True)
    for name, value in data.items():
        directory = history if name == 'season_2026' else root
        (directory / (name + '.json')).write_text(json.dumps(value))
    (root / 'playoff_scenarios.json').write_bytes(b'prior publication')

    def snapshot():
        return {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}

    before = snapshot()
    with patch.object(rebuild, 'SeasonSimulator') as simulator:
        simulator.return_value.run.side_effect = ReachedSimulation
        with pytest.raises(ValueError if reject else ReachedSimulation, match=reject):
            rebuild.run(['--data-dir', str(tmp_path)])
        if reject:
            simulator.assert_not_called()
        else:
            simulator.return_value.run.assert_called_once()
    assert snapshot() == before
    return simulator.return_value.run.call_args


def test_empty_probe_is_not_a_full_regular_season(tmp_path):
    intercept(tmp_path, empty(), reject='regular-season coverage')


def test_january_14_probe_rejects_an_extra_future_lock(tmp_path):
    data = regular_snapshot()
    assert intercept(tmp_path, data).kwargs['playoff_results'] == []
    data['season_2026']['games'].append(dict(
        game_id='synthetic', date='2027-01-16', postseason=True, round='wild-card',
        home='T01', away='T02', home_score=21, away_score=17, fetched_at=OBSERVED,
    ))
    intercept(tmp_path, data, reject='postseason_games_played')


def test_later_archive_write_is_safe_with_matching_earlier_observations(tmp_path):
    data = playoff_snapshot(OBSERVED)
    args = intercept(tmp_path, data)
    assert len(args.args[2]) == 272
    assert args.kwargs['playoff_results'] == [
        dict(home_team_id=5, away_team_id=4, home_score=21, away_score=17)
    ]
    assert args.kwargs['final_seeds'] == data['season_projections']['projected_seeds']


@pytest.mark.parametrize('cutoff', [EARLY, FINAL, '2027-01-17T05:09:59Z'])
def test_result_unavailable_despite_matching_count_and_original_earlier_schedule(tmp_path, cutoff):
    intercept(tmp_path, playoff_snapshot(cutoff), reject='result unavailable')


@pytest.mark.parametrize('field,value', [
    ('game_id', 'other'), ('season', 2025), ('competition_id', 'nfl'),
    ('week', 2), ('round', 'divisional'), ('neutral', True), ('neutral', 0),
    ('home', 'T04'), ('away', 'T05'), ('home_score', 14), ('away_score', 28),
    ('actual_kickoff_utc', '2027-01-16T19:00:00Z'), ('fetched_at', CUTOFF),
])
def test_same_count_cannot_hide_changed_lock(tmp_path, field, value):
    data = playoff_snapshot()
    data['season_projections']['postseason_results'][0][field] = value
    intercept(tmp_path, data, reject='playoff')


@pytest.mark.parametrize('value', [None, '2027-01-12', '2027-01-12T13:00', '2027-01-17T12:00:01Z'])
def test_standings_need_an_explicit_as_of_observation(tmp_path, value):
    data = playoff_snapshot()
    data['season_projections']['seeds_observed_at'] = value
    intercept(tmp_path, data, reject='playoff field')


@pytest.mark.parametrize('key,value', [
    ('actual_kickoff_utc', None), ('actual_kickoff_utc', '2027-01-16'),
    ('actual_kickoff_utc', '2026-01-16T23:00:00Z'), ('fetched_at', FINAL),
    ('fetched_at', '2027-01-17T05:10'), ('fetched_at', None),
    ('source', 'unknown'), ('away_score', 28), ('game_id', 'r1-0'),
])
def test_comparison_needs_unique_result_evidence(tmp_path, key, value):
    data = playoff_snapshot()
    data['forecast_comparison']['games'][-1][key] = value
    intercept(tmp_path, data, reject='comparison|result')


def test_regular_observations_must_also_predate_cutoff(tmp_path):
    data = playoff_snapshot()
    data['forecast_comparison']['games'][0]['fetched_at'] = '2027-01-18T01:00Z'
    intercept(tmp_path, data, reject='r1-0: result unavailable')


def test_missing_comparison_cannot_be_replaced_with_archive_calendar_dates(tmp_path):
    data = playoff_snapshot()
    del data['forecast_comparison']
    intercept(tmp_path, data, reject='missing result observation')


@pytest.mark.parametrize('snapshot', [regular_snapshot, playoff_snapshot])
def test_no_short_regular_season_even_with_agreeing_totals(tmp_path, snapshot):
    data = snapshot()
    data['season_2026']['games'].pop(0)
    data['season_2026']['regular_season_games'] -= 1
    data['forecast_comparison']['games'].pop(0)
    data['forecast_comparison']['settled_games'] -= 1
    data['season_projections']['games_played'] -= 1
    intercept(tmp_path, data, reject='regular-season coverage')


def test_projected_field_cannot_authorize_a_playoff_lock(tmp_path):
    data = playoff_snapshot()
    data['season_projections']['seeds_final'] = False
    intercept(tmp_path, data, reject='requires final seeds')


def test_one_game_left_requires_the_full_regular_schedule_and_both_expected_teams(tmp_path):
    data = regular_snapshot('2026-12-23T12:00Z')
    archive = data['season_2026']
    comparison = data['forecast_comparison']
    projection = data['season_projections']
    game = archive['games'].pop()
    archive['regular_season_games'] = 271
    comparison['games'].pop()
    comparison['settled_games'] = 271
    projection.update(games_played=271, games_remaining=1, seeds_final=False, seeds_observed_at=None)
    teams = {t['abbreviation']: t for t in projection['teams']}
    home, away = teams[game['home']], teams[game['away']]
    home['current_ties'] = away['current_ties'] = 16
    fixture = dict(
        game_id=game['game_id'], season=2026, competition_id='nfl', postseason=False,
        week=17, round=None, home=game['home'], away=game['away'],
        home_team_id=home['team_id'], away_team_id=away['team_id'],
        kickoff_verified=True, date_utc='2026-12-24T21:00Z', neutral_site=False,
        venue='Synthetic Stadium', p_home=0.55, p_tie=0.01,
    )
    data['game_forecasts']['games'].append(fixture)
    args = intercept(tmp_path, data)
    assert len(args.args[2]) == 271 and len(args.args[3]) == 1
    assert args.kwargs['final_seeds'] is None
    projection['games_remaining'] = 0
    intercept(tmp_path, data, reject='remaining schedule')
    projection['games_remaining'] = 1
    del fixture['round']
    intercept(tmp_path, data, reject='competition stage')
    other = next(t for t in teams.values() if t['current_ties'] == 17)
    fixture.update(round=None, home=other['abbreviation'], home_team_id=other['team_id'])
    intercept(tmp_path, data, reject='regular-season coverage')


def with_future_game():
    data = playoff_snapshot()
    data['game_forecasts']['games'].append(dict(
        game_id='next', season=2026, competition_id='nfl.playoffs', postseason=True,
        week=1, round='wild-card', home='T09', away='T03', home_team_id=9, away_team_id=3,
        kickoff_verified=True, date_utc='2027-01-17T21:00Z', neutral_site=False,
        venue='Synthetic Stadium', p_home=0.55, p_tie=0,
    ))
    return data


def test_matching_scheduled_playoff_fixture(tmp_path):
    args = intercept(tmp_path, with_future_game())
    assert [g.game_id for g in args.kwargs['playoff_fixtures']] == ['next']


@pytest.mark.parametrize('change', [
    {'game_id': 'wild'}, {'kickoff_verified': False}, {'date_utc': CUTOFF},
    {'round': 'conference'}, {'home_team_id': 4}, {'season': 2027},
    {'competition_id': 'nfl'}, {'week': True}, {'week': 4, 'round': 'super-bowl'},
    {'week': 5, 'round': 'super-bowl', 'neutral_site': False}, {'postseason': 1},
    {'away': 'T09', 'away_team_id': 9}, {'home_team_id': 9.0},
    {'venue': 'T.B.D.'}, {'venue': ''}, {'neutral_site': 0}, {'neutral_site': 'false'},
])
def test_future_games_must_be_distinct_verified_fixtures(tmp_path, change):
    data = with_future_game()
    data['game_forecasts']['games'][0].update(change)
    intercept(tmp_path, data, reject='scheduled|fixture|stage|participant|season')


@pytest.mark.parametrize('field', ['venue', 'neutral_site', 'season', 'competition_id', 'round', 'postseason'])
def test_future_games_require_explicit_stage_and_venue(tmp_path, field):
    data = with_future_game()
    del data['game_forecasts']['games'][0][field]
    intercept(tmp_path, data, reject='fixture|stage')
