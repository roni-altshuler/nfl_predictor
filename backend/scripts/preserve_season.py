"""Archive the outgoing NFL publication, including the exact first-log bytes."""
import json
from pathlib import Path

from backend.services.espn.client import current_season

DATA = Path(__file__).resolve().parents[1] / "data"


def preserve(data, next_season):
    published = data / "predictions"
    first = published / "forecast_log.json"
    if not first.exists():
        return
    season = int(json.loads(first.read_bytes())["season"])
    if season >= next_season:
        return
    target = data / "history" / str(season)
    target.mkdir(parents=True, exist_ok=True)
    for name in ("forecast_log", "forecast_comparison", "game_reviews", "conference_race_current", "season_projections"):
        source = published / (name + ".json")
        if not source.exists():
            continue
        raw = source.read_bytes()
        if json.loads(raw)["season"] != season:
            raise ValueError(f"mixed seasons in {source}")
        archive = target / source.name
        if archive.exists() and archive.read_bytes() != raw:
            raise ValueError(f"refusing to overwrite {archive}")
        archive.write_bytes(raw)


if __name__ == "__main__":
    preserve(DATA, current_season())
