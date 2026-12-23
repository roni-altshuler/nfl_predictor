"""FBS archive contracts, forecast chronology and postseason paths."""
from datetime import datetime, timezone
import json

import pytest

from backend.scripts.build_college import OUT, replay
from backend.services.prediction.college import CollegeModel, bracket


def test_published_archive():
    years = json.loads((OUT / "index.json").read_bytes())
    assert years == list(range(max(years), 2001, -1))
    ids = set()
    for year in years:
        data = json.loads((OUT / f"{year}.json").read_bytes())
        games = data["games"]
        assert data["season"] == year
        assert len(games) >= 500
        assert sum(bool(t["conference"]) for t in data["teams"].values()) >= 100
        assert [g["date"] for g in games] == sorted(g["date"] for g in games)
        if year != years[0]:
            assert all("score" in g for g in games)
            assert sum(g["stage"] == "National title" for g in games) == 1
            assert sum(g["stage"] == "Playoff" for g in games) == (
                0 if year < 2014 else 2 if year < 2024 else 10 if year < 2027 else 22)
        identities = set()
        for g in games:
            assert g["id"] not in ids
            ids.add(g["id"])
            participants = frozenset((g["away"], g["home"]))
            assert len(participants) == 2 and participants.issubset(data["teams"])
            identity = g["date"][:10], participants
            assert identity not in identities
            identities.add(identity)
            if "quarters" in g:
                assert list(map(sum, g["quarters"])) == g["score"]
            if "first" in g:
                assert datetime.fromisoformat(g["first"]["at"]) < datetime.fromisoformat(g["date"])
            for key in ("first", "prediction"):
                if key in g:
                    assert 0 < g[key]["p"] < 1
            if "score" in g and year > 2002:
                assert "prediction" in g
        if data["bracket"]:
            check_paths(data["bracket"]["field"])


def trained():
    model = CollegeModel()
    model.start_season()
    for i in range(12):
        model.settle({"home": "1", "away": "2", "score": [14, 17 + i], "neutral": False})
    return model


def test_replay_does_not_leak_outcomes_or_replace_a_saved_call():
    game = {"home": "1", "away": "2", "date": "2026-10-04T20:00Z", "id": "123", "neutral": True}
    early = datetime(2026, 9, 1, tzinfo=timezone.utc)
    after = datetime(2026, 10, 5, tzinfo=timezone.utc)
    fixture = game.copy()
    replay(trained(), [fixture], {}, early)
    snapshot = fixture["first"]
    later = game.copy()
    replay(trained(), [later], {}, after)
    assert "first" not in later and "prediction" not in later
    for score in ([21, 7], [7, 21]):
        final = {**game, "score": score}
        replay(trained(), [final], {"123": fixture}, after)
        assert final["prediction"] == fixture["prediction"]
        assert final["first"] == snapshot
    for prior in ({**fixture, "away": "3"}, {**fixture, "first": {**snapshot, "at": game["date"]}}):
        final = {**game, "score": [3, 14]}
        replay(trained(), [final], {"123": prior}, after)
        assert "first" not in final


def check_paths(field):
    remaining = [8, 4, 2, 1] if len(field) == 12 else [16, 8, 4, 2, 1]
    assert len(field) in (12, 24)
    for row in field:
        assert len(row["path"]) == len(remaining)
        assert row["path"] == sorted(row["path"], reverse=True)
    for i, count in enumerate(remaining):
        assert sum(row["path"][i] for row in field) == pytest.approx(count, abs=.00002)


@pytest.mark.parametrize("year, size, host, visitor", [(2026, 12, 8, 9), (2027, 24, 16, 17)])
def test_seeded_bracket_and_upset(year, size, host, visitor):
    model = trained()
    model.start_season()
    teams = {str(i): {"rating": 1700-i, "conference": "SEC"} for i in range(1, size+3)}
    projected = bracket(model, year, teams, [], {})
    assert projected["provisional"]
    check_paths(projected["field"])
    game = {"stage": "Playoff", "home": str(host), "away": str(visitor),
            "score": [21, 17], "neutral": False}
    assert bracket(model, year, teams, [game], {1: "1"}) is None
    seeds = {i: str(i) for i in range(1, size+1)}
    played = bracket(model, year, teams, [game], seeds)
    assert not played["provisional"]
    check_paths(played["field"])
    paths = {t["seed"]: t["path"] for t in played["field"]}
    assert paths[visitor][0] == paths[1][0] == 1
    assert not any(paths[host])
    assert 0 < played["chance"] < 1
    assert bracket(model, year, teams, [{**game, "stage": "National title"}], seeds) is None
