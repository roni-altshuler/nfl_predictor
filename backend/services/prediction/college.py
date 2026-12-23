"""Independent FBS forecasts. Train once per season, then replay in kickoff order."""
from collections import defaultdict
from math import erf, sqrt

import numpy as np


class CollegeModel:
    def __init__(self):
        self.elo = defaultdict(lambda: 1500.)
        self.training = []
        self.weights = None

    def start_season(self):
        self.form = defaultdict(list)
        for team, rating in self.elo.items():
            self.elo[team] = 1500 + .67 * (rating - 1500)
        if self.training:
            rows = np.asarray(self.training)
            x, y = rows[:, :-1], rows[:, -1]
            self.weights = np.linalg.solve(x.T @ x + 10 * np.eye(x.shape[1]), x.T @ y)
            self.sigma = max(1., np.std(y - x @ self.weights))

    def features(self, home, away, neutral):
        def recent(team):
            margins = self.form[team][-8:]
            return sum(margins) / (len(margins) + 4)
        return [(self.elo[home] - self.elo[away]) / 200,
                (recent(home) - recent(away)) / 20, int(not neutral)]

    def predict(self, home, away, neutral):
        if self.weights is None:
            return None
        margin = float(self.weights @ self.features(home, away, neutral))
        p = .5 + .5 * erf(margin / (self.sigma * sqrt(2)))
        return {"p": round(min(.99, max(.01, p)), 5), "margin": round(margin, 1)}

    def settle(self, game):
        home, away, neutral = game["home"], game["away"], game["neutral"]
        margin = game["score"][1] - game["score"][0]
        self.training.append([*self.features(home, away, neutral), margin])
        diff = self.elo[home] - self.elo[away] + (0 if neutral else 55)
        expected = 1 / (1 + 10 ** (-diff / 400))
        shift = (24 + min(abs(margin), 35)) * ((margin > 0) - expected)
        self.elo[home] += shift
        self.elo[away] -= shift
        capped = max(-35, min(35, margin))
        self.form[home].append(capped)
        self.form[away].append(-capped)


# Fixed halves, in bracket order. Zero denotes a bye.
SLOTS = {
    12: [1, 0, 8, 9, 4, 0, 5, 12, 2, 0, 7, 10, 3, 0, 6, 11],
    24: [1, 0, 16, 17, 8, 0, 9, 24, 5, 0, 12, 21, 4, 0, 13, 20,
         6, 0, 11, 22, 3, 0, 14, 19, 7, 0, 10, 23, 2, 0, 15, 18],
}


def projected_field(teams, size):
    ranked = sorted((key for key in teams if teams[key]["conference"]),
                    key=lambda key: -teams[key]["rating"])
    # Conference champions are approximated by conference rating leaders.
    reserved = []
    for group in ({"ACC"}, {"Big 12"}, {"Big Ten"}, {"SEC"},
                  {"American", "C-USA", "MAC", "Mountain West", "Pac-12", "Sun Belt"}):
        leader = next((t for t in ranked if teams[t]["conference"] in group), None)
        if leader:
            reserved.append(leader)
    field = set((reserved + [t for t in ranked if t not in reserved])[:size])
    return {i: t for i, t in enumerate((t for t in ranked if t in field), 1)}


def bracket(model, year, teams, games, seeds):
    """Propagate exact path probabilities through the bracket, locking finals."""
    if year < 2026 or model.weights is None:
        return None
    size = 24 if year >= 2027 else 12
    played = [g for g in games if g["stage"] in ("Playoff", "National title")]
    if any(g["stage"] == "National title" and "score" in g for g in played):
        return None
    provisional = not seeds and not played
    if provisional:
        seeds = projected_field(teams, size)
    if set(seeds) != set(range(1, size + 1)) or len(set(seeds.values())) != size:
        return None

    order = {t: s for s, t in seeds.items()}
    by_pair = {frozenset((g["home"], g["away"])): g for g in played}
    levels = [{seeds[s]: 1.} if s else {} for s in SLOTS[size]]
    paths = {t: [] for t in order}
    matched = set()
    final = []
    while len(levels) > 1:
        next_level = []
        for left, right in zip(levels[::2], levels[1::2]):
            wins = defaultdict(float)
            if not left or not right:
                wins.update(left or right)
            for a, pa in left.items():
                for b, pb in right.items():
                    pair = frozenset((a, b))
                    if pair in by_pair:
                        matched.add(pair)
                        g = by_pair[pair]
                        if "score" in g:
                            p_home = float(g["score"][1] > g["score"][0])
                        else:
                            p_home = model.predict(g["home"], g["away"], g["neutral"])["p"]
                        p = p_home if a == g["home"] else 1 - p_home
                    else:
                        higher, lower = sorted((a, b), key=order.get)
                        p = model.predict(higher, lower, len(levels) <= 8)["p"]
                        if a == lower:
                            p = 1 - p
                    if len(levels) == 2:
                        final.append((pa * pb, a, b))
                    wins[a] += pa * pb * p
                    wins[b] += pa * pb * (1 - p)
            next_level.append({t: p for t, p in wins.items() if p > 0})
        totals = {t: p for node in next_level for t, p in node.items()}
        for t in paths:
            paths[t].append(round(totals.get(t, 0.), 6))
        levels = next_level
    if matched != set(by_pair):
        return None  # Feed and seeded bracket disagree. Keep actual game results.
    probability, left, right = max(final)
    return {"provisional": provisional, "pair": [left, right], "chance": round(probability, 6),
            "field": [{"team": t, "seed": order[t], "path": paths[t]}
                      for t in sorted(order, key=lambda t: (-paths[t][-1], order[t]))]}
