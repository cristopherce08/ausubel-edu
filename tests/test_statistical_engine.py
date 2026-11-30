from math import sqrt
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"backend"))
from app.research.analysis import engine


OPTIONS = {"method":"auto", "wilcoxon":"auto", "continuity":True, "holm":True, "sensitivity":False}


def rows(pre, post):
    return [{"pre":{"paar":p}, "post":{"paar":q}} for p,q in zip(pre, post, strict=True)]


def test_ae01_descriptives_and_quartiles():
    report = engine.descriptive([1, 2, 4, 8])
    assert report == {"n":4, "mean":3.75, "median":3., "sd":sqrt(28.75/3), "variance":28.75/3,
                      "min":1., "max":8., "q1":1.75, "q3":5., "iqr":3.25}
    assert engine.descriptive([])["mean"] is None
    assert engine.descriptive([8])["sd"] is None


def test_ae02_frequency_edges_and_transitions():
    levels = engine.level_tables([55, 56, 88, 89], [56, 55, 89, 120], (55,88))
    assert levels["transition"] == [[0,1,0],[1,0,1],[0,0,1]]
    assert levels["pre"][1] == {"count":2, "percent":50}
    assert levels["post"][2] == {"count":2, "percent":50}
    assert engine.level_tables([8],[9],None) is None
    assert engine.level_tables([],[],(55,88))["post"][0]["percent"] is None


def test_ae03_shapiro_normality_on_differences():
    a = engine.assumptions([-2,-1,0,1,2])
    assert a["state"] == "not_rejected" and a["w"] == pytest.approx(.9867621552, abs=1e-9)
    b = engine.assumptions([0,0,0,0,0,0,15])
    assert b["p"] < .05 and b["state"] == "rejected"
    assert b["asymmetric"] and b["outliers"] == 1
    assert engine.box([0,0,0,0,0,0,15])["outliers"] == [15.]
    assert len(engine.quantile_plot([-2,-1,0,1,2])) == 5
    assert engine.assumptions([1,1,1])["state"] == "constant"
    assert engine.assumptions([1,2])["state"] == "insufficient"


def test_ae04_paired_t_and_cohen_independent_reference():
    result = engine.paired_t([1,2,3,4,5])
    assert result["statistic"] == pytest.approx(3/sqrt(.5))
    assert result["df"] == 4
    assert result["p"] == pytest.approx(0.01323559956)
    assert result["ci95"] == pytest.approx([3-2.7764451052*sqrt(.5), 3+2.7764451052*sqrt(.5)])
    assert result["effect"]["value"] == pytest.approx(3/sqrt(2.5))
    assert engine.paired_t([-1,-2,-3,-4,-5])["effect"]["value"] < 0
    assert engine.paired_t([1,1,1])["p"] is None


@pytest.mark.parametrize(("direction", "decision"), [(1,"favorable"),(-1,"unfavorable"),(0,"not_calculable")])
def test_ae05_hypothesis_sign(direction, decision):
    item = engine.calculate_variable(rows([60]*5,[60+value*direction for value in range(1,6)]), "paar", OPTIONS,(55,88))
    assert item["decision"] == decision


def test_ae06_wilcoxon_exact_ties_and_zeros():
    all_up = engine.wilcoxon([1,1,1,0])
    assert (all_up["n"], all_up["n_nonzero"], all_up["zeros"], all_up["ties"]) == (4,3,1,3)
    assert all_up["positive_ranks"] == 6 and all_up["statistic"] == 0
    assert all_up["p"] == .25 and all_up["p_method"] == "exact_conditional"
    assert all_up["z"] is None and all_up["effect"]["value"] is None
    assert engine.wilcoxon([1,1,-1,0])["p"] == 1
    assert engine.wilcoxon([0]*8)["p"] is None
    assert engine.wilcoxon([1,2,0])["p"] is None


def test_ae07_wilcoxon_asymptotic_and_r_zero_rule():
    values = [0,0,1,2,3,4,5,6]
    item = engine.wilcoxon(values,method="asymptotic")
    z = -(10.5-.5)/sqrt(22.75)
    assert item["z"] == pytest.approx(z)
    assert item["effect"]["value"] == pytest.approx(abs(z)/sqrt(6))
    assert item["effect"]["denominator_n"] == 6
    assert item["continuity_correction"] and item["p_method"] == "asymptotic"


def test_ae08_relative_change_holm_and_edge_p_values():
    assert engine.change([10,20],[15,21]) == {"absolute":3., "percent":20.}
    assert engine.change([0,0],[1,2])["percent"] is None
    assert engine.holm({"hg":.001, "he1":.04, "he2":.03, "he3":None},family_size=4) == {
        "hg":.004, "he2":.09, "he1":.09, "he3":None,
    }
    synthetic={"method":"paired_t","p":.05}
    assert engine.hypothesis(synthetic,{"outliers":0, "asymmetric":False, "state":"not_rejected"},
                             [1,2,3],OPTIONS) == "not_rejected"
    assert engine.calculate_variable(rows([30,30],[50,60]),"paar",OPTIONS,(55,88))["decision"] == "insufficient"


def test_ae09_sus_and_latency_denominators():
    sus = engine.summarize_usability([{"value":40},{"value":68},{"value":96},{"value":None}])
    assert sus["mean"] == 68 and sus["criterion_met"] is False and sus["incomplete"] == 1
    records = [{"thermal":"cold","load":"concurrent","status":name,"elapsed_ms":ms}
               for name,ms in [("valid",3003),("valid",4000),("rejected",350),("error",200),("timeout",None)]]
    run = engine.summarize_latency(records)[0]
    assert run["requests"] == 5 and run["availability"] == .4
    assert run["valid_times"]["mean"] == 3501.5 and run["p95"] == pytest.approx(3950.15)
    assert run["rejected"] == run["errors"] == run["timeouts"] == 1


def test_ae10_asymmetry_flags_without_elimination():
    pre=[60]*8
    post=[60]*7+[92]
    result=engine.calculate_variable(rows(pre,post),"paar",OPTIONS,(55,88))
    assert result["difference"]["n"] == 8
    assert "outliers_retained" in result["warnings"]
    assert result["test"]["method"] == "wilcoxon"
    assert result["decision"] == "not_calculable"


def test_ae15_wilcoxon_decisions_asymmetry_and_sensitivity():
    asym = engine.calculate_variable(rows([60]*8, [61,61,61,61,61,61,61,95]), "paar", OPTIONS, (55,88))
    assert asym["test"]["method"] == "wilcoxon"
    assert asym["assumptions"]["asymmetric"] is True
    assert "asymmetry_review" in asym["warnings"]
    assert asym["test"]["p"] is not None
    assert asym["decision"] == "assumptions_review"

    bimodal_up = engine.calculate_variable(rows([60]*8, [61,61,61,61,70,70,70,70]), "paar", OPTIONS, (55,88))
    assert bimodal_up["assumptions"]["state"] == "rejected"
    assert not bimodal_up["assumptions"]["asymmetric"] and not bimodal_up["assumptions"]["outliers"]
    assert bimodal_up["test"]["method"] == "wilcoxon"
    assert bimodal_up["test"]["p"] < 0.05
    assert bimodal_up["decision"] == "favorable"

    bimodal_down = engine.calculate_variable(rows([80]*8, [79,79,79,79,70,70,70,70]), "paar", OPTIONS, (55,88))
    assert bimodal_down["decision"] == "unfavorable"

    forced_t = engine.calculate_variable(rows([60]*8, [61,61,61,61,70,70,70,70]), "paar",
                                         {**OPTIONS, "method": "t"}, (55,88))
    assert forced_t["test"]["method"] == "paired_t"
    assert forced_t["decision"] == "assumptions_review"

    full_snapshot = {
        "pairs": [
            {"included": True, "complementary": True,
             "pre": {k: 60 for k in engine.VARIABLES}, "post": {k: 62 for k in engine.VARIABLES}},
            {"included": True, "complementary": True,
             "pre": {k: 62 for k in engine.VARIABLES}, "post": {k: 64 for k in engine.VARIABLES}},
            {"included": True, "complementary": True,
             "pre": {k: 64 for k in engine.VARIABLES}, "post": {k: 66 for k in engine.VARIABLES}},
            {"included": False, "complementary": True,
             "pre": {k: 58 for k in engine.VARIABLES}, "post": {k: 63 for k in engine.VARIABLES}},
        ],
        "selection": [{"included": False, "pre_paar": 58}],
        "cuts": {"paar": (55, 88)},
        "sus": [],
        "technical": {"release": None, "cases": [], "latencies": []},
        "flow": {"included": 3},
        "exception": {"cancelled_slots": [12]},
    }
    res = engine.run(full_snapshot, {**OPTIONS, "sensitivity": True})
    assert res["supplemental"]["n"] == 4
    assert res["supplemental"]["variables"]["paar"]["change"]["absolute"] == 2.75
    assert res["loss_comparison"]["excluded"]["mean"] == 58.0


def test_ae16_decision_guards_and_asymptotic_warnings():
    # Disparidad entre p bilateral y |Z| > 1.96 solicita revisión metodológica
    discrepant = {"method": "wilcoxon", "p": 0.048, "z": 1.94, "p_method": "asymptotic",
                  "n_nonzero": 25, "positive_ranks": 200, "negative_ranks": 125, "p_z_discrepancy": True}
    assert engine.hypothesis(discrepant, {"outliers": 0, "asymmetric": False, "state": "rejected"},
                             [1]*25, OPTIONS) == "method_review"

    # Aproximación asintótica con menos de 20 pares distintos de cero obliga a revisar supuestos
    small_asymp = engine.calculate_variable(rows([60]*8, [61,61,61,61,70,70,70,70]), "paar",
                                            {**OPTIONS, "wilcoxon": "asymptotic"}, (55,88))
    assert "small_asymptotic_sample" in small_asymp["warnings"]
    assert small_asymp["decision"] == "assumptions_review"
