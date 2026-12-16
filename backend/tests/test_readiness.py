"""Readiness: what is filled in per section, and the approval blockers, for tab markers and the checklist."""
from tests.conftest import api, score_all
from tests.test_programme import mk, u


def test_sections_move_from_empty_to_done_as_work_is_entered(world, eng):
    a = api(world.assessor)
    r = a.get(u(eng, "section-readiness/")).json()
    by = {x["tab"]: x for x in r["sections"]}
    assert by["scoring"]["state"] == "empty" and by["evidence"]["state"] == "empty" and by["market"]["state"] == "empty"
    assert {"sites", "compliance"}.isdisjoint(by) and r["blockers"]  # enterprise: no site register; nothing scored, so blocked
    score_all(world.assessor, eng["id"])
    by = {x["tab"]: x for x in a.get(u(eng, "section-readiness/")).json()["sections"]}
    assert by["scoring"]["state"] in ("done", "started") and "indicators scored" in by["scoring"]["summary"]
    a.post(u(eng, "market/hub/"), {"name": "Hub", "municipality": "X"}, format="json")
    assert {x["tab"]: x for x in a.get(u(eng, "section-readiness/")).json()["sections"]}["market"]["state"] == "started"
    assert all(x["optional"] for x in a.get(u(eng, "section-readiness/")).json()["sections"] if x["tab"] in ("governance", "spend", "market"))


def test_programme_has_site_sections_and_roles_are_enforced(world):
    p = mk(world).json()
    a = api(world.assessor)
    assert {x["tab"] for x in a.get(u(p, "section-readiness/")).json()["sections"]} >= {"sites", "compliance"}
    a.post(u(p, "programme-sites/"), {"name": "S1"}, format="json")
    by = {x["tab"]: x for x in a.get(u(p, "section-readiness/")).json()["sections"]}
    assert by["sites"]["state"] == "done" and by["compliance"]["state"] == "started"
    assert api(world.viewer).get(u(p, "section-readiness/")).status_code in (403, 404)


def test_scoring_summary_warns_about_low_scores_without_a_rationale(world, eng):
    from apps.assessments.models import Response
    a = api(world.assessor)
    score_all(world.assessor, eng["id"])
    Response.objects.filter(engagement_id=eng["id"]).update(rationale="Observed on site.")
    def summary():
        return {x["tab"]: x for x in a.get(u(eng, "section-readiness/")).json()["sections"]}["scoring"]["summary"]
    assert "rationale" not in summary()
    r = Response.objects.filter(engagement_id=eng["id"], not_applicable=False, score__isnull=False).first()
    Response.objects.filter(pk=r.pk).update(score=0, rationale="")
    assert "1 score of 0 or 1 still needs a rationale" in summary()
