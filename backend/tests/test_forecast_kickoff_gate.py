"""Offline entry-point and publication checks on a temporary SQLite store."""
from datetime import datetime, timedelta, timezone

import pytest

from backend.scripts import forecast_season as forecast
from backend.services.data.espn_loader import ESPNLoader
from backend.services.data.warehouse import Warehouse

CUTOFF = datetime(2026, 12, 25, 19, 25, tzinfo=timezone.utc)
KICKOFF = datetime(2027, 1, 1, 1, 15, tzinfo=timezone.utc)
PRIOR = b'{"preserve":"prior publication"}\n'


def scheduled(uid="401873156", *, week=17, neutral=False):
    return {
        "id": uid, "_query": {"season": 2026, "season_type": 2, "week": week},
        "competitions": [{
            "id": uid, "date": KICKOFF.isoformat(), "timeValid": True,
            "neutralSite": neutral, "venue": {"fullName": "Test Field"},
            "status": {"type": {"name": "STATUS_SCHEDULED", "state": "pre", "completed": False}},
            "competitors": [
                {"homeAway": "home", "team": {"id": "1", "displayName": "Cincinnati"}},
                {"homeAway": "away", "team": {"id": "2", "displayName": "Baltimore"}},
            ],
        }],
    }


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    db = Warehouse(tmp_path / "test.db")
    db.migrate()
    output = tmp_path / "predictions"
    output.mkdir()
    (output / "game_forecasts.json").write_bytes(PRIOR)
    monkeypatch.setattr(forecast, "OUT_DIR", output)
    monkeypatch.setattr(forecast, "get_warehouse", lambda: db)
    monkeypatch.setattr(forecast, "_now", lambda: CUTOFF)
    # A saved call stays in the database even if the scheduled time changes.
    db.record_predictions([dict(fixture_uid="401873156", generated_at="2026-08-16T10:00:00Z",
        model_version="original", season=2026, week=17, kickoff_utc=KICKOFF.isoformat(),
        home_team="CIN", away_team="BAL", p_home=.52, p_away=.47, p_tie=.01)])
    original = [dict(r) for r in db.conn.execute("SELECT * FROM prediction_snapshots")]
    yield db
    assert [dict(r) for r in db.conn.execute("SELECT * FROM prediction_snapshots")] == original
    assert [p.name for p in output.iterdir()] == ["game_forecasts.json"]
    assert (output / "game_forecasts.json").read_bytes() == PRIOR
    db.close()


def load(db, events):
    ESPNLoader(db).load_events(events, refresh_season=2026)
    db.conn.execute("UPDATE scheduled_games SET fetched_at=?", (CUTOFF.isoformat(),))
    db.conn.commit()


@pytest.mark.parametrize("problem", [
    "missing", "placeholder", "naive", "kickoff", "elapsed", "already live", "wrong event", "legacy",
])
def test_mixed_slate_holds_before_training_without_dropping_either_identity(
    scratch, problem, monkeypatch,
):
    other = scheduled("401873181", week=18)
    comp = other["competitions"][0]
    comp["competitors"] = [
        {"homeAway": "home", "team": {"id": "3", "displayName": "Buffalo"}},
        {"homeAway": "away", "team": {"id": "4", "displayName": "New York Jets"}},
    ]
    if problem == "missing":
        del comp["date"]
    if problem == "placeholder":
        comp.update(date="2027-01-10T05:00:00Z", timeValid=False)
        comp["status"]["type"]["shortDetail"] = "TBD"
    if problem == "naive":
        comp["date"] = "2027-01-10T05:00:00"
    if problem == "kickoff":
        comp["date"] = CUTOFF.isoformat()
    if problem == "elapsed":
        comp["date"] = (CUTOFF - timedelta(seconds=1)).isoformat()
    if problem == "already live":
        comp["status"]["type"].update(state="in", name="STATUS_IN_PROGRESS")
    if problem == "wrong event":
        comp["id"] = "401873156"
    load(scratch, [scheduled(), other])
    if problem == "legacy":
        scratch.conn.execute("UPDATE scheduled_games SET kickoff_evidence=NULL WHERE week=18")
    monkeypatch.setattr(scratch, "iter_games", lambda **kw: pytest.fail("read training data"))
    with pytest.raises(ValueError, match=r"kickoff.*401873181") as err:
        forecast.run(["--season", "2026"])
    assert "401873156" not in str(err.value)
    assert {r["game_id"] for r in scratch.iter_scheduled()} == {"401873156", "401873181"}


@pytest.mark.parametrize("neutral", [True, False])
def test_verified_week_17_eligible_for_pricing_only_before_kickoff(scratch, neutral):
    load(scratch, [scheduled(neutral=neutral)])
    row, = forecast._verified_schedule(scratch, 2026, KICKOFF - timedelta(microseconds=1))
    assert row["game_id"] == "401873156"
    assert bool(row["neutral_site"]) is neutral
    with pytest.raises(ValueError, match="401873156"):
        forecast._verified_schedule(scratch, 2026, KICKOFF)


@pytest.mark.parametrize("problem", ["kickoff", "moved", "deleted", "evidence lost", "conflict"])
def test_final_gate_does_not_let_simulation_or_staging_cross_kickoff(scratch, monkeypatch, problem):
    load(scratch, [scheduled()])
    slate = forecast._verified_schedule(scratch, 2026, CUTOFF)
    original, = scratch.earliest_predictions(2026)
    candidate = dict(original, generated_at=CUTOFF.isoformat(), p_home=.53, p_away=.46)
    if problem == "kickoff":
        monkeypatch.setattr(forecast, "_now", lambda: KICKOFF)
    if problem == "moved":
        moved = scheduled()
        moved["competitions"][0]["date"] = (KICKOFF + timedelta(hours=1)).isoformat()
        load(scratch, [moved])
    if problem == "deleted":
        scratch.conn.execute("DELETE FROM scheduled_games")
    if problem == "evidence lost":
        scratch.conn.execute("UPDATE scheduled_games SET kickoff_evidence=NULL")
    if problem == "conflict":
        candidate["generated_at"] = original["generated_at"]
    with pytest.raises(ValueError, match="kickoff|Schedule changed|immutable"):
        forecast._publish(scratch, 2026, slate, {"game_forecasts.json": b"changed"}, [candidate])


@pytest.mark.parametrize("neutral", [True, False])
def test_valid_pregame_append_is_idempotent_and_keeps_the_first_call(tmp_path, monkeypatch, neutral):
    db = Warehouse(tmp_path / "valid.db")
    db.migrate()
    try:
        load(db, [scheduled(neutral=neutral)])
        fixtures = forecast._verified_schedule(db, 2026, CUTOFF)
        prior = dict(fixture_uid="401873156", generated_at="2026-08-16T10:00:00Z",
                     model_version="test", season=2026, week=17, kickoff_utc=KICKOFF.isoformat(),
                     home_team="CIN", away_team="BAL", p_home=.5, p_away=.49, p_tie=.01)
        db.record_predictions([prior])
        first = dict(db.earliest_predictions(2026)[0])
        later = dict(prior, generated_at=CUTOFF.isoformat(), p_home=.52, p_away=.47)
        out = tmp_path / "predictions"
        monkeypatch.setattr(forecast, "OUT_DIR", out)
        monkeypatch.setattr(forecast, "_now", lambda: CUTOFF)
        for _ in range(2):
            forecast._publish(db, 2026, fixtures, {"test.json": b"[]"}, [later])
        assert (out / "test.json").read_bytes() == b"[]"
        assert db.count("prediction_snapshots") == 2
        assert dict(db.earliest_predictions(2026)[0]) == first
    finally:
        db.close()


@pytest.mark.parametrize("problem", ["clock crosses during final read", "clock crosses during swap", "second replacement fails"])
def test_failure_after_staging_rolls_back_both_disk_and_sqlite(scratch, monkeypatch, problem):
    load(scratch, [scheduled()])
    slate = forecast._verified_schedule(scratch, 2026, CUTOFF)
    prior, = scratch.earliest_predictions(2026)
    candidate = dict(prior, generated_at=CUTOFF.isoformat())
    if problem in ("second replacement fails", "clock crosses during swap"):
        replace = forecast.Path.replace

        def fail_second(source, target):
            if problem == "clock crosses during swap":
                monkeypatch.setattr(forecast, "_now", lambda: KICKOFF)
            elif source.name == "second.json":
                raise OSError("synthetic replace failure")
            return replace(source, target)

        monkeypatch.setattr(forecast.Path, "replace", fail_second)
    else:
        read = scratch.iter_scheduled

        def crosses(**filters):
            yield from read(**filters)
            monkeypatch.setattr(forecast, "_now", lambda: KICKOFF)

        monkeypatch.setattr(scratch, "iter_scheduled", crosses)
    with pytest.raises((OSError, ValueError), match="synthetic replace failure|Reached kickoff"):
        forecast._publish(scratch, 2026, slate, {
            "game_forecasts.json": b"new", "second.json": b"also new",
        }, [candidate])
