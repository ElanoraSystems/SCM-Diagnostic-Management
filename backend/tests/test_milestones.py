"""Graduation criteria and activation stages: roadmap measures of a different kind, not a new module."""
from apps.assessments.models import Snapshot
from apps.reports import builder
from tests.conftest import api, score_all
from tests.test_assessments import _approve


def u(eng, tail):
    return f"/api/engagements/{eng['id']}/{tail}"


def test_graduation_criteria_and_stages_are_validated_and_tracked(world, eng):
    a = api(world.assessor)
    url = u(eng, "roadmap/measures/")
    assert a.post(url, {"name": "Cash", "kind": "graduation"}, format="json").status_code == 400  # criterion required
    assert a.post(url, {"name": "x", "kind": "nope"}, format="json").status_code == 400
    assert a.post(url, {"name": "Prospects", "kind": "funnel"}, format="json").status_code == 400  # count required
    assert a.post(url, {"name": "Prospects", "kind": "funnel", "count": -1}, format="json").status_code == 400
    assert a.post(url, {"name": "Prospects", "kind": "funnel", "count": 3, "met": "yes"}, format="json").status_code == 400
    g = a.post(url, {"name": "Cash flow", "kind": "graduation", "criterion": "Three consecutive months of positive cash flow", "baseline": "1 month so far"}, format="json")
    assert g.status_code == 201, g.content
    gid = g.json()["id"]
    assert g.json()["met"] is False and g.json()["met_on"] == ""
    met = a.patch(url + f"{gid}/", {"met": True}, format="json").json()
    assert met["met"] is True and met["met_on"]  # dated when first marked met
    assert a.patch(url + f"{gid}/", {"met": False}, format="json").json()["met_on"] == ""
    assert api(world.reviewer).patch(url + f"{gid}/", {"met": True}, format="json").status_code == 403
    for n, (name, c, goal) in enumerate([("Prospects", 20, 20), ("Engaged", 10, 10), ("Quotes", 5, 5)]):
        assert a.post(url, {"name": name, "kind": "funnel", "count": c, "goal": goal, "nested": n > 0}, format="json").status_code == 201
    kinds = [m["kind"] for m in a.get(u(eng, "roadmap/")).json()["measures"]]
    assert kinds == ["graduation", "funnel", "funnel", "funnel"]


def test_milestones_reach_the_report_and_older_snapshots_render(world, eng):
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    url = u(eng, "roadmap/measures/")
    gid = a.post(url, {"name": "Cash flow", "kind": "graduation", "criterion": "Three months of positive cash flow"}, format="json").json()["id"]
    a.post(url, {"name": "Cost recovery", "kind": "graduation", "criterion": "Hub covers its costs"}, format="json")
    a.patch(url + f"{gid}/", {"met": True}, format="json")
    a.post(url, {"name": "Prospects", "kind": "funnel", "count": 20, "goal": 20}, format="json")
    a.post(url, {"name": "Arrangements", "kind": "funnel", "count": 5, "goal": 2, "nested": True}, format="json")
    a.post(url, {"name": "Ordinary", "baseline": "0"}, format="json")
    assert _approve(world, eng["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    doc = builder.full_report(data, False)
    text = " ".join(str(b) for b in doc.blocks)
    assert "Graduation and activation" in text and "1 of 2 criteria are met" in text
    assert "25% of the stage before" in text and "Three months of positive cash flow" in text
    old = {**data, "roadmap": {**data["roadmap"], "measures": [{k: v for k, v in m.items() if k in ("id", "name", "baseline", "targets", "order")} for m in data["roadmap"]["measures"]]}}
    assert "Graduation and activation" not in " ".join(str(b) for b in builder.full_report(old, False).blocks)
