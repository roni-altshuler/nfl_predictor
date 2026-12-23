"""Publish NFL exhibition schedules and finals separately from model inputs."""
import argparse
import asyncio
import json
from pathlib import Path

from backend.services.espn.client import ESPNClient, SEASON_TYPE_PRESEASON, current_season

OUT = Path(__file__).resolve().parents[1] / "data" / "history"


def parse(event, season, teams):
    try:
        if event["season"]["year"] != season or event["season"]["type"] != SEASON_TYPE_PRESEASON:
            return None
        game = event["competitions"][0]
        final = game["status"]["type"]["completed"] is True
        result = dict(game_id=str(event["id"]), date=event["date"][:10], kickoff=event["date"],
                      week=int(event["week"]["number"]), preseason=True, postseason=False,
                      neutral=bool(game.get("neutralSite")), round=None,
                      p_home=None, exp_margin=None, p_market=None)
        if not result["game_id"].isdigit() or result["week"] < 1:
            return None
        for side in ("home", "away"):
            team, = [t for t in game["competitors"] if t["homeAway"] == side]
            result[side] = teams[str(team["team"]["id"])]
            if final:
                if not str(team["score"]).isdigit():
                    return None
                result[side + "_score"] = int(team["score"])
        if result["home"] == result["away"]:
            return None
        if final:
            return result
        if game["status"]["type"]["state"] == "pre" and game["status"]["type"]["name"] == "STATUS_SCHEDULED":
            return result
    except (KeyError, ValueError, TypeError, IndexError):
        return None
    return None


async def publish(seasons, out=OUT):
    client = ESPNClient()
    try:
        teams = {str(team["id"]): team["abbreviation"] for team in await client.get_teams()}
        if len(teams) != 32:
            print("Missing franchise list, keeping prior preseason files")
            return
        for year in seasons:
            path = out / f"preseason_{year}.json"
            old = json.loads(path.read_text()) if path.exists() else {}
            rows = {game["game_id"]: game for game in old.get("games", [])}
            schedule = {}
            for week in range(1, 5 if year >= 2021 else 6):
                events = await client.get_week(year, week, season_type=SEASON_TYPE_PRESEASON)
                for event in events:
                    game = parse(event, year, teams)
                    if game is None:
                        continue
                    if "home_score" in game:
                        rows[game["game_id"]] = game
                    elif year == current_season():
                        schedule[game["game_id"]] = game
            if not rows and not schedule:
                continue
            payload = dict(season=year, competition="nfl.preseason",
                           games=sorted(rows.values(), key=lambda g: g["kickoff"]),
                           scheduled=sorted(schedule.values(), key=lambda g: g["kickoff"]))
            if old != payload:
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(payload, separators=(",", ":")) + "\n")
                tmp.replace(path)
            print(year, len(rows), "finals", len(schedule), "scheduled", flush=True)
    finally:
        await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    asyncio.run(publish(range(2002 if args.all else current_season(), current_season()+1)))
