import pytest

from apps.delivery.models import Beneficiary, LockedBaseline, Reassessment
from tests.conftest import api, attach_evidence, score_all
from tests.test_engine import CRITICAL

pytestmark = pytest.mark.django_db
RATINGS = {"ips_strategic": 4, "ips_stakeholder": 3, "ips_urgency": 5, "ips_feasibility": 3, "ips_dependency": 3,
           "ips_risk": 5, "ips_value": 4}


def url(eng, tail):
    return f"/api/engagements/{eng['id']}/{tail}"


def approve_flow(world, eng):
    api(world.assessor).post(url(eng, "transition/"), {"to": "submitted"}, format="json")
    api(world.reviewer).post(url(eng, "transition/"), {"to": "technical_review"}, format="json")
    return api(world.reviewer).post(url(eng, "transition/"), {"to": "approved"}, format="json")


def test_recommend_generates_p1_containment_for_every_open_critical_gap(world, eng):
    score_all(world.assessor, eng["id"])
    made = api(world.assessor).post(url(eng, "recommend/")).json()
    contain = [i for i in made if i["kind"] == "containment"]
    assert {i["indicator_code"] for i in contain} == CRITICAL  # at least seven P1 interventions (Annexure C)
    assert all(i["priority"] == "P1" and i["override_p1"] and i["containment_action"] for i in contain)
    assert all(i["vcam_stage"] in (2, 3, 4, 5) for i in made)  # every intervention carries a VCAM tag
    assert api(world.assessor).post(url(eng, "recommend/")).json() == []  # idempotent


def test_weak_evidence_means_investigate_not_recommend(world, eng):
    score_all(world.assessor, eng["id"], {"D09-SA": {"score": 1, "grade": "C"}})
    made = api(world.assessor).post(url(eng, "recommend/")).json()
    row = next(i for i in made if i["indicator_code"] == "D09-SA")
    assert row["kind"] == "investigate" and "Investigate D09-SA" in row["action"]


def test_stage_4_equipment_waits_for_competency_and_a_stage_3_plan(world, eng):
    score_all(world.assessor, eng["id"], {c: {"score": 2} for c in CRITICAL})
    r = api(world.assessor).post(url(eng, "interventions/"), {"action": "Buy a baler", "vcam_stage": 4,
                                                              "equipment_risk": True}, format="json")
    assert r.status_code == 201 and len(r.json()["sequencing_blockers"]) == 2
    blocked = api(world.lead).post(url(eng, f"interventions/{r.json()['id']}/decide/"), {"status": "approved"}, format="json")
    assert blocked.status_code == 400 and "blockers" in blocked.json()


def test_manual_intervention_needs_a_stage_and_stage_change_needs_a_reason(world, eng):
    c = api(world.assessor)
    assert c.post(url(eng, "interventions/"), {"action": "x"}, format="json").status_code == 400
    iv = c.post(url(eng, "interventions/"), {"action": "Train", "vcam_stage": 2}, format="json").json()
    assert c.patch(url(eng, f"interventions/{iv['id']}/"), {"vcam_stage": 3}, format="json").status_code == 400
    ok = c.patch(url(eng, f"interventions/{iv['id']}/"), {"vcam_stage": 3, "vcam_reason": "Plan first", **RATINGS}, format="json").json()
    assert ok["vcam_stage"] == 3 and ok["ips_score"] == "82.00" and ok["priority"] == "P1"
    missing = c.patch(url(eng, f"interventions/{iv['id']}/"), {"ips_risk": None}, format="json").json()
    assert missing["ips_score"] is None  # a missing rating blocks the IPS


def test_rejecting_needs_a_reason(world, eng):
    iv = api(world.assessor).post(url(eng, "interventions/"), {"action": "Train", "vcam_stage": 2}, format="json").json()
    assert api(world.lead).post(url(eng, f"interventions/{iv['id']}/decide/"), {"status": "rejected"}, format="json").status_code == 400
    assert api(world.lead).post(url(eng, f"interventions/{iv['id']}/decide/"),
                                {"status": "rejected", "reason": "Not needed"}, format="json").status_code == 200


def test_root_cause_needs_the_full_chain_and_a_reviewer(world, eng):
    f = api(world.assessor).post(url(eng, "findings/"), {"title": "Cash", "symptom": "Untraceable cash", "indicator_codes": ["D03-G"]},
                                 format="json").json()
    c = api(world.assessor)
    cz = c.post(url(eng, f"findings/{f['id']}/causes/"), {"hypothesis": "No cash-up"}, format="json").json()
    assert c.patch(url(eng, f"findings/{f['id']}/causes/{cz['id']}/"), {"status": "validated"}, format="json").status_code == 400
    full = {"supporting": "Slips missing", "validation_test": "Compare slips to cash-ups", "validation_result": "Gap of 9%",
            "status": "validated"}
    assert c.patch(url(eng, f"findings/{f['id']}/causes/{cz['id']}/"), full, format="json").status_code == 403  # assessor cannot validate
    assert api(world.lead).patch(url(eng, f"findings/{f['id']}/causes/{cz['id']}/"), full, format="json").json()["status"] == "validated"


def test_management_response_rules(world, eng):
    score_all(world.assessor, eng["id"])
    f = api(world.assessor).post(url(eng, "findings/"), {"title": "Scales", "symptom": "Uncalibrated", "shared": True}, format="json").json()
    cc = api(world.contributor)
    assert cc.post(url(eng, f"findings/{f['id']}/responses/"), {"stance": "agree", "text": "Yes"}, format="json").status_code == 404  # not approved yet
    approve_flow(world, eng)
    r = cc.post(url(eng, f"findings/{f['id']}/responses/"), {"stance": "partial", "text": "Fixed in March", "committed_action": "Calibrate",
                                                              "owner": "Sam", "due_date": "2027-02-01"}, format="json")
    assert r.status_code == 201 and r.json()["version"] == 1
    assert cc.post(url(eng, f"findings/{f['id']}/responses/"), {"stance": "agree", "text": "Updated"}, format="json").json()["version"] == 2
    assert cc.patch(url(eng, f"findings/{f['id']}/"), {"title": "hack"}, format="json").status_code in (403, 404)  # cannot edit findings
    assert api(world.viewer).post(url(eng, f"findings/{f['id']}/responses/"), {"stance": "agree", "text": "x"}, format="json").status_code == 403
    listed = cc.get(url(eng, "findings/")).json()
    assert listed[0]["responses"][1]["text"] == "Updated" and listed[0]["causes"] == []
    rv = api(world.reviewer).post(url(eng, f"findings/{f['id']}/responses/{r.json()['id']}/review/"), {"review": "queried"}, format="json")
    assert rv.status_code == 400  # reason required
    # the management response never changes scores
    assert api(world.lead).get(url(eng, "calculate/")).json()["ehi"] == "40.25"


def test_kpi_series_does_not_interpolate_missing_periods(world, eng):
    c = api(world.assessor)
    for p, v in (("2026-01-01", 10), ("2026-03-01", 14)):
        assert c.post(url(eng, "kpis/"), {"kpi": "recovery_rate", "period": p, "actual": v, "target": 20}, format="json").status_code == 201
    series = c.get(url(eng, "kpis/")).json()["series"]["recovery_rate"]
    assert [p["missing"] for p in series] == [False, True, False] and series[1]["actual"] is None


def test_material_flow_variance_and_imports_are_idempotent_and_explicit(world, eng):
    c = api(world.assessor)
    row = {"period": "2026-02-01", "material": "pet", "tonnes_in": "10", "tonnes_out": "7", "residue": "1", "stock_open": "0", "stock_close": "2"}
    assert c.post(url(eng, "flow/"), row, format="json").json()["variance"] == "0"  # balances exactly
    payload = {"schema_version": "1", "rows": [{**row, "tonnes_in": "20"}]}
    assert c.post(f"/api/imports/validate/{eng['id']}/", {"kind": "material_flow", "payload": {**payload, "schema_version": "9"}},
                  format="json").json()["errors"][0]["field"] == "schema_version"
    first = c.post(f"/api/imports/commit/{eng['id']}/", {"kind": "material_flow", "payload": payload, "idempotency_key": "k1"}, format="json")
    assert first.status_code == 400 and "conflicts" in first.json()  # existing period needs an explicit decision
    ok = c.post(f"/api/imports/commit/{eng['id']}/", {"kind": "material_flow", "payload": payload, "idempotency_key": "k2",
                                                      "resolution": "overwrite"}, format="json")
    assert ok.status_code == 200
    again = c.post(f"/api/imports/commit/{eng['id']}/", {"kind": "material_flow", "payload": payload, "idempotency_key": "k2"}, format="json")
    assert again.json()["status"] == "committed"
    bad = c.post(f"/api/imports/commit/{eng['id']}/", {"kind": "kpi", "payload": {"schema_version": "1", "rows": [{"kpi": "nope", "period": "2026-01-01", "actual": "1"}]},
                                                      "idempotency_key": "k3"}, format="json")
    assert bad.status_code == 422


def test_edp_baseline_lock_and_reassessment_schedule(world, eng):
    score_all(world.assessor, eng["id"])
    c = api(world.assessor)
    c.post(url(eng, "kpis/"), {"kpi": "recovery_rate", "period": "2026-01-01", "actual": 10, "baseline": 10}, format="json")
    api(world.assessor).post(url(eng, "recommend/"))
    approve_flow(world, eng)
    plan = api(world.lead).post(url(eng, "plans/")).json()
    assert plan["version"] == 1 and plan["status"] == "draft"
    api(world.lead).post(url(eng, f"plans/{plan['id']}/approve/"))
    assert Reassessment.objects.filter(engagement_id=eng["id"]).count() == 4
    base = LockedBaseline.objects.get(engagement_id=eng["id"])
    assert base.data["kpi_baselines"]["recovery_rate"] == "10.0000"
    with pytest.raises(ValueError):
        base.data = {}
        base.save()
    with pytest.raises(ValueError):
        base.delete()


def _answered(eng, ben, submitted=True):
    from datetime import timedelta

    from django.utils import timezone

    from apps.assessments.models import Engagement
    from apps.questionnaire.models import Invitation, ResponseSet

    e = Engagement.objects.get(pk=eng["id"])
    inv = Invitation.objects.create(engagement=e, beneficiary=ben, channel="email", destination="a@b.co",
                                    token_hash=f"t{ben.pk}", code_hash="c", code_expires=timezone.now() + timedelta(days=7))
    ResponseSet.objects.create(invitation=inv, status="submitted" if submitted else "in_progress")


def test_cohort_counts_only_people_who_answered_and_withholds_below_the_minimum(world, eng):
    c = api(world.assessor)
    mk = lambda n, prof: Beneficiary.objects.get(pk=c.post(url(eng, "beneficiaries/"), {"full_name": n, "profile": prof}, format="json").json()["id"])
    for i in range(3):
        _answered(eng, mk(f"P{i}", {"gender": "female"}))
    p = api(world.lead).get("/api/portfolio/").json()
    assert p["beneficiaries"]["withheld"] is True and p["beneficiaries"]["total"] is None
    for i in range(3):
        _answered(eng, mk(f"Q{i}", {"gender": "female", "age_band": "18-24"}))
    for i in range(10):  # invited or half-way: must not count
        mk(f"silent{i}", {})
        _answered(eng, mk(f"half{i}", {"gender": "male"}), submitted=False)
    p = api(world.lead).get("/api/portfolio/").json()["beneficiaries"]
    assert p["withheld"] is False and p["total"] == 6 and p["gender"] == {"female": 6}
    assert Beneficiary.objects.first().reference.startswith("P-")


def test_funding_handoff_is_idempotent_and_only_for_approved(world, eng):
    score_all(world.assessor, eng["id"])
    first = api(world.lead).post(f"/api/funding/handoff/{eng['id']}/", {}, format="json", HTTP_IDEMPOTENCY_KEY="h1")
    assert first.status_code == 400
    approve_flow(world, eng)
    a = api(world.lead).post(f"/api/funding/handoff/{eng['id']}/", {}, format="json", HTTP_IDEMPOTENCY_KEY="h1")
    b = api(world.lead).post(f"/api/funding/handoff/{eng['id']}/", {}, format="json", HTTP_IDEMPOTENCY_KEY="h1")
    assert a.status_code == 201 and a.json() == b.json() and a.json()["fri_status"] == "Not yet ready"


def test_delivery_quality_gates_flag_incomplete_approved_interventions(world, eng):
    score_all(world.assessor, eng["id"], {c: {"score": 2} for c in CRITICAL})
    iv = api(world.assessor).post(url(eng, "interventions/"), {"action": "Fix", "vcam_stage": 2, **RATINGS}, format="json").json()
    api(world.lead).post(url(eng, f"interventions/{iv['id']}/decide/"), {"status": "approved"}, format="json")
    msgs = [b["message"] for b in api(world.lead).get(url(eng, "blockers/")).json()]
    assert any("lacks owner" in m for m in msgs)
