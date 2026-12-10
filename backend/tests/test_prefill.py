"""Provisional scores pre-filled from the participant's questionnaire answers."""
import pytest

from apps.assessments.models import Response
from tests.conftest import api

pytestmark = pytest.mark.django_db


def _answer(eng_id, code, answer):
    Response.objects.filter(engagement_id=eng_id, indicator__code=code).update(participant_answer={"answer": answer})


def test_prefill_scores_yes_partly_no_as_grade_c_and_leaves_unknown_alone(world, eng):
    for code, a in (("D01-SA", "yes"), ("D01-G", "partly"), ("D01-C", "no"), ("D01-E", "dk"), ("D01-I", "na")):
        _answer(eng["id"], code, a)
    r = api(world.assessor).post(f"/api/engagements/{eng['id']}/prefill-scores/")
    assert r.status_code == 200 and r.json() == {"scored": 3, "kept": 0, "left_unscored": 2}
    got = {x.indicator.code: x for x in Response.objects.filter(engagement_id=eng["id"]).select_related("indicator")}
    assert [(got[c].score, got[c].grade) for c in ("D01-SA", "D01-G", "D01-C")] == [(3, "C"), (2, "C"), (1, "C")]
    assert got["D01-E"].score is None and got["D01-I"].score is None  # unknown is not low
    assert "Provisional" in got["D01-SA"].rationale and got["D02-SA"].score is None


def test_prefill_never_overwrites_an_officers_score_or_rationale(world, eng):
    api(world.assessor).put(f"/api/engagements/{eng['id']}/responses/D01-SA/",
                            {"score": 4, "grade": "A", "rationale": "Seen on site."}, format="json")
    _answer(eng["id"], "D01-SA", "no")
    _answer(eng["id"], "D01-G", "yes")
    r = api(world.assessor).post(f"/api/engagements/{eng['id']}/prefill-scores/").json()
    assert r["kept"] == 1 and r["scored"] == 1
    kept = Response.objects.get(engagement_id=eng["id"], indicator__code="D01-SA")
    assert (kept.score, kept.grade, kept.rationale) == (4, "A", "Seen on site.")


def test_prefill_is_repeatable(world, eng):
    _answer(eng["id"], "D01-SA", "yes")
    api(world.assessor).post(f"/api/engagements/{eng['id']}/prefill-scores/")
    again = api(world.assessor).post(f"/api/engagements/{eng['id']}/prefill-scores/").json()
    assert again == {"scored": 0, "kept": 1, "left_unscored": 0}


def test_prefill_is_for_assessors_and_leads_only_and_not_once_submitted(world, eng):
    _answer(eng["id"], "D01-SA", "yes")
    assert api(world.reviewer).post(f"/api/engagements/{eng['id']}/prefill-scores/").status_code == 403
    assert api(world.viewer).post(f"/api/engagements/{eng['id']}/prefill-scores/").status_code in (403, 404)
    assert api(world.lead).post(f"/api/engagements/{eng['id']}/prefill-scores/").status_code == 200
    from apps.assessments.models import Engagement
    Engagement.objects.filter(pk=eng["id"]).update(status="approved")
    assert api(world.lead).post(f"/api/engagements/{eng['id']}/prefill-scores/").status_code in (400, 403, 409)
