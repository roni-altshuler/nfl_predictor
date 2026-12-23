from backend.scripts.build_game_reviews import normalize


def test_reviews_verify_both_finals_and_reject_incomplete_quarters():
    game = dict(game_id="1", home="BUF", away="SF", home_score=10, away_score=0)
    teams = [dict(abbreviation=t) for t in ("SF", "BUF")]
    box = [dict(team=t, statistics=[dict(name="turnovers", displayValue="0")]) for t in teams]
    sides = [dict(homeAway=side, score=str(game[side+"_score"]), team=t,
                  linescores=[dict(displayValue=str(v)) for v in periods])
             for t, side, periods in zip(teams, ("away", "home"), ([0]*4, [0, 3, 0, 0, 7]))]
    status = dict(completed=True)
    event = dict(status=dict(type=status), competitors=sides)
    summary = dict(header=dict(id="1", competitions=[event]), boxscore=dict(teams=box))
    result = normalize(game, summary)
    assert result["home_periods"] == [0, 3, 0, 0, 7]
    assert result["away_stats"] == {"turnovers": "0"}
    sides[0]["linescores"][0] = {}
    assert "away_periods" not in normalize(game, summary)
    assert not normalize(dict(game, home_score=9), summary)
    assert not normalize(dict(game, away="CHI"), summary)
    assert not normalize(dict(game, game_id="2"), summary)
    status["completed"] = False
    assert not normalize(game, summary)
    assert not normalize(game, None)


def test_rollover_keeps_bound_evidence_byte_for_byte(tmp_path):
    from backend.scripts.preserve_season import preserve

    source = tmp_path / "predictions"
    source.mkdir()
    for name in ["forecast_log.json", "forecast_comparison.json", "game_reviews.json"]:
        (source / name).write_bytes(b'{ "season": 2029 }\n')
    preserve(tmp_path, 2029)
    assert not (tmp_path / "history").exists()
    preserve(tmp_path, 2030)
    preserve(tmp_path, 2030)
    for file in source.iterdir():
        assert (tmp_path / "history/2029" / file.name).read_bytes() == file.read_bytes()


def test_preseason_stage_and_final_are_explicit():
    from backend.scripts.build_preseason import parse

    teams = {"2": "BUF", "1": "SF"}
    status = dict(completed=False, state="pre", name="STATUS_SCHEDULED")
    sides = [dict(team=dict(id="1"), homeAway="away", score="10"),
             dict(team=dict(id="2"), homeAway="home", score="7")]
    game = dict(status=dict(type=status), competitors=sides)
    event = dict(id="42", season=dict(year=2029, type=1), week=dict(number=2),
                 date="2029-08-13T00:00:00Z", competitions=[game])
    assert "home_score" not in parse(event, 2029, teams)
    status.update(state="in", name="STATUS_IN_PROGRESS")
    assert not parse(event, 2029, teams)
    status.update(completed=True, state="post", name="STATUS_FINAL")
    row = parse(event, 2029, teams)
    assert row["home_score"] == 7 and row["preseason"] and not row["postseason"]
    assert not parse(event, 2028, teams)
    assert not parse(dict(event, season=dict(year=2029, type=2)), 2029, teams)
    sides[0]["score"] = "-1"
    assert not parse(event, 2029, teams)


def test_rollover_waits_for_a_real_schedule_and_resumes_after_release():
    import asyncio
    from datetime import datetime
    from unittest.mock import AsyncMock
    from backend.scripts.schedule_ready import ready

    client = AsyncMock()
    client.get_week.return_value = []
    latest = {"season": 2028, "champion": "BUF"}
    assert asyncio.run(ready(latest, datetime(2029, 2, 24), client))
    client.get_week.assert_not_called()
    assert not asyncio.run(ready(latest, datetime(2029, 3, 1), client))
    client.get_week.return_value = [{"season": {"year": 2028, "type": 2}}]
    assert not asyncio.run(ready(latest, datetime(2029, 4, 10), client))
    client.get_week.return_value = [{"season": {"year": 2029, "type": 2}}]
    assert asyncio.run(ready(latest, datetime(2029, 5, 18), client))
