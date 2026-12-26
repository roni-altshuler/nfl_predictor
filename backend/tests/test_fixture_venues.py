"""Only verified scheduled NFL venues can feed the next publication."""

from unittest.mock import AsyncMock

import pytest

from backend.scripts import build_warehouse, forecast_season, validate_warehouse_integrity as integrity
from backend.services.data.espn_loader import ESPNLoader
from backend.services.data.venues import check_stored_venue
from backend.services.data.warehouse import Warehouse


@pytest.fixture
def store(tmp_path):
    warehouse = Warehouse(tmp_path / "scratch.sqlite")
    warehouse.migrate()
    try:
        yield warehouse, ESPNLoader(warehouse)
    finally:
        warehouse.close()


def event(*, game_id="42", season_type=2, week=17, neutral=False):
    return {
        "id": game_id,
        "_query": {"season": 2026, "season_type": season_type, "week": week},
        "competitions": [{
            "date": "2027-01-03T18:00Z",
            "neutralSite": neutral,
            "venue": {"fullName": "Example Stadium"},
            "status": {"type": {"name": "STATUS_SCHEDULED"}},
            "competitors": [
                {"homeAway": "home", "team": {"id": "1", "displayName": "Home"}},
                {"homeAway": "away", "team": {"id": "2", "displayName": "Away"}},
            ],
        }],
    }


@pytest.mark.parametrize("season_type,week,neutral", [
    (2, 17, False), (2, 8, True), (3, 1, False), (3, 2, True), (3, 5, True),
])
def test_explicit_designation_survives_warehouse(store, season_type, week, neutral):
    w, loader = store
    loader.load_events([event(season_type=season_type, week=week, neutral=neutral)])
    row, = w.iter_scheduled()
    assert row["neutral_site"] == row["reported_neutral_site"] == int(neutral)
    assert row["venue"] == "Example Stadium"
    check_stored_venue(row)
    report = integrity.Report()
    integrity.check_schedule_sanity(w, report)
    assert not report.failures


@pytest.mark.parametrize("value", [None, 0, 1, "true", "false", "", {}, []])
def test_no_truthiness_coercion_or_partial_fixture_batch(store, value):
    w, loader = store
    with pytest.raises(ValueError, match="42.*boolean neutralSite"):
        loader.load_events([event(game_id="41"), event(neutral=value)])
    assert w.count("scheduled_games") == 0


@pytest.mark.parametrize("venue", [
    None, "Stadium", [], {}, {"fullName": None}, {"fullName": 1},
    {"fullName": "  "}, {"fullName": "  tBd "}, {"fullName": "To be determined"},
    {"fullName": "—"}, {"fullName": "T.B.D."}, {"fullName": "Venue TBD"},
    {"fullName": "Unknown Venue"}, {"fullName": "null"},
])
def test_neutral_does_not_substitute_for_a_named_venue(store, venue):
    w, loader = store
    game = event(season_type=3, week=5, neutral=True)
    game["competitions"][0]["venue"] = venue
    with pytest.raises(ValueError, match="42.*named venue"):
        loader.load_events([game])
    assert not w.count("scheduled_games")


def test_super_bowl_cannot_be_priced_with_home_advantage(store):
    _, loader = store
    with pytest.raises(ValueError, match="Super Bowl"):
        loader.parse_event(event(season_type=3, week=5, neutral=False))


def test_undrawn_slots_and_exhibitions_do_not_require_a_venue(store):
    w, loader = store
    game = event(season_type=3, week=1)
    comp = game["competitions"][0]
    del comp["venue"], comp["neutralSite"]
    comp["competitors"][1]["team"]["displayName"] = "TBD"
    assert loader.load_events([game])["skipped"] == 1
    loader.franchise_ids = {"1"}
    comp["competitors"][1]["team"]["displayName"] = "All Stars"
    assert loader.load_events([game])["skipped"] == 1
    assert not w.count("scheduled_games")


@pytest.mark.asyncio
@pytest.mark.parametrize("problem", ["omitted", "no flag", "postponed", "unresolved"])
async def test_full_refresh_cannot_reuse_a_restored_fixture(store, problem):
    w, loader = store
    game = event(season_type=3, week=1)
    loader.load_events([game])
    before = dict(next(w.iter_scheduled()))
    comp = game["competitions"][0]
    if problem == "no flag":
        del comp["neutralSite"]
    elif problem == "postponed":
        comp["status"]["type"]["name"] = "STATUS_POSTPONED"
    elif problem == "unresolved":
        comp["competitors"][1]["team"]["displayName"] = "TBD"
    client = AsyncMock()
    client.get_season_events.return_value = [] if problem == "omitted" else [game]
    with pytest.raises(ValueError, match="fixture 42"):
        await build_warehouse.ingest_season(client, loader, w, 2026, include_preseason=False)
    assert dict(next(w.iter_scheduled())) == before
    assert not w.count("prediction_snapshots")


def test_final_prunes_old_fixture_and_preseason_stays_separate(store):
    w, loader = store
    game = event()
    loader.load_events([game])
    comp = game["competitions"][0]
    comp["status"]["type"]["name"] = "STATUS_FINAL"
    for side, score in zip(comp["competitors"], ("24", "21")):
        side["score"] = score
    del comp["neutralSite"], comp["venue"]
    preseason = event(game_id="43", season_type=1, week=1, neutral=None)
    del preseason["competitions"][0]["venue"]
    stats = loader.load_events([game, preseason], refresh_season=2026)
    assert stats["pruned"] == 1 and stats["games"] == 1
    assert next(w.iter_scheduled())["season_type"] == 1
    report = integrity.Report()
    integrity.check_schedule_sanity(w, report)
    assert not report.failures


@pytest.mark.parametrize("change", [
    "reported_neutral_site = NULL", "neutral_site = 0",
    "neutral_site = 0, reported_neutral_site = 0",
    "venue = 'TBD'", "postseason_round = 'wild-card'",
])
def test_integrity_and_direct_forecast_stop_before_fit_or_writes(
    store, change, tmp_path, monkeypatch,
):
    w, loader = store
    loader.load_events([event(season_type=3, week=5, neutral=True)])
    w.conn.execute("UPDATE scheduled_games SET " + change)
    report = integrity.Report()
    integrity.check_schedule_sanity(w, report)
    assert len(report.failures) == 1 and "42" in report.failures[0]
    monkeypatch.setattr(forecast_season, "get_warehouse", lambda: w)
    monkeypatch.setattr(forecast_season, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(w, "iter_games", lambda **kwargs: pytest.fail("read training data"))
    with pytest.raises(ValueError, match="fixture 42"):
        forecast_season.run(["--season", "2026"])
    assert not (tmp_path / "out").exists()
    assert not w.count("prediction_snapshots")


def test_v2_upgrade_does_not_promote_a_default_zero_or_change_saved_calls(store):
    w, loader = store
    loader.load_events([event()])
    w.record_predictions([dict(
        fixture_uid="42", generated_at="2026-12-01T10:00:00Z", model_version="test",
        season=2026, week=17, kickoff_utc="2027-01-03T18:00:00Z", home_team="H",
        away_team="A", p_home=.6, p_away=.39, p_tie=.01,
    )])
    saved = dict(w.earliest_predictions(2026)[0])
    # Recreate the old table shape on this test's private temporary database.
    with w.transaction() as conn:
        conn.execute("ALTER TABLE scheduled_games DROP COLUMN reported_neutral_site")
        conn.execute("UPDATE schema_version SET version = 2")
    assert w.migrate() == w.migrate() == 3
    row = next(w.iter_scheduled())
    assert row["reported_neutral_site"] is None and row["neutral_site"] == 0
    with pytest.raises(ValueError, match="neutralSite evidence"):
        check_stored_venue(row)
    loader.load_events([event()], refresh_season=2026)
    check_stored_venue(next(w.iter_scheduled()))
    assert dict(w.earliest_predictions(2026)[0]) == saved
