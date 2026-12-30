"""Výpočet fotbalového Elo, import výsledků a export žebříčků."""

import json
import csv
import io
from datetime import date
from urllib.request import urlopen
from pathlib import Path


# -----------------------------------------------------------------------------
# NASTAVENÍ MODELU
# -----------------------------------------------------------------------------

# Výchozí rating při neznámé ligové úrovni.
INITIAL_ELO = 1000
# Počáteční ratingy nových týmů podle úrovně soutěže (1 až 4).
INITIAL_BY_TIER = {1: 1300, 2: 1150, 3: 1000, 4: 850}
INITIAL_HOME_ADVANTAGE = 65

# K-faktory určují citlivost ratingů na odchylku od očekávaných gólů.
K_ATTACK = 2
K_DEFENCE = 2
# Očekávané góly při stejném útoku a obraně na neutrálním hřišti.
BASE_GOALS = 1.25
K_HOME = 2.0


# Výstupní soubory se ukládají vedle tohoto skriptu.
DATA_FILE = Path(__file__).resolve().parent / "elo.json"
CSV_FILE = DATA_FILE.with_name("elo_matches.csv")
RANKING_FILE = DATA_FILE.with_name("elo_ranking.csv")
CSV_FIELDS = [
    "HomeTeam",
    "HomeAttackElo",
    "HomeDefenceElo",
    "HomeAdvantage",
    "AwayTeam",
    "AwayAttackElo",
    "AwayDefenceElo",
    "HomeGoals",
    "AwayGoals",
]
# Zdroj historických výsledků a pravidla jejich filtrování.
SOURCE_URL = "https://raw.githubusercontent.com/seanelvidge/England-football-results/main/League_Results.csv"
START_DATE = date(1990, 1, 1)
EXCLUDE_EXPUNGED = True


class FootballElo:
    """Udržuje útočné a obranné Elo a domácí výhodu jednotlivých klubů."""

    def __init__(self, load_existing=True):
        """Inicializuje prázdný model nebo načte uložené ratingy."""
        self.teams = {}
        if load_existing:
            self.load()

    def load(self):
        """Načte ratingy a případné uložené K-faktory ze souboru JSON."""
        global K_ATTACK, K_DEFENCE, K_HOME

        if DATA_FILE.exists():

            with DATA_FILE.open(
                "r", encoding="utf-8"
            ) as file:

                data = json.load(file)

            self.teams = data["teams"]
            params = data.get("parameters", {})
            K_ATTACK = params.get("K_ATTACK", K_ATTACK)
            K_DEFENCE = params.get("K_DEFENCE", K_DEFENCE)
            K_HOME = params.get("K_HOME", K_HOME)

    def save(self):

        """Uloží stav modelu a aktualizuje CSV žebříček."""
        data = {
            "teams": self.teams,
            "parameters": {"K_ATTACK": K_ATTACK, "K_DEFENCE": K_DEFENCE, "K_HOME": K_HOME}
        }

        with DATA_FILE.open(
            "w", encoding="utf-8"
        ) as file:

            json.dump(
                data,
                file,
                indent=4,
                ensure_ascii=False
            )

        self.export_ranking()

    def export_ranking(self):
        """Seřadí kluby podle průměru útoku a obrany a exportuje CSV."""
        ranking = sorted(self.teams.items(), key=lambda item: (-(item[1]["attack"] + item[1]["defence"]), item[0].casefold()))
        temporary = RANKING_FILE.with_suffix(".csv.tmp")
        with temporary.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(["Rank", "Team", "OverallElo", "AttackElo", "DefenceElo", "HomeAdvantage", "HomeMatches"])
            for rank, (team, ratings) in enumerate(ranking, 1):
                a, d = ratings["attack"], ratings["defence"]
                writer.writerow([rank, team, round((a+d)/2, 4), round(a, 4), round(d, 4), round(ratings["home_advantage"], 4), ratings["home_matches"]])
        temporary.replace(RANKING_FILE)

    def get_elo(self, team, tier=None):
        """Vrátí rating týmu; nový tým inicializuje podle ligové úrovně."""
        return self.teams.setdefault(team, {
            "attack": INITIAL_BY_TIER.get(tier, INITIAL_ELO), "defence": INITIAL_BY_TIER.get(tier, INITIAL_ELO),
            "home_advantage": INITIAL_HOME_ADVANTAGE, "home_matches": 0
        })

    def get_home_advantage(self, team):
        """Vrátí individuální domácí výhodu týmu."""
        return self.get_elo(team)["home_advantage"]

    @staticmethod
    def expected_goals(attack, defence, advantage=0):
        """Vypočítá očekávaný počet gólů z rozdílu ratingů."""
        return BASE_GOALS * 10 ** ((attack - defence + advantage) / 400)

    def process_match(self, home_team, away_team, competition,
                      home_goals, away_goals, neutral=False, save=True, tier=None):
        """Aktualizuje ratingy po zápase a vrátí hodnoty před i po zápase."""
        if not home_team or not away_team or not competition:
            raise ValueError("Teams and competition must not be empty.")
        if home_team == away_team:
            raise ValueError("Teams must be different.")
        if home_goals < 0 or away_goals < 0:
            raise ValueError("Goals cannot be negative.")

        # Uložíme hodnoty před zápasem, aby aktualizace proběhly současně.
        home = self.get_elo(home_team, tier)
        away = self.get_elo(away_team, tier)
        ha, hd = home["attack"], home["defence"]
        aa, ad = away["attack"], away["defence"]
        advantage = self.get_home_advantage(home_team)
        # Na neutrálním hřišti domácí výhodu nepoužíváme.
        effective = 0 if neutral else advantage
        # Domácí výhoda zvyšuje očekávání domácích a snižuje očekávání hostů.
        expected_home = self.expected_goals(ha, ad, effective / 2)
        expected_away = self.expected_goals(aa, hd, -effective / 2)
        # Chyba predikce: skutečné góly minus očekávané góly.
        eh = home_goals - expected_home
        ea = away_goals - expected_away

        # Útok reaguje na vlastní góly, obrana opačně na góly soupeře.
        home["attack"] = ha + K_ATTACK * eh
        home["defence"] = hd - K_DEFENCE * ea
        away["attack"] = aa + K_ATTACK * ea
        away["defence"] = ad - K_DEFENCE * eh
        # Domácí výhodu měníme pouze domácímu týmu mimo neutrální hřiště.
        new_advantage = advantage + (0 if neutral else K_HOME * (eh - ea) / 2)
        home["home_advantage"] = new_advantage
        if not neutral:
            home["home_matches"] += 1
        if save:
            self.save()
        # Pro trénovací CSV vracíme ratingy před zápasem, nikoli po něm.
        return {
            "HomeTeam": home_team, "AwayTeam": away_team,
            "HomeAttackElo": ha, "HomeDefenceElo": hd,
            "AwayAttackElo": aa, "AwayDefenceElo": ad,
            "HomeAdvantage": effective,
            "HomeAdvantageAfter": new_advantage,
            "HomeGoals": home_goals, "AwayGoals": away_goals,
            "ExpectedHomeGoals": expected_home,
            "ExpectedAwayGoals": expected_away,
            "HomeAttackAfter": home["attack"],
            "HomeDefenceAfter": home["defence"],
            "AwayAttackAfter": away["attack"],
            "AwayDefenceAfter": away["defence"]
        }

    def print_ranking(self):
        """Vypíše žebříček týmů do konzole."""
        ranking = sorted(self.teams.items(),
                         key=lambda item: item[1]["attack"] + item[1]["defence"], reverse=True)
        print("\nELO RANKING (mean of attack and defence)")
        print(f"{'Team':<30} {'Attack':>10} {'Defence':>10} {'Mean':>10}")
        for team, ratings in ranking:
            a, d = ratings["attack"], ratings["defence"]
            print(f"{team:<30} {a:10.2f} {d:10.2f} {(a+d)/2:10.2f}")


def load_historical_matches():
    """Stáhne, vyfiltruje a chronologicky seřadí ligové výsledky."""
    with urlopen(SOURCE_URL, timeout=120) as response:
        content = response.read().decode("utf-8-sig")

    reader = csv.DictReader(io.StringIO(content))
    required = {"Date", "HomeTeam", "AwayTeam", "Division", "hGoal", "aGoal", "Tier"}
    if EXCLUDE_EXPUNGED:
        required.add("Expunged")
    missing = required - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"Missing CSV columns: {sorted(missing)}")

    matches = []
    seen = set()
    for row in reader:
        if not row["hGoal"].strip() or not row["aGoal"].strip():
            continue
        match_date = date.fromisoformat(row["Date"].strip())
        if match_date < START_DATE:
            continue
        if EXCLUDE_EXPUNGED and row["Expunged"].strip().lower() in {"1", "true", "yes", "1.0"}:
            continue
        home = row["HomeTeam"].strip()
        away = row["AwayTeam"].strip()
        competition = row["Division"].strip()
        hg = int(row["hGoal"])
        ag = int(row["aGoal"])
        # Odstranění duplicitních zápasů.
        key = (match_date, competition, home, away)
        if key in seen:
            continue
        seen.add(key)
        tier = int(row["Tier"])
        if tier not in INITIAL_BY_TIER:
            continue
        matches.append((match_date, home, away, competition, hg, ag, tier))

    # Chronologické pořadí brání využití budoucích výsledků.
    matches.sort(key=lambda match: match[0])
    if not matches:
        raise ValueError("No historical matches found.")
    return matches


def rebuild_from_history(optimize=False):
    """Přepočítá model od začátku, volitelně s kalibrací K-faktorů."""
    global K_ATTACK, K_DEFENCE, K_HOME
    print("Downloading historical league results...")
    matches = load_historical_matches()
    if optimize:
        from optimize_k import calibrate
        K_ATTACK, K_DEFENCE, K_HOME = calibrate(matches, INITIAL_BY_TIER)
    # Přepočet začíná s prázdným modelem, nikoli s uloženými ratingy.
    elo = FootballElo(load_existing=False)
    temporary = CSV_FILE.with_suffix(".csv.tmp")
    with temporary.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for i, (_, home, away, competition, hg, ag, tier) in enumerate(matches, 1):
            result = elo.process_match(home, away, competition, hg, ag, save=False, tier=tier)
            writer.writerow({key: round(result[key], 4) if isinstance(result[key], float)
                             else result[key] for key in CSV_FIELDS})
            if i % 10000 == 0:
                print(f"Processed {i:,} / {len(matches):,} matches")
    # Hotový dočasný soubor nahradí předchozí CSV.
    temporary.replace(CSV_FILE)
    print(f"Saved match dataset to {CSV_FILE}")
    elo.save()
    with DATA_FILE.with_name("home_advantage.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["Team", "HomeAdvantage", "HomeMatches"])
        for team, ratings in sorted(elo.teams.items(), key=lambda item: item[1]["home_advantage"], reverse=True):
            writer.writerow([team, round(ratings["home_advantage"], 4), ratings["home_matches"]])
    print(f"Processed {len(matches):,} matches ({matches[0][0]} to {matches[-1][0]})")
    print(f"Saved {len(elo.teams)} teams to {DATA_FILE}")
    print(f"Saved ranking to {RANKING_FILE}")
    return elo


def main():

    """Obsluhuje interaktivní konzolové menu."""
    elo = FootballElo()

    while True:

        print("\n1 - Enter match")
        print("2 - Show ranking and export CSV")
        print("3 - Show home advantages")
        print("4 - Rebuild Elo from historical league results")
        print("5 - Calibrate K factors and rebuild")
        print("0 - Exit")

        choice = input("Choice: ").strip()

        if choice == "1":

            home = input("Home team: ").strip()
            away = input("Away team: ").strip()
            competition = input("Competition: ").strip()

            try:

                tier = int(input("League tier (1-4): "))
                if tier not in INITIAL_BY_TIER:
                    raise ValueError("Invalid tier")
                hg = int(input("Home goals: "))
                ag = int(input("Away goals: "))

                result = elo.process_match(
                    home,
                    away,
                    competition,
                    hg,
                    ag, tier=tier
                )

                print(f"Expected goals: {result['ExpectedHomeGoals']:.2f} : {result['ExpectedAwayGoals']:.2f}")
                for side, team in (("Home", home), ("Away", away)):
                    print(team)
                    for kind in ("Attack", "Defence"):
                        print(f"  {kind}: {result[side + kind + 'Elo']:.2f} -> {result[side + kind + 'After']:.2f}")
                print(f"Home advantage: {result['HomeAdvantage']:.4f} -> {result['HomeAdvantageAfter']:.4f}")

            except ValueError as error:
                print(f"Error: {error}")

        elif choice == "2":

            elo.print_ranking()
            elo.export_ranking()
            print(f"Saved ranking to {RANKING_FILE}")

        elif choice == "3":

            print(f"{'Team':<30} {'Home advantage':>15} {'Home matches':>14}")
            for team, ratings in sorted(elo.teams.items(),
                                        key=lambda item: item[1]["home_advantage"],
                                        reverse=True):
                print(f"{team:<30} {ratings['home_advantage']:15.2f} {ratings['home_matches']:14d}")

        elif choice in {"4", "5"}:

            confirm = input("Replace all existing ratings and match CSV? [y/N]: ").strip().lower()
            if confirm == "y":
                try:
                    elo = rebuild_from_history(optimize=choice == "5")
                except (OSError, ValueError, KeyError) as error:
                    print(f"Import failed: {error}")

        elif choice == "0":

            break

        else:

            print("Invalid choice.")


if __name__ == "__main__":
    main()
