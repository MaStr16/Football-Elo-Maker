from datetime import date,timedelta
import math
import pytest
from optimize_k import calibrate


def matches(n):
    return [(date(2020,1,1)+timedelta(days=i), 'A' if i%2 else 'B', 'B' if i%2 else 'A','PL',2 if i%2 else 0,0 if i%2 else 2,1) for i in range(n)]


def test_minimum_matches():
    with pytest.raises(ValueError,match='At least 100'):
        calibrate(matches(99),{1:1300},trials=0)


def test_calibration_reproducible(capsys):
    rows=matches(120)
    first=calibrate(rows,{1:1300},trials=3)
    second=calibrate(rows,{1:1300},trials=3)
    assert first==second
    assert len(first)==3 and all(math.isfinite(k) and k>0 for k in first)
    assert 'Test NLL:' in capsys.readouterr().out


def test_test_results_do_not_select_parameters():
    rows=matches(120)
    changed=rows[:96]+[(*r[:4],5,5,r[6]) for r in rows[96:]]
    assert calibrate(rows,{1:1300},trials=3)==calibrate(changed,{1:1300},trials=3)
