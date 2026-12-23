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
