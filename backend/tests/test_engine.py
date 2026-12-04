"""Golden tests: reference dataset TF-01 (Annexure C), the variants, and the 15.1 acceptance tests."""

from decimal import Decimal as D

import pytest

from apps.engine.calc import Ind, calculate, classify, ips, operational_readiness, rapid_screen

DIMS = ["SA", "G", "C", "E", "I", "V"]
WEIGHTS = dict(zip(DIMS, [D(15), D(20), D(20), D(20), D(10), D(15)]))
CRITICAL = {"D02-G", "D03-G", "D04-G", "D04-E", "D07-G", "D10-G", "D10-E"}
TF01 = {  # Exhibit 29
    "D01": [3, 2, 3, 2, 2, 2], "D02": [2, 1, 2, 2, 1, 2], "D03": [2, 1, 2, 1, 1, 2],
    "D04": [2, 1, 2, 1, 1, 2], "D05": [3, 2, 3, 3, 2, 3], "D06": [3, 2, 2, 2, 2, 2],
    "D07": [3, 1, 3, 3, 2, 2], "D08": [3, 2, 3, 3, 2, 3], "D09": [1, 1, 1, 1, 1, 1],
    "D10": [2, 1, 1, 1, 1, 2], "D11": [3, 3, 3, 3, 2, 3], "D12": [2, 2, 2, 2, 2, 2],
}
TARGETS = {  # Exhibit 30
    "D01": [3] * 6, "D02": [3, 3, 3, 3, 2, 3], "D03": [3] * 6, "D04": [3, 3, 3, 3, 2, 3],
    "D05": [3, 3, 3, 4, 3, 3], "D06": [3, 3, 3, 3, 2, 3], "D07": [3] * 6, "D08": [3] * 6,
    "D09": [2, 2, 2, 2, 3, 2], "D10": [3, 3, 2, 3, 3, 2], "D11": [3] * 6, "D12": [2] * 6,
}


def tf01(**over):
    out = []
    for d, row in TF01.items():
        for dim, s in zip(DIMS, row):
            code = f"{d}-{dim}"
            kw = dict(score=s, grade="B", target=TARGETS[d][DIMS.index(dim)])
            kw.update(over.get(code, {}))
            out.append(Ind(code, d, dim, WEIGHTS[dim], critical=code in CRITICAL, **kw))
    return out


GATES = {"G1": "pass", "G2": "pass", "G3": "pass", "G4": "pass", "G5": "conditional",
         "G6": "pass", "G7": "pass", "G8": "pass"}


def test_tf01_domain_scores():
    r = calculate(tf01())
    expected = {"D01": 47, "D02": 34, "D03": 30, "D04": 30, "D05": 54, "D06": 43, "D07": 47,
                "D08": 54, "D09": 20, "D10": 26, "D11": 58, "D12": 40}
    assert {d: v["score"] for d, v in r["domains"].items()} == {d: D(v) for d, v in expected.items()}


def test_tf01_enterprise_results():
    r = calculate(tf01(), gate_status=GATES)
    assert r["ehi"] == D("40.25") and r["coverage"] == 1
    assert r["arithmetic_class"] == "Developing"
    assert r["open_critical_gaps"] == sorted(CRITICAL)
    assert r["headline"] == "Vulnerable" and r["capped"]
    assert r["headline_display"] == "Vulnerable (capped — 7 critical gaps open; EHI 40.3)"
    assert r["rating_status"] == "final_eligible"
    assert r["fri"] == D(27) / D(70) * 100 and r["fri_status"] == "Not yet ready"
    assert r["total_gap"] == 57
    assert r["gap_by_domain"]["D03"] == 9 and r["gap_by_domain"]["D04"] == 8 and r["gap_by_domain"]["D10"] == 8


def test_variant_a_cap_lifts():
    over = {c: {"score": 2} for c in CRITICAL}
    r = calculate(tf01(**over))
    assert not r["capped"] and r["headline"] == r["arithmetic_class"]


def test_variant_b_unassessed_critical_suppresses_headline():
    r = calculate(tf01(**{"D03-G": {"score": None, "grade": None}}))
    assert r["suppressed"] and r["headline"] is None and r["coverage"] < 1
    assert "D03-G" in r["unassessed_critical"]


def test_variant_c_na_renormalises_and_keeps_full_coverage():
    r = calculate(tf01(**{"D08-C": {"na": True, "score": None, "grade": None}}))
    assert r["coverage"] == 1 and r["domains"]["D08"]["applicable"] == 5 and not r["suppressed"]


def test_acceptance_all_zero_and_all_five():
    for s, ehi, band in [(0, 0, "Critical"), (5, 100, "Transformational")]:
        inds = [Ind(f"D{d:02d}-{dim}", f"D{d:02d}", dim, WEIGHTS[dim], score=s, grade="A")
                for d in range(1, 13) for dim in DIMS]
        r = calculate(inds)
        assert r["ehi"] == ehi and r["headline"] == band


def test_acceptance_finance_and_missing_governance():
    fin = [3, 1, 2, 1, 2, 2]
    inds = [Ind(f"D03-{dim}", "D03", dim, WEIGHTS[dim], score=s, grade="B") for dim, s in zip(DIMS, fin)]
    r = calculate(inds)
    assert r["domains"]["D03"]["score"] == D(35) and classify(r["ehi"]) == "Vulnerable"
    inds[1] = Ind("D03-G", "D03", "G", WEIGHTS["G"], score=None)
    r = calculate(inds)
    assert r["domains"]["D03"]["coverage"] == D("0.8") and r["domains"]["D03"]["score"] is not None


def test_acceptance_all_na_gives_no_rating():
    r = calculate([Ind("D01-SA", "D01", "SA", D(15), na=True)])
    assert r["status"] == "not_assessed"


@pytest.mark.parametrize("v,band", [("19.999999999", "Critical"), ("20.0", "Vulnerable"),
                                    ("40.0", "Developing"), ("39.9999999999", "Developing")])
def test_boundaries_use_decimal_and_lower_inclusive(v, band):
    assert classify(D(v)) == band


def test_grade_d_is_not_a_score():
    r = calculate(tf01(**{"D01-SA": {"grade": "D"}}))
    assert r["domains"]["D01"]["scored"] == 5


def test_ips_and_override():
    ok = {k: 5 for k in ("strategic", "stakeholder", "urgency", "feasibility", "dependency", "risk", "value")}
    assert ips(ok)["score"] == 100 and ips(ok)["priority"] == "P1"
    low = {k: 1 for k in ok}
    assert ips(low)["score"] == 20 and ips(low)["priority"] == "P4"
    assert ips(low, override=True)["priority"] == "P1"
    assert ips({**ok, "risk": None})["blocked"]


def test_rapid_screen_has_no_classification():
    r = rapid_screen(tf01())
    assert r["classification"] is None and r["label"] == "indicative"


def test_operational_readiness():
    s = {k: 2 for k in "abcdef"}
    assert operational_readiness(s, False) == "Ready"
    assert operational_readiness({**s, "a": 1}, False) == "Ready with conditions"
    assert operational_readiness(s, True) == "Not ready"
