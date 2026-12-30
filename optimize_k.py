"""Kalibrace K-faktorů pomocí chronologické simulace zápasů."""

import math
import random


def calibrate(matches, initial, trials=40):
    """Vybere K-faktory podle validační Poissonovy záporné log-věrohodnosti.

    matches: chronologické záznamy (datum, domácí, hosté, soutěž,
             góly domácích, góly hostů, ligová úroveň).
    initial: slovník počátečních ratingů podle ligové úrovně.
    trials: počet náhodných kombinací nad rámec pevných kandidátů.
    """
    # Číselné identifikátory urychlují opakované simulace.
    team_ids = {}
    initial_ratings = []
    rows = []
    for _, home, away, _, home_goals, away_goals, tier in matches:
        for team in (home, away):
            if team not in team_ids:
                team_ids[team] = len(initial_ratings)
                initial_ratings.append(initial[tier])
        rows.append((team_ids[home], team_ids[away], home_goals, away_goals))

    match_count = len(rows)
    if match_count < 100:
        raise ValueError('At least 100 matches required')

    # 60 % rozehrání, 20 % validace, 20 % závěrečný test.
    validation_start = int(match_count * .6)
    test_start = int(match_count * .8)

    def score(params, start, end):
        """Přehraje zápasy od začátku, chybu měří jen v intervalu start:end."""
        k_attack, k_defence, k_home = params
        attack = initial_ratings.copy()
        defence = initial_ratings.copy()
        advantage = [65.0] * len(initial_ratings)
        loss = 0.0

        for index in range(end):
            home, away, home_goals, away_goals = rows[index]
            # Stejné výchozí hodnoty a vzorce jako v hlavním modelu.
            expected_home = 1.25 * 10 ** (
                (attack[home] - defence[away] + advantage[home] / 2) / 400
            )
            expected_away = 1.25 * 10 ** (
                (attack[away] - defence[home] - advantage[home] / 2) / 400
            )

            # Chybu měříme před aktualizací ratingů (bez úniku výsledku).
            if index >= start:
                loss += (
                    expected_home - home_goals * math.log(expected_home)
                    + math.lgamma(home_goals + 1)
                    + expected_away - away_goals * math.log(expected_away)
                    + math.lgamma(away_goals + 1)
                )

            home_error = home_goals - expected_home
            away_error = away_goals - expected_away
            attack[home] += k_attack * home_error
            defence[away] -= k_defence * home_error
            attack[away] += k_attack * away_error
            defence[home] -= k_defence * away_error
            advantage[home] += k_home * (home_error - away_error) / 2

        return loss / (end - start)

    # Pevný seed zajišťuje reprodukovatelné náhodné hledání.
    rng = random.Random(67)
    candidates = [(2, 2, 1), (2, 2, 2), (5, 5, 1), (1, 1, .5), (20, 20, 2)]
    candidates += [
        (10 ** rng.uniform(-1, 1), 10 ** rng.uniform(-1, 1),
         10 ** rng.uniform(-1, 0.8))
        for _ in range(trials)
    ]

    # Výběr parametrů využívá pouze validační část.
    best = min(candidates, key=lambda p: score(p, validation_start, test_start))
    print('Best K_ATTACK, K_DEFENCE, K_HOME:', best)
    print('Validation NLL:', score(best, validation_start, test_start))
    print('Test NLL:', score(best, test_start, match_count))
    print('Original K test NLL:', score((20, 20, 2), test_start, match_count))
    return best


if __name__ == '__main__':
    from main import load_historical_matches, INITIAL_BY_TIER

    calibrate(load_historical_matches(), INITIAL_BY_TIER)
