"""Keep verified final box scores beside the season's official results."""
import asyncio
import json
from pathlib import Path

from backend.services.espn.client import ESPNClient, current_season

DATA = Path(__file__).resolve().parents[1] / "data"
STATS = (
    "totalYards", "netPassingYards", "rushingYards", "firstDowns", "yardsPerPlay",
    "thirdDownEff", "fourthDownEff", "redZoneAttempts", "turnovers",
    "totalPenaltiesYards", "sacksYardsLost", "possessionTime",
)


def identity(game):
    return {k: game[k] for k in ("game_id", "home", "away", "home_score", "away_score")}


def normalize(game, summary):
    """Reject mismatches. Keep missing periods or metrics absent."""
    try:
        header = summary["header"]
        event = header["competitions"][0]
        if str(header["id"]) != str(game["game_id"]) or event["status"]["type"]["completed"] is not True:
            return None
        review = identity(game)
        for side in ("home", "away"):
            team, = [c for c in event["competitors"] if c["homeAway"] == side]
            final = game[f"{side}_score"]
            if team["team"]["abbreviation"] != game[side] or str(team["score"]) != str(final):
                return None
            entry, = [t for t in summary["boxscore"]["teams"] if t["team"]["abbreviation"] == game[side]]
            stats = {}
            for row in entry["statistics"]:
                value = row.get("displayValue")
                if row["name"] in STATS and isinstance(value, str) and value.strip():
                    stats.setdefault(row["name"], value)
            review[side + "_stats"] = stats
            raw = [str(p.get("displayValue", "")) for p in team.get("linescores") or []]
            if len(raw) >= 4 and all(v.isdecimal() for v in raw) and sum(map(int, raw)) == final:
                review[side + "_periods"] = list(map(int, raw))
        if review["home_stats"] and review["away_stats"]:
            return review
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        return None
    return None


async def build(data=DATA, season=None):
    season = season or current_season()
    games = json.loads((data / f"history/season_{season}.json").read_text())["games"]
    out = data / "predictions/game_reviews.json"
    previous = json.loads(out.read_text()) if out.exists() else {}
    cached = previous.get("games", {}) if previous.get("season") == season else {}
    reviews = {}
    client = ESPNClient()
    limit = asyncio.Semaphore(4)

    async def collect(game):
        gid = str(game["game_id"])
        saved = cached.get(gid)
        if saved and identity(saved) == identity(game):
            reviews[gid] = saved
            if all(side + "_periods" in saved for side in ("home", "away")):
                return
        async with limit:
            review = normalize(game, await client.get_summary(gid, use_cache=False))
            if review:
                reviews[gid] = review

    # Scores and forecasts can still publish during a summary feed outage.
    # Retry missing summaries on the next daily run, newest games first.
    try:
        await asyncio.wait_for(asyncio.gather(*(collect(g) for g in reversed(games))), timeout=300)
    except TimeoutError:
        print("Box score time limit reached")
    finally:
        await client.close()
    print(f"Verified {len(reviews)} of {len(games)} final box scores")
    temp = out.with_suffix(".tmp")
    temp.write_text(json.dumps({"season": season, "games": reviews}, indent=2, sort_keys=True) + "\n")
    temp.replace(out)


if __name__ == "__main__":
    asyncio.run(build())
