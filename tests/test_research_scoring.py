import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.research.scoring import INDICATORS, aiken, alpha, paar, sus


@pytest.mark.parametrize(("level", "total", "category"), [(1, 24, "bajo"), (5, 120, "alto")])
def test_ci01_ranges_and_dimensions(level, total, category):
    result = paar(dict.fromkeys(range(1, 25), level))
    assert result["global"] == {"directo": total, "maximo": 120, "porcentaje": round(total/120*100, 2), "baremo": category}
    assert tuple(result["indicators"]) == INDICATORS
    assert {row["directo"] for row in result["dimensions"].values()} == {level*8}
    assert {row["baremo"] for row in result["dimensions"].values()} == {None}


def score_with_total(n, total):
    extra = total - n
    return {i: 1 + min(4, max(0, extra - 4*(i-1))) for i in range(1, n+1)}


@pytest.mark.parametrize(("direct", "category"), [(9, "bajo"), (10, "medio"), (15, "medio"), (16, "alto")])
def test_ci02_indicator_cutoffs(direct, category):
    assert paar({**dict.fromkeys(range(1, 25), 1), **score_with_total(4, direct)})["indicators"]["nfme"]["baremo"] == category


@pytest.mark.parametrize(("direct", "category"), [(55, "bajo"), (56, "medio"), (88, "medio"), (89, "alto")])
def test_ci03_global_cutoffs(direct, category):
    assert paar(score_with_total(24, direct))["global"]["baremo"] == category


@pytest.mark.parametrize("invalid", ({}, {**dict.fromkeys(range(1, 25), 1), 25: 1},
                                     {**dict.fromkeys(range(1, 25), 1), 1: 0},
                                     {**dict.fromkeys(range(1, 25), 1), 1: 6},
                                     {**dict.fromkeys(range(1, 25), 1), 1: True}))
def test_ci04_invalid_or_incomplete_responses(invalid):
    with pytest.raises(ValueError):
        paar(invalid)


def test_ci05_aiken_exact_and_no_significance():
    assert aiken([5, 4, 5, 4, 3], 1, 5) == {"n": 5, "v": .8, "meets_target": True, "p": None}
    assert aiken([1, 1, 1, 1, 1], 1, 5)["v"] == 0
    assert aiken([5, 5, 5, 5], 1, 5)["meets_target"] is None
    assert aiken([], 1, 5)["v"] is None
    with pytest.raises(ValueError):
        aiken([6], 1, 5)


def test_ci06_cronbach_hand_calculation_complete_cases():
    # A=(1,2,3), B=(1,2,2), C=(2,3,4). Their sums are 4,7,9.
    # Sample variances are 1, 1/3, 1 and 19/3 for the total. Alpha is 18/19.
    rows = [{1: a, 2: b, 3: c} for a, b, c in zip([1, 2, 3], [1, 2, 2], [2, 3, 4])]
    result = alpha([*rows, {1: 1}], range(1, 4))
    assert result["alpha"] == pytest.approx(18/19)
    assert result["valid"] == 3 and result["incomplete"] == 1
    assert alpha([{1: 1, 2: 2}, {1: 2, 2: 1}], [1, 2])["warning"] == "zero_total_variance"
    assert alpha([{1: 2}], [1, 2])["alpha"] is None
    negative = alpha([{1: 1, 2: 4}, {1: 2, 2: 1}, {1: 3, 2: 2}], [1, 2])
    assert negative["alpha"] < 0


def test_ci07_sus_polarity_and_strict_target():
    assert sus({i: 5 if i % 2 else 1 for i in range(1, 11)})["sus"] == 100
    assert sus({i: 1 if i % 2 else 5 for i in range(1, 11)})["sus"] == 0
    assert sus(dict.fromkeys(range(1, 11), 3))["sus"] == 50
    high = {i: 4 if i % 2 else 2 for i in range(1, 11)}
    assert sus(high)["sus"] == 75 and sus(high)["meets_target"] is True
    high[1], high[3], high[5] = 3, 3, 3
    assert sus(high)["sus"] == 67.5 and sus(high)["meets_target"] is False
