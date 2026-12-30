# Football Elo Maker

Football Elo Maker je konzolová aplikace v Pythonu, která na základě historických výsledků fotbalových zápasů vypočítává útočné a obranné Elo jednotlivých týmů a jejich individuální výhodu domácího prostředí. Cílem je porovnávat sílu klubů, odhadovat očekávaný počet gólů a vytvářet datasety pro statistickou analýzu a strojové učení.

Jde o vlastní model inspirovaný principy Elo, nikoli o oficiální ratingový systém Opta.

## Hlavní funkce

- Samostatný výpočet útočného a obranného Elo.
- Individuální domácí výhoda každého týmu.
- Odhad očekávaného počtu gólů obou týmů před zápasem.
- Automatické načítání historických ligových výsledků od 1. ledna 1990.
- Rozdílné počáteční ratingy podle úrovně soutěže.
- Automatická kalibrace K-faktorů.
- Ruční zadávání výsledků, ukládání ratingů a export žebříčků a historických dat.

## Zdroj dat

Aplikace využívá databázi **England-football-results**, kterou spravuje Sean Elvidge:

- [Původní repozitář a dokumentace datasetu](https://github.com/seanelvidge/England-football-results)
- [Používaný soubor League_Results.csv](https://github.com/seanelvidge/England-football-results/blob/main/League_Results.csv)
- [Přímé stažení CSV](https://raw.githubusercontent.com/seanelvidge/England-football-results/main/League_Results.csv)
- [Licence a podmínky použití původních dat](https://github.com/seanelvidge/England-football-results/blob/main/LICENCE.md)

Původní databáze obsahuje výsledky anglických ligových zápasů od roku 1888. Aplikace standardně zpracovává zápasy od roku 1990 v prvních čtyřech ligových úrovních, chronologicky, bez duplicit a bez výsledků vyřazených z oficiálních tabulek (`Expunged`). Pohárové zápasy se automaticky nenačítají.

Výsledky zápasů pocházejí z uvedeného zdroje; ratingy a domácí výhody vypočítává Football Elo Maker samostatně. Při dalším šíření exportů respektujte podmínky licence zdrojových dat.

## Princip výpočtu

Každý tým má tři samostatné hodnoty:

| Hodnota | Význam |
| --- | --- |
| Attack Elo | Schopnost týmu vstřelit góly |
| Defence Elo | Schopnost týmu zabránit soupeři ve vstřelení gólů |
| Home Advantage | Výhoda týmu při zápase na domácím hřišti |

Celkové Elo je aritmetickým průměrem útočného a obranného Elo. Domácí výhoda do tohoto průměru nevstupuje.

### Počáteční ratingy

| Úroveň | Soutěž (současný název) | Attack Elo | Defence Elo |
| --- | --- | ---: | ---: |
| 1 | Premier League | 1300 | 1300 |
| 2 | Championship | 1150 | 1150 |
| 3 | League One | 1000 | 1000 |
| 4 | League Two | 850 | 850 |

Počáteční domácí výhoda je 65 bodů. Počáteční hodnoty se použijí pouze při prvním výskytu týmu. Při postupu nebo sestupu si tým své ratingy zachovává.

### Očekávané góly a aktualizace ratingů

Pro domácí tým a hosty se očekávané góly vypočítávají následovně:

```math
\lambda_H = \mu \cdot 10^{(A_H-D_A+H/2)/400}
```

```math
\lambda_A = \mu \cdot 10^{(A_A-D_H-H/2)/400}
```

Kde `A` je útočné Elo, `D` obranné Elo, `H` domácí výhoda domácího týmu a `μ` základní očekávaný počet gólů (standardně 1,25). Indexy H a A označují domácí tým a hosty.

Po zápase se ratingy upraví podle rozdílu mezi skutečným a očekávaným počtem gólů. Pokud tým vstřelí více gólů, než model očekával, jeho útočné Elo roste a obranné Elo soupeře klesá. Domácí výhoda se upravuje podle rozdílu predikčních chyb obou týmů.

### Kalibrace K-faktorů

K-faktory určují citlivost ratingů na výsledky zápasů. Skript `optimize_k.py` hledá vhodné hodnoty `K_ATTACK`, `K_DEFENCE` a `K_HOME` pomocí předem stanovených a náhodně generovaných kombinací.

Historické zápasy jsou chronologicky rozděleny na 60 % pro počáteční vývoj ratingů, 20 % pro výběr parametrů a 20 % pro závěrečné vyhodnocení. Kritériem je průměrná záporná logaritmická věrohodnost (Poisson NLL); nižší hodnota je lepší. Ratingy se průběžně aktualizují až po vyhodnocení daného zápasu.

## Instalace a spuštění

```bash
git clone https://github.com/MaStr16/Football-Elo-Maker.git
cd Football-Elo-Maker
python -m pip install -r requirements.txt
python main.py
```

Samotná aplikace používá standardní knihovnu Pythonu. Externí závislost `pytest` slouží k automatickému testování. Stažení historických dat vyžaduje internet.

### Nabídka aplikace

| Volba | Funkce |
| --- | --- |
| 1 | Ruční zadání výsledku zápasu a aktualizace ratingů |
| 2 | Zobrazení žebříčku a export CSV |
| 3 | Zobrazení domácích výhod |
| 4 | Přepočet ratingů z historických výsledků |
| 5 | Kalibrace K-faktorů a přepočet historických výsledků |
| 0 | Ukončení programu |

Při prvním spuštění je vhodné použít volbu 5. Volby 4 a 5 po potvrzení nahrazují existující vypočítané ratingy a historické exporty.

## Výstupní soubory

| Soubor | Obsah |
| --- | --- |
| `elo.json` | Aktuální ratingy všech evidovaných týmů a použité K-faktory |
| `elo_matches.csv` | Historické zápasy s ratingy před zápasem a skutečným skóre |
| `elo_ranking.csv` | Žebříček týmů podle celkového Elo |
| `home_advantage.csv` | Žebříček týmů podle domácí výhody |

### Historické zápasy – `elo_matches.csv`

| Sloupec | Význam |
| --- | --- |
| HomeTeam | Domácí tým |
| HomeAttackElo | Útočné Elo domácích před zápasem |
| HomeDefenceElo | Obranné Elo domácích před zápasem |
| HomeAdvantage | Domácí výhoda před zápasem |
| AwayTeam | Hostující tým |
| AwayAttackElo | Útočné Elo hostů před zápasem |
| AwayDefenceElo | Obranné Elo hostů před zápasem |
| HomeGoals | Skutečný počet gólů domácích |
| AwayGoals | Skutečný počet gólů hostů |

Soubor vzniká při hromadném přepočtu. Ručně zadané zápasy aktualizují uložené ratingy a žebříček, nikoli tento historický CSV.

### Žebříček – `elo_ranking.csv`

Obsahuje sloupce `Rank`, `Team`, `OverallElo`, `AttackElo`, `DefenceElo`, `HomeAdvantage` a `HomeMatches`. Týmy jsou seřazeny sestupně podle celkového Elo; při shodě abecedně. Žebříček zahrnuje i historicky evidované kluby, které již v prvních čtyřech ligách nepůsobí.

### Domácí výhoda – `home_advantage.csv`

Obsahuje sloupce `Team`, `HomeAdvantage` a `HomeMatches`. Vzniká při hromadném přepočtu a týmy řadí sestupně podle domácí výhody.

## Využití pro strojové učení

Historický CSV lze využít například v aplikaci [Learning-machine-learning (LML)](https://github.com/MaStr16/Learning-machine-learning).

Pro predikci skóre lze použít pět numerických ratingových sloupců jako vstupy a `HomeGoals`, `AwayGoals` jako výstupy. Pro predikci výsledku 1/X/2 lze z těchto dvou gólových sloupců odvodit cílovou kategorii.

Pro korektní vyhodnocení je vhodné dělit data chronologicky a kalibrovat K-faktory pouze na období před vyhodnocovanými zápasy. Ratingy jsou sice exportovány před jednotlivými zápasy, ale parametry kalibrované na celé historii mohou přenášet informaci z pozdějšího období.

## Testování

```bash
python -m pytest -v
```

Automatické testy pokrývají inicializaci a aktualizaci ratingů, domácí výhodu, validaci vstupů, ukládání dat, CSV exporty, historický import a kalibraci K-faktorů. Používají simulovaná data a nevyžadují internet.

## Struktura projektu

```text
Football-Elo-Maker/
├── main.py
├── optimize_k.py
├── requirements.txt
├── tests/
│   ├── test_main.py
│   └── test_optimize_k.py
└── README.md
```

## Omezení modelu

Model vychází ze skóre zápasů a nezohledňuje přímo sestavy, zranění, přestupy ani statistiky xG. Ratingy představují odhad síly týmů, nikoli záruku budoucích výsledků. Automatický import je v současnosti omezen na anglické ligové soutěže.
