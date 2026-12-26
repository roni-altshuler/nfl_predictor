"""End-to-end dry-run selection on synthetic inputs with a fixed model double."""
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.scripts import forecast_season as forecast
from backend.services.data.espn_loader import ESPNLoader
from backend.services.data.warehouse import GameRow, Warehouse

NOW = datetime(2026, 12, 25, 19, tzinfo=timezone.utc)
NEXT = datetime(2027, 1, 3, 18, tzinfo=timezone.utc)


def fixture(i, week, when):
    uid = str(week * 100 + i)
    comp = dict(id=uid, timeValid=when is not None, neutralSite=i == 0,
                venue={"fullName": "Synthetic Field"},
                status={"type": dict(name="STATUS_SCHEDULED", state="pre", completed=False)},
                competitors=[
                    dict(homeAway=side, team=dict(id=str(t), displayName=f"Team {t}", abbreviation=f"T{t}"))
                    for side, t in (("home", i + 1), ("away", 17 + (i + week) % 16))
                ])
    if when is not None:
        comp["date"] = when.isoformat()
    elif i % 2:
        comp.update(date="2027-01-10T05:00Z")
        comp["status"]["type"]["detail"] = "TBD"
    return dict(id=uid, _query=dict(season=2026, season_type=2, week=week), competitions=[comp])


def load(db, events):
    ESPNLoader(db).load_events(events)
    with db.transaction() as conn:
        conn.execute("UPDATE scheduled_games SET fetched_at=?", (NOW.isoformat(),))


@pytest.fixture
def season(tmp_path, monkeypatch):
    w = Warehouse(tmp_path / "copy.sqlite")
    w.migrate()
    for i in range(1, 33):
        w.upsert_team(str(i), f"Team {i}", abbreviation=f"T{i}", conference="A" if i <= 16 else "B",
                      division=f"D{i % 4}")
    games = []
    for week in range(1, 17):
        if week == 8:
            continue
        for i in range(16):
            date = datetime(2026, 9, 1, 18, tzinfo=timezone.utc) + timedelta(weeks=week-1, days=i % 3)
            games.append(GameRow(str(week*100+i), "espn", "nfl", 2026, 2, week, date.isoformat(),
                                 i+1, 17+(i+week) % 16, 14+i, 21+week%3,
                                 extra=dict(neutral_site=int(i == 0))))
    ESPNLoader(w)  # Register the two canonical competitions before inserting finals.
    w.upsert_games(games)
    with w.transaction() as conn:
        conn.execute("UPDATE games SET fetched_at=?", ((NOW - timedelta(days=1)).isoformat(),))
    load(w, [fixture(i, week, NEXT if week == 17 else None) for week in (17, 18) for i in range(16)])
    w.record_predictions([dict(fixture_uid=str(week*100), generated_at="2026-08-01T10:00:00Z",
        season=2026, week=week, competition_id="nfl", home_team="T1", away_team=f"T{17+week%16}",
        kickoff_utc=stamp, model_version="original", p_home=.45, p_away=.54, p_tie=.01)
        for week, stamp in [(17, NEXT.isoformat()), (18, "2027-01-10T05:00:00Z")]])
    out = tmp_path / "saved"
    out.mkdir()
    for file in ["game_forecasts", "forecast_log", "season_projections", "playoff_scenarios", "power_ratings"]:
        (out / (file + ".json")).write_bytes(b"original\n")
    saved = {p: p.read_bytes() for p in out.iterdir()}
    calls = [tuple(r) for r in w.conn.execute("SELECT * FROM prediction_snapshots")]
    monkeypatch.setattr(forecast, "OUT_DIR", out)
    monkeypatch.setattr(forecast, "_now", lambda: NOW)
    for name in ("_publish", "SeasonSimulator", "postseason_seeds"):
        monkeypatch.setattr(forecast, name, Mock(side_effect=AssertionError(name)))
    # Use real loader, Elo, feature builder and independent serving cross-check.
    # No trained parameters or new model probabilities are produced.
    stub = Mock(_margin_coef=[0.0])
    stub.fit.return_value = SimpleNamespace(n_train=len(games), margin_sd=1., total_sd=2.,
                                            trained_through=games[-1].date_utc)
    stub.predict.return_value = [SimpleNamespace(
        p_home=.5, p_tie=.01, as_dict=lambda: dict(p_home=.5, p_away=.49, p_tie=.01),
        margin_distribution=lambda: [], spread_surface=lambda lines: [],
    )]
    monkeypatch.setattr(forecast, "MarginModel", lambda: stub)
    yield w, stub
    assert {p: p.read_bytes() for p in out.iterdir()} == saved
    assert [tuple(r) for r in w.conn.execute("SELECT * FROM prediction_snapshots")] == calls
    w.close()


def review(db, capsys):
    assert forecast.run(["--season", "2026", "--db", str(db.path), "--games-only"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["kind"] == "regular_season_dry_run" and result["publishable"] is False
    assert result["aggregates_withheld"] and "games" not in result and "generated_at" not in result
    return result


def test_only_week_17_processed_with_identical_inputs_to_a_verified_control(season, capsys):
    db, model = season
    db.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    before = db.path.read_bytes()
    all_rows = list(db.iter_scheduled())
    report = review(db, capsys)
    assert db.path.read_bytes() == before and list(db.iter_scheduled()) == all_rows
    assert model.predict.call_count == len(report["candidates"]) == 16
    assert {r["game_id"] for r in report["candidates"]} == {str(1700+i) for i in range(16)}
    assert {r["neutral_site"] for r in report["candidates"]} == {True, False}
    assert {r["game_id"] for r in report["deferred"]} == {str(1800+i) for i in range(16)}
    assert all(r["reason"] == "Kickoff TBD" and "date_utc" not in r for r in report["deferred"])
    vectors = [call.args[0].tolist() for call in model.predict.call_args_list]
    model.reset_mock()
    load(db, [fixture(i, 18, NEXT + timedelta(days=7)) for i in range(16)])
    control = review(db, capsys)
    assert control["deferred"] == [] and len(control["candidates"]) == 32
    assert control["candidates"][:16] == report["candidates"]
    assert [call.args[0].tolist() for call in model.predict.call_args_list[:16]] == vectors


@pytest.mark.parametrize("when", [None, NOW, NOW - timedelta(seconds=1)])
def test_unresolved_predecessor_blocks_only_dependent_teams(season, capsys, when):
    db, model = season
    load(db, [fixture(0, 17, when)] + [fixture(i, 18, NEXT + timedelta(days=7)) for i in range(16)])
    report = review(db, capsys)
    assert {r["game_id"] for r in report["deferred"]} == {"1700", "1800", "1815"}
    assert len(report["candidates"]) == model.predict.call_count == 29


@pytest.mark.parametrize("sql", [
    "UPDATE scheduled_games SET reported_neutral_site=NULL WHERE game_id='1701'",
    "UPDATE scheduled_games SET neutral_site=0 WHERE game_id='1700'",
    "UPDATE scheduled_games SET venue='TBD' WHERE game_id='1801'",
    "UPDATE scheduled_games SET kickoff_evidence=NULL WHERE game_id='1801'",
    "UPDATE scheduled_games SET fetched_at='2026-12-26T00:00Z' WHERE game_id='1701'",
    "UPDATE scheduled_games SET home_team_id=1 WHERE game_id='1701'",
    "UPDATE scheduled_games SET competition_id='nfl.playoffs',season_type=3 WHERE game_id='1801'",
    "UPDATE games SET season=2027 WHERE game_id='100'",
    "UPDATE games SET fetched_at='2026-12-25T19:00:01Z' WHERE game_id='100'",
    "UPDATE games SET date_utc='2027-01-03T18:00Z' WHERE game_id='100'",
    "DELETE FROM scheduled_games WHERE game_id='1801'",
])
def test_invalid_identity_venue_coverage_or_late_observation_cannot_price(season, capsys, sql):
    db, model = season
    with db.transaction() as conn:
        conn.execute(sql)
    with pytest.raises(ValueError):
        review(db, capsys)
    model.fit.assert_not_called()
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("change", ["move", "cutoff", "late_final"])
def test_change_during_review_discards_the_report(season, capsys, monkeypatch, change):
    db, model = season

    def change_inputs(*args, **kwargs):
        if change == "move":
            load(db, [fixture(0, 17, NEXT + timedelta(hours=2))])
        elif change == "late_final":
            with db.transaction() as conn:
                conn.execute("UPDATE games SET home_score=9 WHERE game_id='100'")
        else:
            monkeypatch.setattr(forecast, "_now", lambda: NEXT)

    monkeypatch.setattr(forecast, "validate_served_features", change_inputs)
    with pytest.raises(ValueError, match="changed|reached kickoff"):
        review(db, capsys)
    assert capsys.readouterr().out == ""


def test_dry_run_never_creates_a_missing_database(tmp_path):
    import sqlite3
    missing = tmp_path / "missing.sqlite"
    with pytest.raises(sqlite3.OperationalError):
        forecast.run(["--games-only", "--db", str(missing)])
    assert not missing.exists()


def test_direct_publication_still_rejects_shortened_calendar(season):
    db, model = season
    db.drop_scheduled([r["game_id"] for r in db.iter_scheduled() if r["week"] == 18])
    with pytest.raises(ValueError, match="Incomplete regular season"):
        forecast._run(db, 2026, 1, games_only=False)
    model.fit.assert_not_called()


def test_verified_flex_updates_only_the_preview_for_that_event(season, capsys):
    db, _ = season
    when = NEXT + timedelta(hours=5)
    load(db, [fixture(0, 17, when)])
    report = review(db, capsys)
    assert report["candidates"][-1]["game_id"] == "1700"
    assert report["candidates"][-1]["date_utc"] == when.isoformat()
    assert report["candidates"][-1]["neutral_site"] is True
    assert db.earliest_predictions(2026)[0]["kickoff_utc"] == NEXT.isoformat()


def test_postseason_writer_and_replay_use_the_same_observed_inputs(season, monkeypatch, tmp_path):
    """Intercept the writer and simulator. Check the schema against synthetic warehouse rows."""
    from backend.scripts import build_playoff_scenarios as rebuild
    from backend.scripts.compare_forecasts import read_inputs

    db, _ = season
    started = datetime(2027, 1, 17, 11, tzinfo=timezone.utc)
    observed = started + timedelta(seconds=2)
    results = [GameRow(r["game_id"], "espn", "nfl", 2026, 2, r["week"],
                       (NEXT + timedelta(weeks=r["week"]-17)).isoformat(),
                       r["home_team_id"], r["away_team_id"], 10, 3,
                       extra={"fetched_at": started.isoformat()}) for r in db.iter_scheduled()]
    results.append(GameRow("wild", "espn", "nfl.playoffs", 2026, 3, 1,
                           "2027-01-16T23:00:00Z", 4, 5, 21, 17,
                           extra={"postseason_round": "wild-card", "fetched_at": started.isoformat()}))
    db.upsert_games(results)
    db.prune_played_from_scheduled()
    seeds = {"A": list(range(1, 8)), "B": list(range(17, 24))}
    monkeypatch.setattr(forecast, "_now", lambda: started)

    async def standings(*args):
        monkeypatch.setattr(forecast, "_now", lambda: observed)
        return seeds

    monkeypatch.setattr(forecast, "postseason_seeds", standings)
    result = SimpleNamespace(
        season=2026, generated_at=observed.isoformat(timespec="microseconds"), games_played=272,
        games_remaining=0, simulations=1, scenarios=[], teams=[],
        as_dict=lambda: dict(season=2026, games_played=272, games_remaining=0, projected_seeds=seeds),
    )
    mock_simulator = Mock()
    mock_simulator.return_value.run.return_value = result
    monkeypatch.setattr(forecast, "SeasonSimulator", mock_simulator)
    intercept = Mock()
    monkeypatch.setattr(forecast, "_publish", intercept)
    assert forecast._run(db, 2026, 1, games_only=False) == 0
    payload = intercept.call_args.args[3]
    game_file = json.loads(payload["game_forecasts.json"])
    assert mock_simulator.return_value.run.call_args.kwargs["generated_at"] == game_file["generated_at"]
    projection = json.loads(payload["season_projections.json"])
    assert projection["seeds_observed_at"] == game_file["generated_at"] == result.generated_at
    assert projection["postseason_results"][0]["game_id"] == "wild"
    evidence, _ = read_inputs(db.path, 2026)
    comparison = dict(season=2026, settled_games=273, games=evidence)
    (tmp_path / "forecast_comparison.json").write_text(json.dumps(comparison))
    archive = dict(regular_season_games=272, postseason_games=1, games=[
        dict(**r, postseason=r["game_id"] == "wild", neutral=False, date=r["actual_kickoff_utc"][:10],
             round="wild-card" if r["game_id"] == "wild" else None) for r in evidence
    ])
    teams = {t["abbreviation"]: t for t in db.franchises()}
    rebuild._validate_as_of(tmp_path, game_file, projection, archive, teams)
