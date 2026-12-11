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
