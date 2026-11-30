"""Motor numérico autónomo. El paquete exportado usa este mismo archivo."""
from collections import Counter
from math import isfinite, sqrt
from statistics import NormalDist

import numpy as np
from scipy import stats


ENGINE = "1.0.0"
ALPHA = 0.05
MAIN = {"paar": "HG", "planificacion": "HE01", "ejecucion": "HE02", "autorreflexion": "HE03"}
VARIABLES = {
    "paar": "PAAR global",
    "planificacion": "Planificación",
    "ejecucion": "Ejecución y monitoreo",
    "autorreflexion": "Autorreflexión",
    "nfme": "NFME",
    "egot": "EGOT",
    "famm": "FAMM",
    "cvap": "CVAP",
    "naac": "NAAC",
    "reaf": "REAF",
}
LEVELS = ("bajo", "medio", "alto")


def finite(value):
    return float(value) if value is not None and isfinite(value) else None


def descriptive(values) -> dict:
    a = np.asarray(values, dtype=float)
    keys = ("mean", "median", "sd", "variance", "min", "max", "q1", "q3", "iqr")
    if not a.size:
        return {"n": 0, **dict.fromkeys(keys)}
    q1, median, q3 = np.quantile(a, [.25, .5, .75], method="linear")
    variance = float(np.var(a, ddof=1)) if a.size > 1 else None
    return {"n": int(a.size), "mean": float(a.mean()), "median": float(median),
            "sd": sqrt(variance) if variance is not None else None, "variance": variance,
            "min": float(a.min()), "max": float(a.max()), "q1": float(q1), "q3": float(q3),
            "iqr": float(q3-q1)}


def histogram(values, *, discrete=False) -> list[dict]:
    if not len(values):
        return []
    if discrete:
        return [{"low": value, "high": value, "count": count} for value, count in sorted(Counter(values).items())]
    counts, edges = np.histogram(values, bins="sturges")
    return [{"low": float(x), "high": float(y), "count": int(n)}
            for x, y, n in zip(edges[:-1], edges[1:], counts)]


def box(values):
    d = descriptive(values)
    if not d["n"]:
        return None
    low, high = d["q1"] - 1.5*d["iqr"], d["q3"] + 1.5*d["iqr"]
    inner = [float(value) for value in values if low <= value <= high]
    return {"low": min(inner), "high": max(inner), "q1": d["q1"], "median": d["median"], "q3": d["q3"],
            "outliers": [float(value) for value in values if not low <= value <= high]}


def quantile_plot(values):
    ranked = sorted(values)
    n = len(ranked)
    normal = NormalDist()
    return [[normal.inv_cdf((i + .625)/(n + .25)), float(x)] for i, x in enumerate(ranked)]


def assumptions(values):
    n = len(values)
    if n < 3:
        result = {"state": "insufficient", "w": None, "p": None}
    elif min(values) == max(values):
        result = {"state": "constant", "w": None, "p": None}
    else:
        stat = stats.shapiro(values)
        result = {"state": "not_rejected" if stat.pvalue > ALPHA else "rejected",
                  "w": finite(stat.statistic), "p": finite(stat.pvalue)}
    skew = (finite(stats.skew(values, bias=False)) if n >= 3 and min(values) != max(values) else None)
    summary = descriptive(values)
    quartile_skew = None
    if summary["iqr"]:
        quartile_skew = (summary["q3"] + summary["q1"] - 2*summary["median"])/summary["iqr"]
    warnings = []
    if n < 10:
        warnings.append("small_sample")
    if result["state"] == "constant":
        warnings.append("constant_differences")
    diagram = box(values)
    if diagram and diagram["outliers"]:
        warnings.append("outliers_retained")
    asymmetric = skew is not None and abs(skew) >= 1 or quartile_skew is not None and abs(quartile_skew) >= .5
    if asymmetric:
        warnings.append("asymmetry_review")
    return {**result, "n": n, "skew": skew, "quartile_skew": quartile_skew, "asymmetric": asymmetric,
            "warnings": warnings, "outliers": len(diagram["outliers"]) if diagram else 0}


def mean_ci(values):
    d = descriptive(values)
    if d["sd"] is None:
        return None
    radius = float(stats.t.ppf(.975, d["n"]-1)) * d["sd"]/sqrt(d["n"])
    return [d["mean"]-radius, d["mean"]+radius]


def magnitude(value, thresholds):
    if value is None:
        return None
    return next((label for cut, label in reversed(list(zip(thresholds, ("small", "medium", "large"))))
                 if abs(value) >= cut), "below_small")


def paired_t(values):
    d = descriptive(values)
    summary = {"method": "paired_t", "n": d["n"], "mean_diff": d["mean"], "sd_diff": d["sd"],
               "df": d["n"]-1 if d["n"] >= 2 else None,
               "statistic": None, "p": None, "se": None, "ci95": None,
               "effect": {"name": "dz", "value": None, "magnitude": None}}
    if d["n"] < 2 or not d["sd"]:
        return summary
    se = d["sd"]/sqrt(d["n"])
    t = d["mean"]/se
    dz = d["mean"]/d["sd"]
    return {**summary, "statistic": t, "se": se, "ci95": mean_ci(values),
            "p": float(2*stats.t.sf(abs(t), summary["df"])),
            "effect": {"name": "dz", "value": dz, "magnitude": magnitude(dz, (.2, .5, .8))}}


def exact_sign_probability(ranks, observed):
    """Cola bilateral condicional en los rangos medios incluidos."""
    doubled = [int(round(rank*2)) for rank in ranks]
    ways = {0: 1}
    for rank in doubled:
        shifted = ways.copy()
        for value, count in ways.items():
            shifted[value+rank] = shifted.get(value+rank, 0)+count
        ways = shifted
    edge = round(2*observed)
    return min(1., 2*sum(count for total, count in ways.items() if total <= edge)/(2**len(doubled)))


def wilcoxon(values, *, method="auto", correction=True):
    nonzero = np.asarray([x for x in values if x], dtype=float)
    n = int(nonzero.size)
    ranks = stats.rankdata(np.abs(nonzero), method="average") if n else np.array([])
    plus = float(ranks[nonzero > 0].sum())
    minus = float(ranks[nonzero < 0].sum())
    ties = [count for count in Counter(np.abs(nonzero)).values() if count > 1]
    mode = ("exact_conditional" if n <= 50 else "asymptotic") if method == "auto" else "asymptotic"
    summary = {"method": "wilcoxon", "n": len(values), "n_nonzero": n, "zeros": len(values)-n,
               "ties": sum(ties), "tie_groups": len(ties), "positive_count": int(np.sum(nonzero > 0)),
               "negative_count": int(np.sum(nonzero < 0)), "positive_ranks": plus, "negative_ranks": minus,
               "statistic": min(plus, minus) if n else None, "p": None, "z": None, "p_method": mode if n else None,
               "continuity_correction": mode == "asymptotic" and correction if n else None,
               "effect": {"name": "r", "value": None, "magnitude": None, "denominator_n": n},
               "p_z_discrepancy": None}
    if n < 3:
        return summary
    if mode == "exact_conditional":
        return {**summary, "p": exact_sign_probability(ranks, min(plus, minus))}
    result = stats.wilcoxon(nonzero, alternative="two-sided", method="asymptotic", correction=correction)
    z, p = finite(result.zstatistic), finite(result.pvalue)
    r = abs(z)/sqrt(n) if z is not None else None
    return {**summary, "p": p, "z": z,
            "effect": {"name": "r", "value": r, "magnitude": magnitude(r, (.1, .3, .5)), "denominator_n": n},
            "p_z_discrepancy": (p < ALPHA) != (abs(z) > 1.96) if p is not None and z is not None else None}


def change(pre, post):
    first, second = descriptive(pre)["mean"], descriptive(post)["mean"]
    absolute = second-first if first is not None and second is not None else None
    return {"absolute": absolute, "percent": 100*absolute/first if absolute is not None and first else None}


def level_tables(pre, post, cuts):
    if cuts is None:
        return None
    def category(score):
        return 0 if score <= cuts[0] else 1 if score <= cuts[1] else 2
    transition = [[0]*3 for _ in LEVELS]
    for p, q in zip(pre, post, strict=True):
        transition[category(p)][category(q)] += 1
    n = len(pre)
    def frequency(count):
        return {"count": count, "percent": 100*count/n if n else None}
    return {"levels": list(LEVELS), "n": n, "pre": [frequency(sum(row)) for row in transition],
            "post": [frequency(sum(row[j] for row in transition)) for j in range(3)], "transition": transition}


def hypothesis(result, a, differences, options):
    n = len(differences)
    if n < 3:
        return "insufficient"
    if result["p"] is None:
        return "not_calculable"
    condition = options["method"]
    if (a["outliers"] or (result["method"] == "wilcoxon" and a["asymmetric"])
            or (condition == "t" and a["state"] == "rejected")
            or (result.get("p_method") == "asymptotic" and result.get("n_nonzero", 0) < 20)):
        return "assumptions_review"
    if result.get("p_z_discrepancy"):
        return "method_review"
    if result["p"] >= ALPHA:
        return "not_rejected"
    signed = (sum(differences) if result["method"] == "paired_t"
              else result["positive_ranks"] - result["negative_ranks"])
    return "favorable" if signed > 0 else "unfavorable" if signed < 0 else "method_review"


def holm(values, *, family_size):
    ranked = sorted((p, name) for name, p in values.items() if p is not None)
    previous = 0.
    output = dict.fromkeys(values)
    for index, (p, key) in enumerate(ranked):
        previous = min(1., max(previous, (family_size-index)*p))
        output[key] = previous
    return output


def calculate_variable(rows, name, options, cuts):
    pre = [row["pre"][name] for row in rows]
    post = [row["post"][name] for row in rows]
    dif = [y-x for x, y in zip(pre, post, strict=True)]
    a = assumptions(dif)
    forced = options["method"]
    is_t = forced == "t" or (forced == "auto" and a["state"] in {"not_rejected", "insufficient", "constant"})
    test = paired_t(dif) if is_t else wilcoxon(dif, method=options["wilcoxon"], correction=options["continuity"])
    direction = {"positive": sum(x > 0 for x in dif), "negative": sum(x < 0 for x in dif), "zero": sum(x == 0 for x in dif)}
    warnings = list(a["warnings"])
    if test.get("p_method") == "asymptotic" and test["n_nonzero"] < 20:
        warnings.append("small_asymptotic_sample")
    if test.get("p_z_discrepancy"):
        warnings.append("p_z_discrepancy")
    return {"label": VARIABLES[name], "hypothesis": MAIN.get(name), "exploratory": name not in MAIN,
            "pre": descriptive(pre), "post": descriptive(post), "difference": descriptive(dif), "signs": direction,
            "change": change(pre, post), "levels": level_tables(pre, post, cuts), "assumptions": a,
            "test": test, "decision": hypothesis(test, a, dif, options), "warnings": warnings,
            "plots": {"histogram": histogram(dif), "qq": quantile_plot(dif), "box": box(dif),
                      "trajectories": list(zip(pre, post, strict=True))}}


def summarize_usability(records):
    vals = [row["value"] for row in records if row["value"] is not None]
    d = descriptive(vals)
    return {**d, "assigned": len(records), "incomplete": len(records)-len(vals),
            "ci95": mean_ci(vals) if len(vals) >= 3 and d["sd"] else None,
            "criterion_met": d["mean"] > 68 if vals else None, "histogram": histogram(vals, discrete=True)}


def summarize_latency(records):
    groups = {}
    for row in records:
        groups.setdefault((row["thermal"], row["load"]), []).append(row)
    results = []
    for (thermal, load), rows in sorted(groups.items()):
        times = [row["elapsed_ms"] for row in rows if row["status"] == "valid" and row["elapsed_ms"] is not None]
        count = Counter(row["status"] for row in rows)
        results.append({"thermal": thermal, "load": load, "requests": len(rows), "successful": len(times),
                        "rejected": count["rejected"], "errors": count["error"], "timeouts": count["timeout"],
                        "rejection_rate": count["rejected"]/len(rows), "availability": len(times)/len(rows),
                        "p95": float(np.quantile(times, .95, method="linear")) if times else None,
                        "valid_times": descriptive(times), "histogram": histogram(times)})
    return results


def summarize_technical(inputs):
    latest = inputs["cases"]
    cases = {row["codigo"]: row for row in latest}
    passed = sum(row["estado"] in {"passed", "institutional"} for row in latest)
    return {"release": inputs["release"], "planned": 18, "passed_local": passed,
            "tcrf_local": 100*passed/18 if latest else None, "institutional_validated": False,
            "cases": [{"codigo": f"CP-{i:02}", "estado": "unrecorded", **cases.get(f"CP-{i:02}", {})} for i in range(1, 19)],
            "latencies": summarize_latency(inputs["latencies"])}


def run(snapshot, options):
    rows = [row for row in snapshot["pairs"] if row["included"]]
    parameters = snapshot["cuts"]
    variables = {name: calculate_variable(rows, name, options, parameters.get(name)) for name in VARIABLES}
    raw = {name: variables[name]["test"]["p"] for name in MAIN}
    adjusted = holm(raw, family_size=4) if options["holm"] else dict.fromkeys(raw)
    for name, value in adjusted.items():
        variables[name]["p_holm"] = value
    excluded_scores = [row["pre_paar"] for row in snapshot["selection"] if not row["included"] and row["pre_paar"] is not None]
    supplemental = None
    if options["sensitivity"]:
        other = [row for row in snapshot["pairs"] if row["complementary"]]
        supplemental = {"n": len(other), "reason": snapshot["exception"], "variables": {
            key: {"pre": descriptive([r["pre"][key] for r in other]), "post": descriptive([r["post"][key] for r in other]),
                  "change": change([r["pre"][key] for r in other], [r["post"][key] for r in other])}
            for key in MAIN
        }}
    return {"variables": variables, "usage": summarize_usability(snapshot["sus"]),
            "technical": summarize_technical(snapshot["technical"]), "flow": snapshot["flow"],
            "loss_comparison": {"included": variables["paar"]["pre"], "excluded": descriptive(excluded_scores)},
            "supplemental": supplemental}
