"""Robustness test, movement since the last assessment, assessor-authored risks, evidence requests, report sections."""
from decimal import Decimal as D

import pytest
from apps.engine import calc
from tests.conftest import api, score_all

pytestmark = pytest.mark.django_db
DIMS = ["SA", "G", "C", "E", "I", "V"]
W = dict(zip(DIMS, [15, 20, 20, 20, 10, 15]))


def _inds(grid, crit=(), grade="B", provisional=()):
    out = []
    for d, row in grid.items():
        for k, s in zip(DIMS, row):
            c = f"{d}-{k}"
            out.append(calc.Ind(code=c, domain=d, dimension=k, weight=D(W[k]), critical=c in crit, score=s,
                                grade=(("C" if c in provisional else grade) if s is not None else "D")))
    return out


GRID = {"P01": [1, 1, 2, 1, 2, 1], "P02": [2, 1, 1, 1, 1, None], "P03": [1, 1, 2, 2, 1, 1], "P04": [2, 1, 2, 1, 1, 1]}


def test_sensitivity_says_whether_unscored_indicators_could_change_the_class():
    r = calc.calculate(_inds(GRID), fri_codes=[])
    sv = r["sensitivity"]
    assert sv["unscored"] == ["P02-V"] and [x["level"] for x in sv["scenarios"]] == [0, 1, 2, 3, 4, 5]
    assert sv["holds"] is True and sv["range"][0] < sv["baseline"] < sv["range"][1]
    # one heavy unscored indicator in a tiny model can swing the class
    swing = calc.calculate([calc.Ind("A-SA", "A", "SA", D(15), score=None), calc.Ind("A-G", "A", "G", D(20), score=1, grade="B")], fri_codes=[])
    assert swing["sensitivity"]["holds"] is False and swing["sensitivity"]["meaningful"] is False  # 43% of the weight unscored
    assert sv["meaningful"] is True  # 2.5% of the weight


def test_no_sensitivity_when_everything_is_scored_and_empty_fri_codes_do_not_crash():
    full = {"P01": [1, 1, 2, 1, 2, 1]}
    r = calc.calculate(_inds(full), fri_codes=[])
    assert r["sensitivity"] is None and r["fri"] is None


def test_sensitivity_does_not_change_the_headline_numbers():
    inds = _inds(GRID)
    with_it = calc.calculate(inds, fri_codes=[])
    without = calc.calculate(inds, fri_codes=[], _sensitivity=False)
    assert with_it["ehi"] == without["ehi"] and with_it["headline"] == without["headline"]


def test_provisional_critical_gaps_are_listed_but_do_not_trigger_the_cap():
    r = calc.calculate(_inds(GRID, crit={"P03-G", "P04-G"}, provisional={"P03-G"}), fri_codes=[])
    assert r["provisional_critical_gaps"] == ["P03-G"]
    assert r["open_critical_gaps"] == ["P04-G"]  # Grade B counts, Grade C does not


def test_maturity_profile_counts_levels_and_dimension_means():
    p = calc.calculate(_inds(GRID), fri_codes=[])["profile"]
    assert p["scored"] == 23 and sum(p["levels"].values()) == 23
    assert p["dimension_means"]["V"] == D(3) / 3


# ------------------------------------------------------------------ API
def u(eng, tail):
    return f"/api/engagements/{eng['id']}/{tail}"


def test_authored_risk_crud_roles_and_rating(world, eng):
    a = api(world.assessor)
    r = a.post(u(eng, "authored-risks/"), {"title": "Circulated register leaks IDs", "likelihood": 5, "impact": 4, "owner": "PM",
                                           "due_date": "2027-01-15", "mitigation": "Withdraw it", "indicator_code": "D02-G"}, format="json")
    assert r.status_code == 201, r.content
    risk = r.json()
    assert (risk["score"], risk["level"], risk["status"]) == (20, "Critical", "open")
    assert api(world.reviewer).post(u(eng, "authored-risks/"), {"title": "x", "likelihood": 1, "impact": 1}, format="json").status_code == 403
    assert a.post(u(eng, "authored-risks/"), {"title": "x", "likelihood": 6, "impact": 1}, format="json").status_code == 400
    assert a.post(u(eng, "authored-risks/"), {"title": "x", "likelihood": 2, "impact": 2, "indicator_code": "ZZ-9"}, format="json").status_code == 400
    p = a.patch(u(eng, f"authored-risks/{risk['id']}/"), {"status": "closed", "impact": 2}, format="json").json()
    assert p["score"] == 10 and p["status"] == "closed"
    assert [x["id"] for x in a.get(u(eng, "authored-risks/")).json()["risks"]] == [risk["id"]]
    assert api(world.viewer).get(u(eng, "authored-risks/")).status_code in (403, 404)
    assert a.delete(u(eng, f"authored-risks/{risk['id']}/")).status_code == 204


def test_evidence_requests_show_which_indicators_they_would_settle(world, eng):
    a = api(world.assessor)
    a.put(u(eng, "responses/D03-G/"), {"score": 1, "grade": "C", "rationale": "self-declared"}, format="json")
    r = a.post(u(eng, "evidence-requests/"), {"description": "Bank statements, last 6 months", "indicator_codes": ["D03-G", "D01-SA"],
                                              "requested_from": "Owner", "due_date": "2027-01-15"}, format="json")
    assert r.status_code == 201, r.content
    body = r.json()
    assert body["unlocks"] == ["D03-G", "D01-SA"] or set(body["unlocks"]) == {"D03-G", "D01-SA"}  # both unscored or Grade C
    assert a.post(u(eng, "evidence-requests/"), {"description": "y", "indicator_codes": ["NOPE-1"]}, format="json").status_code == 400
    done = a.patch(u(eng, f"evidence-requests/{body['id']}/"), {"status": "received"}, format="json").json()
    assert done["status"] == "received"
    assert api(world.reviewer).post(u(eng, "evidence-requests/"), {"description": "z"}, format="json").status_code == 403


def test_movement_compares_with_the_previous_round_and_never_changes_scores(world, eng):
    from apps.assessments.models import Engagement
    score_all(world.assessor, eng["id"])
    Engagement.objects.filter(pk=eng["id"]).update(enterprise_ref="E-26-000001-1")
    assert api(world.lead).get(u(eng, "movement/")).json() == {"movement": None}  # nothing earlier yet
    from tests.test_assessments import _approve
    assert _approve(world, eng["id"]).status_code == 200
    r2 = api(world.lead).post("/api/engagements/", {"name": "Acme round 2", "client": world.client.pk, "tier": 2, "segments": ["S2"],
                                                      "fte": 30, "turnover_zar": "800000", "enterprise_ref": "E-26-000001-1"}, format="json")
    assert r2.status_code == 201, r2.content
    e2 = r2.json()
    Engagement.objects.filter(pk=e2["id"]).update(enterprise_ref="E-26-000001-1")
    score_all(world.assessor, e2["id"], over={"D03-G": {"score": 4}})
    m = api(world.lead).get(u(e2, "movement/")).json()["movement"]
    assert m["baseline"]["reference"] == Engagement.objects.get(pk=eng["id"]).reference
    assert any(c["code"] == "D03-G" and c["direction"] == "up" for c in m["changes"])
    assert m["delta"] is not None and m["delta"] > 0
    assert m["summary"]["up"] >= 1 and m["summary"]["down"] == 0
    h = m["history"]  # trend: the earlier approved round, then the live value
    assert [x["label"] for x in h] == [Engagement.objects.get(pk=eng["id"]).reference, "Now"]
    assert h[0]["ehi"] == m["ehi_before"] and h[1]["ehi"] == m["ehi_now"]


def test_reports_carry_the_new_sections(world, eng):
    from apps.reports import builder
    from tests.test_assessments import _approve
    score_all(world.assessor, eng["id"], over={"D02-V": {"score": None, "grade": ""}})
    a = api(world.assessor)
    a.post(u(eng, "authored-risks/"), {"title": "No steering forum", "likelihood": 5, "impact": 3, "owner": "EWASA"}, format="json")
    a.post(u(eng, "evidence-requests/"), {"description": "Signed agreement", "indicator_codes": ["D02-V"], "requested_from": "Client"}, format="json")
    assert _approve(world, eng["id"]).status_code == 200
    from apps.assessments.models import Snapshot
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    assert data["authored_risks"][0]["level"] == "High" and data["evidence_requests"][0]["status"] == "open"
    def heads(doc): return [b["text"] for b in doc.blocks if b["t"] in ("h1", "h2")]
    full = heads(builder.full_report(data, False))
    assert "Assumptions and limitations" in full and "Evidence still required" in full
    assert "How firm is this rating?" in full
    risk = heads(builder.risk_report(data, False))
    assert "Risks added by the assessment team" in risk
    old = {k: v for k, v in data.items() if k not in ("authored_risks", "evidence_requests", "movement")}
    old["calc"] = {k: v for k, v in data["calc"].items() if k not in ("sensitivity", "profile", "provisional_critical_gaps")}
    builder.full_report(old, False); builder.risk_report(old, False); builder.technical_annexure(old, False)  # older snapshots still render
