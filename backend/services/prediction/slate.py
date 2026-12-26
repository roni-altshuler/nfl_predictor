"""Select regular-season game previews without shortening a season simulation."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from sqlite3 import Row

from backend.services.data.kickoffs import eligible_kickoff, observed_fixture, parse_kickoff, pending_kickoff
from backend.services.data.venues import check_stored_venue
from backend.services.espn.client import (
    NFL_COMPETITION_ID, NFL_PLAYOFFS_COMPETITION_ID, SEASON_TYPE_POSTSEASON,
    SEASON_TYPE_REGULAR, expected_regular_games, postseason_round,
    regular_season_games, regular_season_weeks, season_bounds,
)


def check_results(rows: list[Row], season: int, cutoff: datetime) -> None:
    """Reject later observations, including an older kickoff learned too late."""
    for row in rows:
        start, end = season_bounds(row["season"])
        kickoff = parse_kickoff(row["date_utc"])
        observed = parse_kickoff(row["fetched_at"])
        post = row["season_type"] == SEASON_TYPE_POSTSEASON
        if (row["source"] != "espn" or row["season"] > season or kickoff is None or not start <= kickoff < end
                or observed is None or not kickoff < observed <= cutoff
                or row["home_team_id"] == row["away_team_id"]
                or (post and row["home_score"] == row["away_score"])
                or row["competition_id"] != (NFL_PLAYOFFS_COMPETITION_ID if post else NFL_COMPETITION_ID)
                or row["postseason_round"] != (postseason_round(row["week"]) if post else None)):
            raise ValueError(f"Result {row['game_id']} is inconsistent or unavailable at the forecast cutoff")


def preview_slate(schedule: list[Row], results: list[Row], teams: dict, season: int, cutoff: datetime):
    """Resolve rest dependencies before pricing. A later TBD week supplies no clock.

    A team with an unsettled or ambiguous predecessor cannot have its next
    rest interval measured. Block that game and its subsequent dependencies.
    Only a positively identified pregame TBD can be ordered by a later week.
    """
    played = [r for r in results if r["season"] == season]
    games = played + schedule
    if len(games) != expected_regular_games(season) or len(teams) != 32:
        raise ValueError("Incomplete regular-season coverage for game previews")
    seen, appearances, counts = set(), set(), Counter()
    for row in games:
        uid, week = row["game_id"], row["week"]
        if (row["season_type"] != SEASON_TYPE_REGULAR or row["season"] != season
                or row["competition_id"] != NFL_COMPETITION_ID or row["postseason_round"] is not None
                or not 1 <= week <= regular_season_weeks(season) or not uid or uid in seen):
            raise ValueError(f"Invalid or duplicate regular-season fixture {uid}")
        seen.add(uid)
        for team in (row["home_team_id"], row["away_team_id"]):
            if team not in teams or (team, week) in appearances:
                raise ValueError(f"Unknown or duplicate team in fixture {uid}")
            appearances.add((team, week))
            counts[team] += 1
    if any(counts[t] != regular_season_games(season) for t in teams):
        raise ValueError("Incomplete team schedule for game previews")

    timed, deferred = [], []
    blocked_from = {}

    def defer(row, reason, first_week):
        deferred.append(dict(game_id=row["game_id"], week=row["week"], reason=reason,
                             home_team_id=row["home_team_id"], away_team_id=row["away_team_id"]))
        for side in ("home_team_id", "away_team_id"):
            team = row[side]
            blocked_from[team] = min(first_week, blocked_from.get(team, first_week))

    for row in schedule:
        check_stored_venue(row)
        proof = observed_fixture(row, cutoff)
        if proof is None:
            raise ValueError(f"Unverified schedule identity or observation for {row['game_id']}")
        kickoff = eligible_kickoff(row, cutoff)
        if kickoff is not None:
            timed.append((kickoff, row))
            continue
        # An elapsed or in-play row cannot be treated as a future bye.
        if row["date_utc"] == "" and pending_kickoff(*proof):
            defer(row, "Kickoff TBD", row["week"])
        else:
            defer(row, "Kickoff unverified or elapsed", 0)

    ready = []
    last = {}
    for kickoff, row in sorted(timed, key=lambda pair: (pair[0], pair[1]["game_id"])):
        sides = (row["home_team_id"], row["away_team_id"])
        if any(last.get(t) == kickoff for t in sides):
            raise ValueError(f"Simultaneous games for one team at {row['game_id']}")
        for team in sides:
            last[team] = kickoff
        if any(t in blocked_from and blocked_from[t] <= row["week"] for t in sides):
            defer(row, "Unresolved prior rest interval", 0)
        else:
            ready.append(row)
    return ready, deferred
