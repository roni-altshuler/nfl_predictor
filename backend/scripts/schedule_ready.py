"""Keep the last settled season visible until the next schedule is released."""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from backend.services.espn.client import ESPNClient, SEASON_TYPE_REGULAR, current_season


async def ready(latest, today, client):
    season = current_season(today)
    if season <= latest["season"] or today.month >= 8:
        return True
    if latest["season"] != season - 1 or not latest.get("champion"):
        raise ValueError("Missing final season before rollover")
    # An empty scoreboard is expected before schedule release. A failed
    # request is different and must still surface as a failed job.
    events = await client.get_week(season, 1, season_type=SEASON_TYPE_REGULAR,
                                   use_cache=False, require_response=True)
    return any(event.get("season", {}).get("year") == season and
               event["season"].get("type") == SEASON_TYPE_REGULAR for event in events)


async def main():
    path = Path(__file__).resolve().parents[1] / "data/history/seasons.json"
    latest = json.loads(path.read_text())["seasons"][0]
    client = ESPNClient()
    try:
        active = await ready(latest, datetime.now(timezone.utc), client)
        print("active=true" if active else "active=false")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
