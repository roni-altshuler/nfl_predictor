"""NFL fixture venue evidence, checked before storage and again before pricing."""

from sqlite3 import Row

from backend.services.espn.client import SEASON_TYPE_POSTSEASON, postseason_round


def require_fixture_venue(
    game_id: str, venue: object, neutral_site: object, round_slug: str | None,
) -> None:
    """Only the provider can designate a neutral site. Never infer it from a name."""
    if not isinstance(neutral_site, bool):
        raise ValueError(f"fixture {game_id}: explicit boolean neutralSite required")
    # Match placeholder spellings such as "T.B.D." without changing the
    # provider's original venue text or requiring a stadium allowlist.
    label = "".join(c for c in venue.casefold() if c.isalnum()) if isinstance(venue, str) else ""
    if label in {
        "", "tbd", "tba", "unknown", "null", "none", "na", "tobedetermined", "tobeannounced",
        "tbdvenue", "venuetbd", "unknownvenue", "venueunknown", "notavailable",
    }:
        raise ValueError(f"fixture {game_id}: named venue required")
    if round_slug == "super-bowl" and not neutral_site:
        raise ValueError(f"fixture {game_id}: Super Bowl must have a neutral site")


def check_stored_venue(row: Row) -> None:
    """Old scheduled rows defaulted to zero, even when no flag was supplied."""
    reported = row["reported_neutral_site"]
    if reported not in (0, 1) or reported != row["neutral_site"]:
        raise ValueError(f"fixture {row['game_id']}: missing or conflicting neutralSite evidence")
    round_slug = row["postseason_round"]
    if row["season_type"] == SEASON_TYPE_POSTSEASON and round_slug != postseason_round(row["week"]):
        raise ValueError(f"fixture {row['game_id']}: cannot verify venue for inconsistent playoff round")
    require_fixture_venue(row["game_id"], row["venue"], bool(reported), round_slug)
