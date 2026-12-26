"""Verify ESPN scheduled kickoff evidence without inferring a time from a date."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from sqlite3 import Row

from backend.services.espn.client import (
    NFL_COMPETITION_ID,
    NFL_PLAYOFFS_COMPETITION_ID,
    SEASON_TYPE_POSTSEASON,
    SEASON_TYPE_REGULAR,
    season_bounds,
)


# fromisoformat also accepts dates, local times, arbitrary separators and
# offsets with overflowing minutes. None of those establishes an instant.
_INSTANT = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)
_UNCONFIRMED = re.compile(
    r"\b(?:t[\s.]*b[\s.]*[dac]|to\s+be\s+(?:determined|announced|confirmed)|"
    r"not\s+(?:yet\s+)?(?:determined|announced|confirmed|scheduled)|"
    r"unknown)\b",
    re.IGNORECASE,
)
_NOT_SCHEDULED = re.compile(
    r"\b(?:delayed|postponed|cancelled|canceled|suspended|in\s+progress|halftime|final)\b",
    re.IGNORECASE,
)
_COMPETITIONS = {
    SEASON_TYPE_REGULAR: NFL_COMPETITION_ID,
    SEASON_TYPE_POSTSEASON: NFL_PLAYOFFS_COMPETITION_ID,
}
_IDENTITY = ("game_id", "competition_id", "season", "season_type", "week", "home_team_id", "away_team_id")


def parse_kickoff(value: object) -> datetime | None:
    """Accept a complete calendar date, explicit time and known UTC offset."""
    if not isinstance(value, str) or not _INSTANT.fullmatch(value) or value.endswith("-00:00"):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def _scheduled(status: object, *, allow_tbd: bool = False) -> bool:
    kind = status.get("type") if isinstance(status, dict) else None
    if not isinstance(kind, dict) or kind.get("name") != "STATUS_SCHEDULED":
        return False
    if kind.get("state") != "pre" or kind.get("completed") is not False:
        return False
    for key in ("shortDetail", "detail", "description"):
        label = kind.get(key, "")
        if not isinstance(label, str) or _NOT_SCHEDULED.search(label):
            return False
        if not allow_tbd and _UNCONFIRMED.search(label):
            return False
    return True


def pending_kickoff(event: dict, competition: dict) -> bool:
    """Only distinguish a pregame TBD from an ambiguous or live event."""
    return (_scheduled(competition.get("status"), allow_tbd=True)
            and ("status" not in event or _scheduled(event["status"], allow_tbd=True))
            and (competition.get("timeValid") is False or
                 all(source.get("date") in (None, "") for source in (event, competition))))


def provider_kickoff(event: dict, competition: dict) -> datetime | None:
    """Require a positive competition flag and no contradictory provider evidence."""
    if competition.get("timeValid") is not True or not _scheduled(competition.get("status")):
        return None
    if "status" in event and not _scheduled(event["status"]):
        return None
    if "timeValid" in event and event["timeValid"] is not True:
        return None
    if "id" in competition and str(competition["id"]) != str(event.get("id")):
        return None
    dates = [parse_kickoff(source["date"]) for source in (event, competition) if "date" in source]
    if not dates or None in dates or len(set(dates)) != 1:
        return None
    return dates[0]


def kickoff_evidence(
    event: dict, competition: dict, *, season: int, season_type: int, week: int,
    home_team_id: int, away_team_id: int,
) -> str:
    """Keep original JSON types, including missing versus explicitly invalid fields.

    The query's season, stage and week are authoritative. Team IDs are the
    resolved warehouse identities, in order, rather than the provider's order.
    """
    def fields(source: dict) -> dict:
        return {k: source[k] for k in ("id", "date", "timeValid", "status") if k in source}

    return json.dumps({
        "game_id": str(event["id"]), "season": season, "season_type": season_type,
        "competition_id": _COMPETITIONS[season_type],
        "week": week, "home_team_id": home_team_id, "away_team_id": away_team_id,
        "event": fields(event), "competition": fields(competition),
    }, separators=(",", ":"))


def observed_fixture(row: Row | dict, cutoff: datetime) -> tuple[dict, dict] | None:
    """Bind the source observation to this exact row even if the time is TBD."""
    if not isinstance(cutoff, datetime) or cutoff.utcoffset() is None:
        return None
    try:
        if row["source"] != "espn" or row["competition_id"] != _COMPETITIONS[row["season_type"]]:
            return None
        proof = json.loads(row["kickoff_evidence"])
        if any(type(proof[k]) is not type(row[k]) or proof[k] != row[k] for k in _IDENTITY):
            return None
        event, competition = proof["event"], proof["competition"]
        if not isinstance(event, dict) or not isinstance(competition, dict):
            return None
        if str(event["id"]) != row["game_id"] or str(competition.get("id", event["id"])) != row["game_id"]:
            return None
        fetched = parse_kickoff(row["fetched_at"])
    except (IndexError, KeyError, TypeError, ValueError):
        # Legacy, malformed or incomplete evidence cannot authorize a new call.
        return None
    if fetched is None or fetched > cutoff:
        return None
    return event, competition


def eligible_kickoff(row: Row | dict, cutoff: datetime) -> datetime | None:
    """Only a matching, observed pregame fixture strictly after the cutoff qualifies."""
    proof = observed_fixture(row, cutoff)
    if proof is None or "date_utc" not in row.keys():
        return None
    kickoff = provider_kickoff(*proof)
    if kickoff is None or kickoff != parse_kickoff(row["date_utc"]) or kickoff <= cutoff:
        return None
    try:
        start, end = season_bounds(row["season"])
    except (OverflowError, TypeError, ValueError):
        return None
    if not start <= kickoff < end:
        return None
    return kickoff
