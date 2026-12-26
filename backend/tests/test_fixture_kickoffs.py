"""A fixture can be known even when its kickoff cannot be verified."""
from datetime import datetime, timedelta, timezone
import json

import pytest

from backend.services.data.espn_loader import ESPNLoader
from backend.services.data.kickoffs import eligible_kickoff, parse_kickoff
from backend.services.data.warehouse import Warehouse


CUTOFF = datetime(2026, 12, 25, 17, tzinfo=timezone.utc)
KICKOFF = datetime(2027, 1, 3, 18, tzinfo=timezone.utc)


@pytest.fixture
def store(tmp_path):
    warehouse = Warehouse(tmp_path / "fixtures.sqlite")
    warehouse.migrate()
    try:
        yield warehouse, ESPNLoader(warehouse)
    finally:
        warehouse.close()


def event(game_id="42"):
    return {
        "id": game_id,
        "_query": {"season": 2026, "season_type": 2, "week": 17},
        "date": "2027-01-03T13:00:00-05:00",
        "competitions": [{
            "id": game_id, "date": "2027-01-03T18:00Z", "timeValid": True,
            "neutralSite": False, "venue": {"fullName": "Example Stadium"},
            "status": {"type": {"name": "STATUS_SCHEDULED", "state": "pre", "completed": False}},
            "competitors": [
                {"homeAway": "away", "team": {"id": "100", "displayName": "Away"}},
                {"homeAway": "home", "team": {"id": "200", "displayName": "Home"}},
            ],
        }],
    }


def ingest(store, game):
    w, loader = store
    stats = loader.load_events([game], refresh_season=2026)
    assert stats["scheduled"] == 1 and stats["games"] == stats["skipped"] == 0
    # Freeze the test observation independently of the machine's clock.
    w.conn.execute("UPDATE scheduled_games SET fetched_at = ?", (CUTOFF.isoformat(),))
    row, = w.iter_scheduled()
    assert row["game_id"] == game["id"] and row["reported_neutral_site"] == 0
    return row


@pytest.mark.parametrize("value", [
    None, 0, True, {}, "", "TBD", "2027-01-03", "2027-01-03Z", "2027-01-03T18Z",
    "2027-01-03T18:00", "2027-01-03T18:00-00:00", "2027-01-03T18:00+00:60",
    "2027-01-03T24:00Z", "2027-02-29T12:00Z", "2027-01-03T18:00:00.0000009Z",
    "2027-01-03T18:00Z extra", "0001-01-01T00:00+01:00",
])
def test_no_date_or_offset_coercion(value):
    assert parse_kickoff(value) is None


def test_valid_utc_offset_and_calendar_time():
    assert parse_kickoff("2028-02-29T19:00:00.123456-05:00") == datetime(
        2028, 3, 1, 0, 0, 0, 123456, tzinfo=timezone.utc,
    )


@pytest.mark.parametrize("which", ["both", "event", "competition"])
def test_strict_future_timestamp_and_observation_boundary(store, which):
    game = event()
    if which == "event":
        del game["competitions"][0]["date"]
    if which == "competition":
        del game["date"]
    row = ingest(store, game)
    assert row["date_utc"] == KICKOFF.isoformat()
    assert eligible_kickoff(row, CUTOFF) == KICKOFF
    assert eligible_kickoff(row, KICKOFF - timedelta(microseconds=1)) == KICKOFF
    assert eligible_kickoff(row, KICKOFF) is None
    assert eligible_kickoff(row, KICKOFF + timedelta(seconds=1)) is None
    assert eligible_kickoff(row, CUTOFF - timedelta(seconds=1)) is None
    assert eligible_kickoff(row, CUTOFF.replace(tzinfo=None)) is None
    assert eligible_kickoff({**row, "fetched_at": None}, CUTOFF) is None


@pytest.mark.parametrize("value", [False, None, "true", "false", 1, 0, [], {}])
def test_actual_boolean_required_even_with_a_plausible_timestamp(store, value):
    game = event()
    game["timeValid"] = True
    game["competitions"][0]["timeValid"] = value
    row = ingest(store, game)
    assert row["date_utc"] == ""
    assert eligible_kickoff(row, CUTOFF) is None
    proof = json.loads(row["kickoff_evidence"])
    assert proof["competition"]["timeValid"] == value
    assert proof["event"]["date"] == game["date"]


@pytest.mark.parametrize("problem", [
    "missing timeValid", "event flag", "missing dates", "wrong calendar", "conflict",
    "date only", "naive event", "wrong competition id", "empty event",
    "in progress", "unknown status", "missing completion", "malformed completion",
    "missing state", "missing name", "event already started", "invalid status shape",
])
def test_unverified_refresh_retains_id_but_drops_previous_kickoff(store, problem):
    game = event()
    assert eligible_kickoff(ingest(store, game), CUTOFF) == KICKOFF
    comp = game["competitions"][0]
    kind = comp["status"]["type"]
    if problem == "missing timeValid":
        del comp["timeValid"]
        game["timeValid"] = True
    elif problem == "event flag":
        game["timeValid"] = False
    elif problem == "missing dates":
        del game["date"], comp["date"]
    elif problem == "wrong calendar":
        game["date"] = comp["date"] = "2027-02-30T18:00Z"
    elif problem == "conflict":
        game["date"] = "2027-01-03T18:01Z"
    elif problem == "date only":
        game["date"] = comp["date"] = "2027-01-03"
    elif problem == "naive event":
        game["date"] = "2027-01-03T18:00"
    elif problem == "wrong competition id":
        comp["id"] = "43"
    elif problem == "empty event":
        game["date"] = None
    elif problem == "in progress":
        kind.update(name="STATUS_IN_PROGRESS", state="in")
    elif problem == "unknown status":
        kind["name"] = "STATUS_DELAYED"
    elif problem == "missing completion":
        del kind["completed"]
    elif problem == "malformed completion":
        kind["completed"] = "false"
        for side in comp["competitors"]:
            side["score"] = "0"
    elif problem == "missing state":
        del kind["state"]
    elif problem == "missing name":
        del kind["name"]
    elif problem == "event already started":
        game["status"] = {"type": {**kind, "state": "in"}}
    elif problem == "invalid status shape":
        comp["status"] = "pre"
    row = ingest(store, game)
    assert row["date_utc"] == ""
    assert eligible_kickoff(row, CUTOFF) is None
    # Reinserting the old time alone cannot restore permission to publish.
    assert eligible_kickoff({**row, "date_utc": KICKOFF.isoformat()}, CUTOFF) is None


def test_week_18_placeholder_then_confirmed_flex(store):
    game = event()
    game["_query"]["week"] = 18
    comp = game["competitions"][0]
    game["date"] = comp["date"] = "2027-01-10T05:00Z"
    comp["timeValid"] = False
    row = ingest(store, game)
    assert row["date_utc"] == ""
    assert json.loads(row["kickoff_evidence"])["competition"]["date"] == comp["date"]
    comp["timeValid"] = True
    game["date"] = comp["date"] = "2027-01-10T18:00Z"
    assert eligible_kickoff(ingest(store, game), CUTOFF) == datetime(2027, 1, 10, 18, tzinfo=timezone.utc)


@pytest.mark.parametrize("key,value", [
    ("shortDetail", "1/10 - TBD"), ("detail", "Time to be determined"),
    ("description", "Kickoff T.B.A."), ("detail", "Delayed"),
    ("description", "Time not yet confirmed"),
])
def test_placeholder_status_overrides_positive_time_flag(store, key, value):
    game = event()
    game["competitions"][0]["status"]["type"][key] = value
    row = ingest(store, game)
    assert row["date_utc"] == "" and eligible_kickoff(row, CUTOFF) is None


@pytest.mark.parametrize("kind", [None, True, "STATUS_FINAL", ["completed"]])
def test_malformed_status_type_neither_scores_nor_qualifies(store, kind):
    game = event()
    comp = game["competitions"][0]
    comp["status"]["type"] = kind
    for side in comp["competitors"]:
        side["score"] = "0"
    row = ingest(store, game)
    assert row["date_utc"] == "" and eligible_kickoff(row, CUTOFF) is None


def test_postseason_chronology_preserves_subseconds_and_query_context(store):
    w, loader = store
    events = []
    for game_id, stamp in [
        ("1", "2027-01-17T13:00:00.000020-05:00"),
        ("2", "2027-01-17T18:00:00.000001Z"),
        ("3", "2027-01-17T18:00Z"),
    ]:
        game = event(game_id)
        game["_query"].update(season_type=3, week=1)
        comp = game["competitions"][0]
        game["date"] = comp["date"] = stamp
        comp["status"]["type"].update(description="Scheduled", shortDetail="1/17 - 1:00 PM EST")
        events.append(game)
    loader.load_events(events)
    w.conn.execute("UPDATE scheduled_games SET fetched_at = ?", (CUTOFF.isoformat(),))
    rows = list(w.iter_scheduled())
    assert [r["game_id"] for r in rows] == ["3", "2", "1"]
    assert all(r["season"] == 2026 and r["postseason_round"] == "wild-card" for r in rows)
    assert [eligible_kickoff(r, CUTOFF).microsecond for r in rows] == [0, 1, 20]


@pytest.mark.parametrize("stage,expected,other", [
    (2, "nfl", "nfl.playoffs"), (3, "nfl.playoffs", "nfl"),
])
def test_competition_must_match_both_proof_and_stage(store, stage, expected, other):
    game = event()
    game["_query"].update(season_type=stage, week=1)
    row = ingest(store, game)
    proof = json.loads(row["kickoff_evidence"])
    assert row["competition_id"] == proof["competition_id"] == expected
    assert eligible_kickoff(row, CUTOFF) == KICKOFF
    assert eligible_kickoff({**row, "competition_id": other}, CUTOFF) is None
    proof["competition_id"] = other
    corrupted = {**row, "kickoff_evidence": json.dumps(proof)}
    assert eligible_kickoff(corrupted, CUTOFF) is None
    assert eligible_kickoff({**corrupted, "competition_id": other}, CUTOFF) is None


def test_mismatched_fixture_or_legacy_evidence_never_qualifies(store):
    w, loader = store
    row = ingest(store, event())
    loader.load_events([event("43")])
    other = next(r for r in w.iter_scheduled() if r["game_id"] == "43")
    for evidence in [None, "", "not-json", "[]", "{}", other["kickoff_evidence"]]:
        assert eligible_kickoff({**row, "kickoff_evidence": evidence}, CUTOFF) is None
    for key in ["season", "season_type", "week", "home_team_id", "away_team_id"]:
        assert eligible_kickoff({**row, key: row[key] + 1}, CUTOFF) is None
    assert eligible_kickoff({**row, "date_utc": "2027-01-03T20:00Z"}, CUTOFF) is None
    assert eligible_kickoff({"date_utc": KICKOFF.isoformat()}, CUTOFF) is None


def test_no_date_does_not_bypass_playoff_venue_check(store):
    w, loader = store
    game = event()
    game["_query"].update(season_type=3, week=5)
    comp = game["competitions"][0]
    del game["date"], comp["date"]
    with pytest.raises(ValueError, match="Super Bowl"):
        loader.load_events([game])
    assert w.count("scheduled_games") == 0
    comp["neutralSite"] = True
    loader.load_events([game])
    row, = w.iter_scheduled()
    assert row["postseason_round"] == "super-bowl" and row["date_utc"] == ""
    assert eligible_kickoff(row, CUTOFF) is None


def test_v2_migration_cannot_infer_proof_from_a_legacy_date(store):
    w, _ = store
    ingest(store, event())
    with w.transaction() as conn:
        conn.execute("ALTER TABLE scheduled_games DROP COLUMN kickoff_evidence")
        conn.execute("ALTER TABLE scheduled_games DROP COLUMN reported_neutral_site")
        conn.execute("UPDATE schema_version SET version = 2")
    assert w.migrate() == w.migrate() == 3
    old, = w.iter_scheduled()
    assert old["date_utc"] == KICKOFF.isoformat() and old["kickoff_evidence"] is None
    assert eligible_kickoff(old, CUTOFF) is None
    assert eligible_kickoff(ingest(store, event()), CUTOFF) == KICKOFF
