"""Governance pack: planned deliverables, design risks against evidence, decisions and cadence."""
from apps.assessments.models import Snapshot
from tests.conftest import api, score_all
from tests.test_assessments import _approve


def u(eng, tail):
    return f"/api/engagements/{eng['id']}/{tail}"


def test_governance_items_crud_status_rules_and_roles(world, eng):
    a = api(world.assessor)
    r = a.post(u(eng, "governance/"), {"kind": "design_risk", "title": "Procurement delays", "reference": "High",
                                       "detail": "Supplier SLAs and tracking", "evidence_note": "No SLA seen"}, format="json")
    assert r.status_code == 201, r.content
    risk = r.json()
    assert risk["status"] == "unverified"
    assert a.post(u(eng, "governance/"), {"kind": "bogus", "title": "x"}, format="json").status_code == 400
    assert a.patch(u(eng, f"governance/{risk['id']}/"), {"status": "approved"}, format="json").status_code == 400  # wrong kind of status
    assert a.patch(u(eng, f"governance/{risk['id']}/"), {"kind": "decision"}, format="json").status_code == 400
    assert a.patch(u(eng, f"governance/{risk['id']}/"), {"status": "not_in_place"}, format="json").json()["status_label"] == "Not in place"
    d = a.post(u(eng, "governance/"), {"kind": "decision", "title": "Continue with conditions", "reference": "P10-G",
                                       "due_date": "2020-01-01"}, format="json").json()
    assert d["status"] == "pending" and d["overdue"] is True and d["decided_on"] == ""
    done = a.patch(u(eng, f"governance/{d['id']}/"), {"status": "approved"}, format="json").json()
    assert done["decided_on"] and done["overdue"] is False
    assert api(world.reviewer).post(u(eng, "governance/"), {"kind": "cadence", "title": "x"}, format="json").status_code == 403
    pack = a.get(u(eng, "governance/")).json()
    assert pack["summary"]["decision"] == {"total": 1, "settled": 1} and pack["summary"]["design_risk"] == {"total": 1, "settled": 0}
    assert a.delete(u(eng, f"governance/{risk['id']}/")).status_code == 204


def test_governance_pack_reaches_the_snapshot_and_report(world, eng):
    from apps.reports import builder
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    a.post(u(eng, "governance/"), {"kind": "deliverable", "title": "Inception report and workplan"}, format="json")
    a.post(u(eng, "governance/"), {"kind": "cadence", "title": "Steering committee", "reference": "Monthly", "owner": "Client + SCM"}, format="json")
    a.post(u(eng, "governance/"), {"kind": "decision", "title": "Approve results framework", "reference": "P01-SA"}, format="json")
    assert _approve(world, eng["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    assert data["governance"]["summary"]["deliverable"]["total"] == 1
    heads = [b["text"] for b in builder.full_report(data, False).blocks if b["t"] in ("h1", "h2")]
    assert "Governance pack" in heads and "Decision sheet" in heads
    old = {k: v for k, v in data.items() if k != "governance"}
    builder.full_report(old, False)  # older snapshots still render


def test_stakeholders_carry_a_role_per_action_and_gaps_are_flagged(world, eng):
    from apps.delivery.models import Intervention
    from apps.reports import builder
    a = api(world.assessor)
    iv = Intervention.objects.create(engagement_id=eng["id"], kind="manual", action="Obtain the municipal waste permit", status="approved", priority="P1", vcam_stage=2)
    s1 = a.post(u(eng, "governance/"), {"kind": "stakeholder", "title": "Greater Letaba Municipality", "reference": "Municipality",
                                        "detail": "Issues the permit"}, format="json").json()
    assert s1["status"] == "not_engaged" and s1["responsibilities"] == []
    s2 = a.post(u(eng, "governance/"), {"kind": "stakeholder", "title": "Hub owner", "reference": "Enterprise"}, format="json").json()
    url = lambda x: u(eng, f"governance/{x['id']}/")
    assert a.patch(url(s1), {"responsibilities": [{"intervention": iv.pk, "role": "C"}]}, format="json").status_code == 200
    assert a.get(u(eng, "governance/")).json()["responsibility_gaps"][0]["problem"] == "No one is accountable"
    assert a.patch(url(s2), {"responsibilities": [{"intervention": iv.pk, "role": "A"}]}, format="json").status_code == 200
    pack = a.get(u(eng, "governance/")).json()
    assert pack["responsibility_gaps"] == [] and pack["stakeholder"][1]["responsibilities"][0]["action"] == "Obtain the municipal waste permit"
    # a second accountable party is a gap again
    a.patch(url(s1), {"responsibilities": [{"intervention": iv.pk, "role": "A"}]}, format="json")
    assert a.get(u(eng, "governance/")).json()["responsibility_gaps"][0]["problem"] == "More than one party is accountable"
    for bad in ([{"action": "x", "role": "Z"}], [{"role": "R"}], [{"action": "x", "role": "R"}, {"action": "X", "role": "A"}], "no",
                [{"intervention": 99999, "role": "R"}]):
        assert a.patch(url(s1), {"responsibilities": bad}, format="json").status_code == 400, bad
    risk = a.post(u(eng, "governance/"), {"kind": "design_risk", "title": "r"}, format="json").json()
    assert a.patch(url(risk), {"responsibilities": []}, format="json").status_code == 400  # only stakeholders
    assert a.patch(url(s1), {"status": "committed"}, format="json").json()["status_label"] == "Committed in writing"
    assert a.get(u(eng, "governance/")).json()["summary"]["stakeholder"] == {"total": 2, "settled": 1}
    score_all(world.assessor, eng["id"])
    assert _approve(world, eng["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    text = " ".join(str(b) for b in builder.full_report(data, False).blocks)
    assert "Stakeholders and responsibilities" in text and "1 of 2 stakeholders have committed" in text and "Obtain the municipal waste permit (A)" in text
    old = {**data, "governance": {k: v for k, v in data["governance"].items() if k not in ("stakeholder", "responsibility_gaps")}}
    builder.full_report(old, False)


def test_responsibility_gaps_ignore_case_spacing_and_follow_the_intervention():
    from apps.delivery.services import responsibility_gaps
    st = lambda t, rs: {"title": t, "status": "engaged", "responsibilities": rs}
    r = lambda a, role, iv=None: {"action": a, "role": role, "intervention": iv}
    assert responsibility_gaps([st("A", [r("Install weighbridge", "A")]), st("B", [r("install  weighbridge ", "R")])]) == []
    # renamed intervention: the same intervention id still counts as one action
    assert responsibility_gaps([st("A", [r("Old name", "A", 7)]), st("B", [r("New name", "R", 7)])]) == []
    two = responsibility_gaps([st("A", [r("Permit", "A")]), st("B", [r("permit", "A")])])
    assert len(two) == 1 and two[0]["problem"] == "More than one party is accountable"
