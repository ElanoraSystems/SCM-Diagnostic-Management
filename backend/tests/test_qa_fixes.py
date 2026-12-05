"""Regression tests for the defects found in the full-application QA pass (docs/qa/QA_REPORT.md)."""
import pytest

from tests.conftest import api, score_all
from tests.test_assessments import _approve

BAD_ENGAGEMENT_INPUT = [
    {"tier": "x"}, {"tier": None}, {"fte": -5}, {"fte": "abc"}, {"turnover_zar": "abc"}, {"turnover_zar": "NaN"},
    {"turnover_zar": -1}, {"turnover_zar": 10 ** 30}, {"funding_requested_zar": "abc"}, {"period_start": "2026-13-45"},
    {"period_end": "nope"}, {"name": ""}, {"name": "   "}, {"name": "x" * 201}, {"profile": "text"},
    {"segments": ["ZZ"]}, {"segments": "S2"}, {"sector": "Nope"}, {"enterprise_ref": "has space"},
    {"period_start": "2026-06-01", "period_end": "2026-01-01"}]


def base(world, **over):
    return {"name": "QA", "client": world.client.pk, "tier": 2, "segments": ["S2"], **over}


@pytest.mark.parametrize("bad", BAD_ENGAGEMENT_INPUT)
def test_engagement_create_rejects_bad_input_with_400(world, bad):
    r = api(world.lead).post("/api/engagements/", base(world, **bad), format="json")
    assert r.status_code == 400, (bad, r.status_code)


@pytest.mark.parametrize("bad", [b for b in BAD_ENGAGEMENT_INPUT if not set(b) & {"enterprise_ref", "period_start", "period_end"}]
                         + [{"period_end": "2000-01-01", "period_start": "2026-01-01"}])
def test_engagement_update_rejects_the_same_bad_input(world, eng, bad):
    r = api(world.lead).patch(f"/api/engagements/{eng['id']}/", bad, format="json")
    assert r.status_code == 400, (bad, r.status_code)


def test_response_input_is_validated(world, eng):
    c, url = api(world.assessor), f"/api/engagements/{eng['id']}/responses"
    for bad in ({"score": "abc", "grade": "A"}, {"score": 2.5, "grade": "A"}, {"score": True, "grade": "A"},
                {"score": 3, "grade": "Z"}, {"score": 3, "grade": "B", "target": 99}, {"score": 3, "grade": "B", "target": "abc"},
                {"score": 3, "grade": "B", "red_flag": "maybe"}):
        assert c.put(f"{url}/D01-C/", bad, format="json").status_code == 400, bad
    assert c.put(f"{url}/ZZZ99/", {"score": 3, "grade": "B"}, format="json").status_code == 404
    assert c.put(f"{url}/D01-C/", {"score": 3, "grade": "B", "target": 4}, format="json").status_code == 200


def test_gate_input_is_validated(world, eng):
    c, url = api(world.assessor), f"/api/engagements/{eng['id']}/gates"
    for bad in ({"status": "bogus"}, {"due_date": "not-a-date"}, {"due_date": "2026-13-45"}, {"evidence": ["a"]}, {"evidence": "x"}):
        assert c.put(f"{url}/G1/", bad, format="json").status_code == 400, bad
    assert c.put(f"{url}/NOPE/", {"status": "pass"}, format="json").status_code == 404


def test_transition_and_comment_input_is_validated(world, eng):
    t = f"/api/engagements/{eng['id']}/transition/"
    for bad in ({}, {"to": "bogus"}, {"to": None}):
        assert api(world.lead).post(t, bad, format="json").status_code == 400, bad
    cm = f"/api/engagements/{eng['id']}/comments/"
    for bad in ({}, {"text": ""}, {"text": "x" * 5001}):
        assert api(world.lead).post(cm, bad, format="json").status_code == 400, bad
    assert api(world.lead).post(cm, {"text": "ok"}, format="json").status_code == 201


def test_evidence_metadata_is_validated(world, eng):
    from django.core.files.uploadedfile import SimpleUploadedFile

    url = f"/api/engagements/{eng['id']}/evidence/"
    for bad in ({"evidence_date": "31-31-2026"}, {"gps_lat": "abc"}, {"gps_lat": "999", "gps_lon": "5"},
                {"grade": "Z"}, {"captured_at": "yesterday"}):
        r = api(world.assessor).post(url, {"title": "t", **bad, "file": SimpleUploadedFile("a.pdf", b"%PDF-1.4 x")}, format="multipart")
        assert r.status_code == 400, (bad, r.status_code)


def test_out_of_range_target_can_no_longer_block_approval(world, eng):
    """BUG-02: a target of 99 used to be stored and then crash the risk register at approval."""
    from apps.assessments.models import Response

    score_all(world.assessor, eng["id"])
    Response.objects.filter(engagement_id=eng["id"], indicator__code="D01-C").update(target=99)  # legacy bad data
    assert _approve(world, eng["id"]).status_code == 200


def test_funder_sees_gate_status_and_fri_only(world, eng):
    """BUG-03 (spec 10.1): the funder gets the funding view and the funder brief, not indicator-level data."""
    lead = api(world.lead)
    score_all(world.assessor, eng["id"])
    _approve(world, eng["id"])
    lead.post(f"/api/engagements/{eng['id']}/transition/", {"to": "published", "provisional": True}, format="json")
    assert lead.post(f"/api/engagements/{eng['id']}/funders/", {"funder": world.funder.pk}, format="json").status_code in (200, 201)
    f, e = api(world.funder_user), eng["id"]
    assert f.get(f"/api/engagements/{e}/dashboard/").status_code == 200
    assert f.get(f"/api/engagements/{e}/gates/").status_code == 200
    for path in ("responses/", "interventions/", "plans/", "baseline/", "export/", "risk/", "findings/", "evidence/",
                 "comments/", "audit/", "calculate/", "readiness/", "kpis/", "flow/"):
        assert f.get(f"/api/engagements/{e}/{path}").status_code in (403, 404), path


def test_client_viewer_can_still_export_scores_without_rationale(world, eng):
    score_all(world.assessor, eng["id"])
    _approve(world, eng["id"])
    api(world.lead).post(f"/api/engagements/{eng['id']}/transition/", {"to": "published", "provisional": True}, format="json")
    r = api(world.viewer).get(f"/api/engagements/{eng['id']}/export/")
    assert r.status_code == 200 and b"rationale" not in r.content.splitlines()[0]


def test_user_management_validation_and_self_role_lock(world):
    c = api(world.lead)
    base_u = {"username": "newbie", "email": "n@x.test", "role": "assessor"}
    for bad in ({"email": "a@"}, {"username": "has space"}, {"username": "x" * 151}, {"role": ["assessor"]}, {"role": "nope"}):
        assert c.post("/api/users/", {**base_u, **bad}, format="json").status_code == 400, bad
    r = c.patch(f"/api/users/{world.lead.pk}/", {"role": "assessor"}, format="json")
    assert r.status_code == 400  # the only lead cannot demote themselves


def test_invitation_validation_and_revoke_of_unknown_invitation(world, eng):
    c, url = api(world.lead), f"/api/engagements/{eng['id']}/invitations/"
    for bad in ({"channel": "pigeon"}, {"destination": "abc", "channel": "sms"}, {"language": "xx"}, {"name": "n" * 121},
                {"destination": "not-an-email"}, {"destination": ""}):
        assert c.post(url, {"destination": "p@x.test", **bad}, format="json").status_code == 400, bad
    assert c.post(url, {"destination": "+27 82 123 4567", "channel": "sms"}, format="json").status_code == 201
    assert c.post(f"{url}999999/revoke/").status_code == 404


def test_participant_numbers_must_be_finite(world, eng, settings):
    from apps.questionnaire import services as q

    qn = {"id": "A2.dependants", "type": "number"}
    for bad in ("NaN", "Infinity", "-Infinity", "abc", "9" * 40, True, [1], {"a": 1}):
        with pytest.raises(Exception) as e:
            q._clean(qn, bad)
        assert "ValidationError" in type(e.value).__name__, bad
    assert q._clean(qn, "12.5") == "12.5"


def test_report_pdf_and_docx_carry_the_logo_and_page_border(world, eng):
    from apps.reports import render
    from apps.reports.builder import Doc

    assert render.LOGO.exists(), "the logo must ship inside the backend, which is deployed without the frontend folder"
    d = Doc("Title", "Sub", {"engagement": {"reference": "REF-1"}}, False)
    d.h1("Heading")
    d.p("Body")
    assert render.to_pdf(d)[:4] == b"%PDF"
    import io
    import zipfile

    z = zipfile.ZipFile(io.BytesIO(render.to_docx(d)))
    assert "w:pgBorders" in z.read("word/document.xml").decode()


def test_indicator_lists_use_the_methodology_order_not_alphabetical(world, eng):
    from apps.core.codes import indicator_sort_key

    assert sorted(["D01-V", "D01-C", "D01-SA", "D01-G", "D01-I", "D01-E", "D02-SA"], key=indicator_sort_key) == [
        "D01-SA", "D01-G", "D01-C", "D01-E", "D01-I", "D01-V", "D02-SA"]
    got = [r["code"] for r in api(world.assessor).get(f"/api/engagements/{eng['id']}/responses/").json()]
    assert got == sorted(got, key=indicator_sort_key) and got[:3] == ["D01-SA", "D01-G", "D01-C"]
    cat = api(world.assessor).get("/api/methodology/current/").json()
    assert [d["code"] for d in cat["dimensions"]] == ["SA", "G", "C", "E", "I", "V"]
    assert [i["code"] for i in cat["indicators"]][:3] == ["D01-SA", "D01-G", "D01-C"]
    rows = api(world.madmin).get("/api/settings/indicators/").json()["items"]
    assert [r["code"] for r in rows][:2] == ["D01-SA", "D01-G"]
