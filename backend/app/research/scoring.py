"""Operaciones deterministas sobre números de reactivo de una versión fija."""
from fractions import Fraction
from statistics import variance


INDICATORS = ("nfme", "egot", "famm", "cvap", "naac", "reaf")
DIMENSIONS = ("planificacion", "ejecucion", "autorreflexion")
RULE_VERSION = "2026-01"


def checked_answers(values: dict[int, int], positions, allowed, complete=False) -> None:
    if not values.keys() <= set(positions) or any(type(x) is not int or x not in allowed for x in values.values()):
        raise ValueError("Hay un reactivo o valor que no corresponde a esta versión")
    if complete and values.keys() != set(positions):
        raise ValueError("Completa todos los reactivos antes de enviar")


def _score(total, maximum, cuts=None):
    return {"directo": total, "maximo": maximum, "porcentaje": round(100*total/maximum, 2),
            "baremo": None if cuts is None else ("bajo" if total <= cuts[0] else "medio" if total <= cuts[1] else "alto")}


def paar(values: dict[int, int], dimension_cuts: dict | None = None) -> dict:
    checked_answers(values, range(1, 25), range(1, 6), complete=True)
    indicators = {name: sum(values[j] for j in range(i*4+1, i*4+5)) for i, name in enumerate(INDICATORS)}
    dimensions = {name: sum(values[j] for j in range(i*8+1, i*8+9)) for i, name in enumerate(DIMENSIONS)}
    cuts = dimension_cuts or {}
    return {"rule": RULE_VERSION,
            "indicators": {name: _score(value, 20, (9, 15)) for name, value in indicators.items()},
            "dimensions": {name: _score(value, 40, cuts.get(name)) for name, value in dimensions.items()},
            "global": _score(sum(values.values()), 120, (55, 88))}


def sus(values: dict[int, int]) -> dict:
    checked_answers(values, range(1, 11), range(1, 6), complete=True)
    score = sum(values[i]-1 if i % 2 else 5-values[i] for i in range(1, 11))*2.5
    return {"rule": RULE_VERSION, "sus": score, "meets_target": score > 68}


def aiken(ratings: list[int], minimum: int, maximum: int):
    if maximum <= minimum or any(score < minimum or score > maximum for score in ratings):
        raise ValueError("Escala de expertos inválida")
    coefficient = Fraction(sum(score-minimum for score in ratings), (maximum-minimum)*len(ratings)) if ratings else None
    return {"n": len(ratings), "v": float(coefficient) if coefficient is not None else None,
            "meets_target": coefficient >= Fraction(4, 5) if coefficient is not None and len(ratings) == 5 else None,
            "p": None}


def alpha(records: list[dict[int, int]], positions) -> dict:
    keys = list(positions)
    complete = [[entry[key] for key in keys] for entry in records if set(keys) <= entry.keys()]
    n, k = len(complete), len(keys)
    total_variance = variance([sum(row) for row in complete]) if n >= 2 else 0
    value, warning = None, None
    if n < 2 or k < 2:
        warning = "insufficient_cases"
    elif not total_variance:
        warning = "zero_total_variance"
    else:
        value = k/(k-1)*(1-sum(variance(column) for column in zip(*complete))/total_variance)
    return {"alpha": value, "valid": n, "incomplete": len(records)-n, "items": k, "warning": warning,
            "meets_target": value >= 0.8 if value is not None else None}
