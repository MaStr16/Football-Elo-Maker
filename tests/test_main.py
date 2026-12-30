import csv
import io
import json
from datetime import date

import pytest
import main
import optimize_k


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    for name, filename in [('DATA_FILE','ratings.json'), ('CSV_FILE','matches.csv'), ('RANKING_FILE','ranking.csv')]:
        monkeypatch.setattr(main, name, tmp_path / filename)
    for name, value in [('K_ATTACK',2), ('K_DEFENCE',2), ('K_HOME',2), ('BASE_GOALS',1.25), ('INITIAL_HOME_ADVANTAGE',65)]:
        monkeypatch.setattr(main, name, value)
    monkeypatch.setattr(main, 'START_DATE', date(1990,1,1))
    monkeypatch.setattr(main, 'EXCLUDE_EXPUNGED', True)
    def no_network(*args, **kwargs):
        raise AssertionError('Unexpected network request')
    monkeypatch.setattr(main, 'urlopen', no_network)


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize('tier,rating', [(1,1300),(2,1150),(3,1000),(4,850),(None,1000)])
def test_initial_rating(tier,rating):
    elo = main.FootballElo(False)
    assert elo.get_elo('A',tier) == dict(attack=rating, defence=rating, home_advantage=65, home_matches=0)


def test_promotion_preserves_rating():
    elo = main.FootballElo(False)
    elo.process_match('A','B','League Two',3,0,tier=4,save=False)
    before = elo.teams['A'].copy()
    assert elo.get_elo('A',1) == before


@pytest.mark.parametrize('attack,defence,advantage,expected', [(1000,1000,0,1.25),(1400,1000,0,12.5),(1000,1400,0,.125),(1000,1000,400,12.5)])
def test_expected_goals(attack,defence,advantage,expected):
    assert main.FootballElo.expected_goals(attack,defence,advantage) == pytest.approx(expected)


def test_exact_update(monkeypatch):
    monkeypatch.setattr(main,'K_ATTACK',3)
    monkeypatch.setattr(main,'K_DEFENCE',5)
    elo = main.FootballElo(False)
    r = elo.process_match('A','B','PL',3,0,tier=1,save=False)
    x = 1.25*10**(65/800)
    y = 1.25*10**(-65/800)
    assert r['ExpectedHomeGoals'] == pytest.approx(x)
    assert r['ExpectedAwayGoals'] == pytest.approx(y)
    assert r['HomeAttackAfter'] == pytest.approx(1300+3*(3-x))
    assert r['AwayDefenceAfter'] == pytest.approx(1300-5*(3-x))
    assert r['AwayAttackAfter'] == pytest.approx(1300-3*y)
    assert r['HomeDefenceAfter'] == pytest.approx(1300+5*y)
    assert r['HomeAdvantageAfter'] == pytest.approx(65+3-x+y)
    assert elo.teams['B']['home_advantage'] == 65
    assert elo.teams['A']['home_matches'] == 1
    assert elo.teams['B']['home_matches'] == 0
    assert not main.DATA_FILE.exists()


def test_neutral():
    elo = main.FootballElo(False)
    r = elo.process_match('A','B','Cup',4,0,neutral=True,save=False)
    assert r['ExpectedHomeGoals'] == r['ExpectedAwayGoals'] == 1.25
    assert r['HomeAdvantage'] == 0
    assert elo.teams['A']['home_advantage'] == 65
    assert elo.teams['A']['home_matches'] == 0


@pytest.mark.parametrize('args',[('A','A','PL',1,0),('','B','PL',1,0),('A','B','',1,0),('A','B','PL',-1,0),('A','B','PL',0,-1)])
def test_invalid_match(args):
    elo = main.FootballElo(False)
    with pytest.raises(ValueError):
        elo.process_match(*args)
    assert not elo.teams
    assert not main.DATA_FILE.exists()


def test_persistence(monkeypatch):
    elo = main.FootballElo(False)
    elo.process_match('A','B','PL',2,1,tier=1)
    monkeypatch.setattr(main,'K_ATTACK',9)
    loaded = main.FootballElo()
    assert loaded.teams == elo.teams
    assert main.K_ATTACK == 2
    assert main.RANKING_FILE.exists()


def test_ranking():
    elo = main.FootballElo(False)
    for name,a,d,h in [('Z',1200,1000,500),('B',1300,1300,0),('A',1100,1100,0)]:
        elo.get_elo(name).update(attack=a,defence=d,home_advantage=h)
    elo.export_ranking()
    rows = read_csv(main.RANKING_FILE)
    assert list(rows[0]) == ['Rank','Team','OverallElo','AttackElo','DefenceElo','HomeAdvantage','HomeMatches']
    assert [r['Team'] for r in rows] == ['B','A','Z']
    assert [int(r['Rank']) for r in rows] == [1,2,3]
    assert [float(r['OverallElo']) for r in rows] == [1300,1100,1100]


def test_import_filters_and_sort(monkeypatch):
    data = 'Date,HomeTeam,AwayTeam,Division,hGoal,aGoal,Tier,Expunged\n2020-02-01,A,B,PL,2,1,1,0\n1999-01-01,B,A,PL,0,0,1,0\n2020-02-01,A,B,PL,2,1,1,0\n1989-01-01,A,B,PL,1,0,1,0\n2020-03-01,A,B,PL,1,0,1,true\n2020-04-01,A,B,PL,,,1,0\n2020-05-01,A,B,Other,1,0,5,0\n'
    monkeypatch.setattr(main,'urlopen',lambda *a,**k:io.BytesIO(data.encode()))
    assert main.load_historical_matches() == [(date(1999,1,1),'B','A','PL',0,0,1),(date(2020,2,1),'A','B','PL',2,1,1)]


def test_missing_columns(monkeypatch):
    monkeypatch.setattr(main,'urlopen',lambda *a,**k:io.BytesIO(b'Date,HomeTeam\n'))
    with pytest.raises(ValueError,match='Missing CSV columns'):
        main.load_historical_matches()


@pytest.mark.parametrize('optimize',[False,True])
def test_rebuild(monkeypatch,optimize):
    matches=[(date(2020,1,1),'A','B','PL',3,0,1),(date(2020,1,2),'A','B','PL',0,1,1)]
    monkeypatch.setattr(main,'load_historical_matches',lambda:matches)
    calls=[]
    def calibrate(rows,initial):
        calls.append((rows,initial)); return (3,4,1)
    monkeypatch.setattr(optimize_k,'calibrate',calibrate)
    elo=main.rebuild_from_history(optimize=optimize)
    assert bool(calls)==optimize
    rows=read_csv(main.CSV_FILE)
    assert list(rows[0])==main.CSV_FIELDS
    assert len(rows)==2
    assert float(rows[0]['HomeAttackElo'])==1300
    assert float(rows[0]['HomeAdvantage'])==65
    assert float(rows[1]['HomeAttackElo'])==pytest.approx(1300+main.K_ATTACK*(3-1.25*10**(65/800)),abs=.00005)
    assert json.loads(main.DATA_FILE.read_text())['teams']==elo.teams
    assert len(read_csv(main.RANKING_FILE))==2
    assert len(read_csv(main.DATA_FILE.with_name('home_advantage.csv')))==2
