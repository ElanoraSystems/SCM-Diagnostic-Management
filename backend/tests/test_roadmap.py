"""Roadmap and recovery trajectory: projections, dated windows, checkpoints, measures, report section."""
from apps.assessments.models import Snapshot
from apps.delivery.models import Intervention
from apps.engine import calc
from tests.conftest import api, score_all
from tests.test_assessments import _approve


def u(eng, tail):
    return f"/api/engagements/{eng['id']}/{tail}"


def _ind(code, dom, dim, score, target=None):
    return calc.Ind(code=code, domain=dom, dimension=dim, weight=calc.D("10"), score=score, grade="B", target=target)


def test_projection_only_raises_scores_and_levels_needed_is_consistent():
    inds = [_ind("D01-SA", "D01", "SA", 1, 4), _ind("D01-G", "D01", "G", 2, 4), _ind("D02-SA", "D02", "SA", 3, 3)]
    base = calc.project(inds, {})
    up = calc.project(inds, {"D01-SA": 4})
    assert up["ehi"] > base["ehi"]
    assert calc.project(inds, {"D02-SA": 1})["ehi"] == base["ehi"]  # never lowers a score
    full = calc.project(inds, {"D01-SA": 5, "D01-G": 5, "D02-SA": 5})
    assert float(full["ehi"]) == 100.0
    n = calc.levels_to_reach(inds, 60)
    assert n is not None and 1 <= n <= 8
    assert calc.levels_to_reach(inds, 101) is None


def test_roadmap_scenarios_windows_checkpoints_and_measures(world, eng):
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    iv = a.post(u(eng, "interventions/"), {"action": "Install weighbridge", "vcam_stage": 3, "indicator_code": "D05-E"}, format="json").json()
    patched = a.patch(u(eng, f"interventions/{iv['id']}/"), {"start_date": "2027-01-15", "due_date": "2027-03-31"}, format="json")
    assert patched.status_code == 200, patched.content
    assert a.patch(u(eng, f"interventions/{iv['id']}/"), {"due_date": "2027-01-01"}, format="json").status_code == 400  # before start
    Intervention.objects.filter(pk=iv["id"]).update(status="approved", priority="P1")
    rm = a.get(u(eng, "roadmap/")).json()
    keys = [x["key"] for x in rm["scenarios"]]
    assert keys[0] == "current" and "p1" in keys
    cur, p1 = rm["scenarios"][0], next(x for x in rm["scenarios"] if x["key"] == "p1")
    assert p1["ehi"] >= cur["ehi"] and rm["windows"][0]["start"] == "2027-01-15"
    c1 = a.post(u(eng, "roadmap/checkpoints/"), {"title": "Stage 2 gate", "date": "2027-02-28", "note": "Steering committee"}, format="json")
    c2 = a.post(u(eng, "roadmap/checkpoints/"), {"title": "Re-test", "date": "2027-03-31"}, format="json")
    assert c1.status_code == 201 and a.post(u(eng, "roadmap/checkpoints/"), {"title": "x"}, format="json").status_code == 400
    m = a.post(u(eng, "roadmap/measures/"), {"name": "Sites authorised", "baseline": "0 of 22",
                                              "targets": {str(c2.json()["id"]): "all operating"}}, format="json")
    assert m.status_code == 201, m.content
    assert a.post(u(eng, "roadmap/measures/"), {"name": "y", "targets": {"9999": "z"}}, format="json").status_code == 400
    rm = a.get(u(eng, "roadmap/")).json()
    early, late = rm["checkpoints"]
    assert early["interventions"] == 0 and early["projected"] is None  # nothing due by 28 Feb
    assert late["interventions"] == 1 and late["projected"]["ehi"] == p1["ehi"]
    assert api(world.reviewer).post(u(eng, "roadmap/checkpoints/"), {"title": "z", "date": "2027-01-01"}, format="json").status_code == 403
    assert a.delete(u(eng, f"roadmap/checkpoints/{c2.json()['id']}/")).status_code == 204
    assert a.get(u(eng, "roadmap/")).json()["measures"][0]["targets"] == {}  # the deleted checkpoint's target goes with it


def test_trajectory_reaches_snapshot_and_report(world, eng):
    from apps.reports import builder
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    iv = a.post(u(eng, "interventions/"), {"action": "Install weighbridge", "vcam_stage": 3, "indicator_code": "D05-E"}, format="json").json()
    a.patch(u(eng, f"interventions/{iv['id']}/"), {"due_date": "2027-03-31"}, format="json")
    Intervention.objects.filter(pk=iv["id"]).update(status="approved", priority="P1")
    a.post(u(eng, "roadmap/checkpoints/"), {"title": "Re-test", "date": "2027-03-31"}, format="json")
    assert _approve(world, eng["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    assert data["roadmap"]["windows"] and data["roadmap"]["scenarios"][0]["key"] == "current"
    heads = [b["text"] for b in builder.full_report(data, False).blocks if b["t"] in ("h1", "h2")]
    assert "Recovery trajectory and roadmap" in heads and "Checkpoints" in heads
    builder.full_report({k: v for k, v in data.items() if k != "roadmap"}, False)  # older snapshots still render


def test_priority_is_set_when_approving_a_manual_intervention(world, eng):
    a, lead = api(world.assessor), api(world.lead)
    iv = a.post(u(eng, "interventions/"), {"action": "Install weighbridge", "vcam_stage": 3, "indicator_code": "D05-E"}, format="json").json()
    d = u(eng, f"interventions/{iv['id']}/decide/")
    no = lead.post(d, {"status": "approved"}, format="json")
    assert no.status_code == 400 and "priority" in no.json()
    assert lead.post(d, {"status": "approved", "priority": "P9"}, format="json").status_code == 400
    ok = lead.post(d, {"status": "approved", "priority": "P2"}, format="json")
    assert ok.status_code == 200 and ok.json()["priority"] == "P2"
