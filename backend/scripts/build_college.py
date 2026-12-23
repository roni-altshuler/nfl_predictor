"""Publish FBS seasons from ESPN, preserving the first call before each kickoff."""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path

from backend.services.espn.client import ESPNClient, ESPN_LEAGUE_IDS, current_season
from backend.services.prediction.college import CollegeModel, bracket

OUT = Path(__file__).resolve().parents[1] / "data" / "college"
BOARD = f"{ESPNClient.HOST}/apis/site/v2/sports/{ESPN_LEAGUE_IDS['college']}/scoreboard"
CONFERENCES = {"151": "American", "1": "ACC", "4": "Big 12", "5": "Big Ten", "12": "C-USA",
               "18": "Independents", "15": "MAC", "17": "Mountain West", "9": "Pac-12",
               "8": "SEC", "37": "Sun Belt", "10": "Big East", "16": "WAC"}
# Before a separate BCS title game, the championship rotated among bowls.
EARLY_BCS = {"230032390", "240040099", "250040030", "260040030"}


async def download(client, year, cache=None):
    async def board(kind, week):
        path = cache / f"{year}-{kind}-{week}.gz" if cache else None
        if path and path.exists():
            data = json.loads(gzip.decompress(path.read_bytes()))
        else:
            data = await client._request(BOARD, params={
                "groups": 80, "dates": year, "seasontype": kind, "week": week, "limit": 500,
            })
        if not data or not isinstance(data.get("events"), list) or len(data["events"]) >= 500:
            raise ValueError(f"Invalid college scoreboard {year}/{kind}/{week}")
        data["events"] = [e for e in data["events"] if e]
        for event in data["events"]:
            if event["season"]["year"] != year or event["season"]["type"] != kind:
                raise ValueError("Unexpected season on college scoreboard")
        return data

    first = await board(2, 1)
    calendar = first["leagues"][0]["calendar"]
    weeks = next(([int(e["value"]) for e in p["entries"]] for p in calendar if p["value"] == "2"), [])
    if not weeks and not first["events"]:
        return []
    if len(weeks) < 12:
        raise ValueError(f"Incomplete calendar for {year}")
    events = []
    for week in weeks:
        events.extend((first if week == 1 else await board(2, week))["events"])
    events.extend((await board(3, 1))["events"])
    return events


async def affiliations(client, year, cache):
    path = cache / f"s{year}.json" if cache else None
    data = json.loads(path.read_bytes()) if path and path.exists() else await client._request(
        f"{client.HOST}/apis/v2/sports/{ESPN_LEAGUE_IDS['college']}/standings",
        params={"season": year, "group": 80})
    mapping = {}
    for conference in (data or {}).get("children", []):
        name = CONFERENCES.get(conference["id"], conference["shortName"])
        if year < 2011 and name == "Pac-12":
            name = "Pac-10"
        for division in conference.get("children") or [conference]:
            standings = division.get("standings", {})
            if standings.get("season") == year:
                for entry in standings["entries"]:
                    mapping[entry["team"]["id"]] = name
    if year < current_season() and len(mapping) < 100:
        raise ValueError(f"Missing historical conference affiliations for {year}")
    return mapping


# These championships have no label in the weekly feed.
EARLY_TITLES = {"223410276": "MAC", "223410008": "SEC", "223410038": "Big 12",
                "243390038": "Big 12"}


def supplement(year, teams, games):
    """Reconcile missing events with school game books, never invent provider IDs."""
    # https://hawaiiathletics.com/sports/football/schedule/2006
    if year == 2006:
        for week, day, away, score in [(3, "09-17", "2439", [13, 42]), (5, "10-01", "2197", [9, 44]),
                                      (6, "10-08", "2440", [34, 41]), (9, "10-29", "70", [10, 68])]:
            games.append({"id": f"hawaii-2006-{week}", "date": f"2006-{day}T04:05Z",
                          "home": "62", "away": away, "week": week, "stage": "Regular season",
                          "score": score, "neutral": False, "source": "Hawai‘i Athletics"})
    # https://emueagles.com/news/2014/8/30/FB_0830140045 and ESPN event 400548095
    if year == 2014 and not any(g["id"] == "400548095" for g in games):
        teams["2415"] = {"name": "Morgan State", "code": "MORG", "conference": None}
        games.append({"id": "400548095", "date": "2014-08-30T22:00Z", "week": 1,
                      "home": "2199", "away": "2415", "stage": "Regular season", "score": [28, 31],
                      "quarters": [[7, 14, 7, 0], [14, 7, 7, 3]], "neutral": False})


def stage(event, headline):
    text = headline.lower()
    if event["season"]["type"] == 2:
        return "Conference title" if "championship" in text else "Regular season"
    if event["id"] in EARLY_BCS or "national championship" in text:
        return "National title"
    if any(term in text for term in ("semifinal", "semi-final", "college football playoff", "cfp ")):
        return "Playoff"
    return "Bowls"


def parse(events, year):
    teams, games, seeds = {}, {}, {}
    for event in events:
        comp = event["competitions"][0]
        status = comp["status"]["type"]
        if status["name"] in {"STATUS_CANCELED", "STATUS_POSTPONED"}:
            continue
        headline = (comp.get("notes") or [{}])[0].get("headline", "")
        if event["id"] in EARLY_TITLES:
            headline = EARLY_TITLES[event["id"]] + " Championship"
        phase = stage(event, headline)
        sides = {t["homeAway"]: t for t in comp["competitors"]}
        keys = []
        for side in ("away", "home"):
            t = sides.get(side, {})
            school = t.get("team", {})
            key = str(school.get("id", ""))
            if not key.isdigit() or int(key) < 1 or school.get("abbreviation") == "TBD":
                continue
            conf = CONFERENCES.get(str(school.get("conferenceId")))
            if year < 2013 and conf == "American":
                conf = "C-USA"
            if year < 2011 and conf == "Pac-12":
                conf = "Pac-10"
            teams[key] = {"name": school.get("location") or school["shortDisplayName"],
                          "code": school["abbreviation"], "conference": conf}
            keys.append(key)
            rank = t.get("curatedRank", {}).get("current", 99)
            if phase in ("Playoff", "National title") and 1 <= rank <= (24 if year >= 2027 else 12):
                seeds[rank] = key
        if len(set(keys)) < 2:
            continue
        game = {"id": event["id"], "date": event["date"], "stage": phase,
                "week": event["week"]["number"], "away": keys[0], "home": keys[1],
                "neutral": bool(comp.get("neutralSite"))}
        if headline:
            game["name"] = headline
        if status["completed"]:
            values = [sides[k] for k in ("away", "home")]
            scores = [int(t["score"]) for t in values]
            if min(scores) < 0 or scores[0] == scores[1]:
                raise ValueError(f"Invalid final {event['id']}")
            game["score"] = scores
            periods = [[period.get("value") for period in t.get("linescores", [])] for t in values]
            if len(periods[0]) == len(periods[1]) and len(periods[0]) >= 4 and all(
                    all(isinstance(x, (float, int)) and x >= 0 for x in row) and sum(row) == total
                    for row, total in zip(periods, scores)):
                game["quarters"] = [list(map(int, row)) for row in periods]
        elif status["name"] != "STATUS_SCHEDULED":
            game["pending"] = True
        games[event["id"]] = game
    # ESPN sometimes assigns a second event ID and even flips the designated
    # home side. Deduplicate before either school receives an Elo update.
    unique = {}
    rows = list(games.values())
    supplement(year, teams, rows)
    for game in sorted(rows, key=lambda g: (g["date"], g["id"])):
        identity = (game["date"][:10], frozenset((game["home"], game["away"])))
        previous = unique.get(identity)
        if previous and "score" in previous:
            if "score" in game and dict(zip((game["away"], game["home"]), game["score"])) != dict(
                    zip((previous["away"], previous["home"]), previous["score"])):
                raise ValueError("Conflicting duplicate results")
            continue
        unique[identity] = game
    return teams, list(unique.values()), seeds


def replay(model, games, previous, now):
    model.start_season()
    for game in games:
        prior = previous.get(game["id"], {})
        kickoff = datetime.fromisoformat(game["date"])
        first = prior.get("first")
        if (first and all(prior[s] == game[s] for s in ("away", "home"))
                and datetime.fromisoformat(first["at"]) < kickoff):
            game["first"] = first
        final = "score" in game
        if final or (kickoff > now and not game.get("pending")):
            call = model.predict(game["home"], game["away"], game["neutral"])
            if call:
                game["prediction"] = call
                if not final and "first" not in game:
                    game["first"] = {**call, "at": now.isoformat(timespec="seconds")}
        if final:
            model.settle(game)


def publish(model, year, events, old, now, conferences):
    teams, games, seeds = parse(events, year)
    previous = {g["id"]: g for g in old.get("games", [])}
    finals = {g["id"] for g in games if "score" in g}
    if any("score" in g and key not in finals for key, g in previous.items()):
        raise ValueError("Would lose published college results")
    if year < current_season() and any("score" not in g for g in games):
        raise ValueError(f"Historical schedule includes unfinished games in {year}")
    if len(games) < 500 or len(games) < .95 * len(previous):
        raise ValueError(f"Short college schedule for {year}")
    replay(model, games, previous, now)
    appearances = Counter(team for g in games for team in (g["away"], g["home"]))
    for key, team in teams.items():
        team["rating"] = round(model.elo[key])
        if key in conferences:
            team["conference"] = conferences[key]
        elif appearances[key] < 5 or (year >= 2013 and team["conference"] == "WAC"):
            team["conference"] = None
    return {"season": year, "generated_at": now.isoformat(timespec="seconds"), "teams": teams,
            "games": games, "bracket": bracket(model, year, teams, games, seeds)}


async def build(full=False, cache=None):
    OUT.mkdir(exist_ok=True)
    year = current_season()
    model = CollegeModel()
    client = ESPNClient()
    updates = {}
    try:
        for season in range(2002, year + 1):
            path = OUT / f"{season}.json"
            old = json.loads(path.read_bytes()) if path.exists() else {}
            if season < year and old and not full:
                model.start_season()
                for game in old["games"]:
                    if "score" in game:
                        model.settle(game)
                continue
            events = await download(client, season, cache)
            if not events and not old and season == year:
                print(f"{year} FBS schedule not available yet")
                continue
            conferences = await affiliations(client, season, cache)
            data = publish(model, season, events, old, datetime.now(timezone.utc), conferences)
            print(season, len(data["games"]), Counter(g["stage"] for g in data["games"]), flush=True)
            updates[path] = data
    finally:
        await client.close()
    for path, data in updates.items():
        # One row per game keeps later score and forecast changes reviewable.
        games = data.pop("games")
        path.write_text(json.dumps(data, separators=(",", ":"))[:-1] + ',"games":[\n'
                        + ",\n".join(json.dumps(g, separators=(",", ":")) for g in games) + "]}" + "\n")
    years = sorted((int(p.stem) for p in OUT.glob("[0-9][0-9][0-9][0-9].json")), reverse=True)
    (OUT / "index.json").write_text(json.dumps(years) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="Refresh every season from 2002")
    parser.add_argument("--cache-dir", type=Path, help="Replay local YEAR-TYPE-WEEK.gz scoreboards")
    args = parser.parse_args()
    asyncio.run(build(args.all, args.cache_dir))
