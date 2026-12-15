from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.assessments.models import Engagement, Snapshot
from apps.core.refs import is_valid_ref, next_ref
from apps.methodology.models import LegalRegisterEntry
from tests.conftest import api, attach_evidence, score_all
from tests.test_engine import CRITICAL

pytestmark = pytest.mark.django_db


def test_reference_scheme_has_valid_check_digit(db):
    ref = next_ref("E")
    assert is_valid_ref(ref) and not is_valid_ref(ref[:-1] + str((int(ref[-1]) + 1) % 10))
    assert next_ref("E") != ref


def test_create_engagement_builds_72_responses_8_gates_and_reference(eng):
    e = Engagement.objects.get(pk=eng["id"])
    assert e.responses.count() == 72 and e.gates.count() == 8
    assert eng["reference"].endswith("-R1") and is_valid_ref(eng["enterprise_ref"])
    assert eng["size_class"] == "small" and eng["size_provisional"] is False


def test_tf01_end_to_end_through_the_api(world, eng):
    score_all(world.assessor, eng["id"])
    r = api(world.assessor).post(f"/api/engagements/{eng['id']}/calculate/").json()
    assert Decimal(r["ehi"]) == Decimal("40.25") and r["total_gap"] == 57
    assert r["headline_display"].startswith("Vulnerable (capped — 7 critical gaps open")


def test_score_needs_grade_and_grade_d_clears_score(world, eng):
    c = api(world.assessor)
    assert c.put(f"/api/engagements/{eng['id']}/responses/D01-SA/", {"score": 3}, format="json").status_code == 400
    r = c.put(f"/api/engagements/{eng['id']}/responses/D01-SA/", {"score": 3, "grade": "D"}, format="json").json()
    assert r["score"] is None  # Grade D is insufficient evidence: no score


def test_optimistic_concurrency(world, eng):
    c = api(world.assessor)
    first = c.put(f"/api/engagements/{eng['id']}/responses/D01-SA/", {"score": 2, "grade": "B"}, format="json").json()
    stale = c.put(f"/api/engagements/{eng['id']}/responses/D01-SA/", {"score": 3, "grade": "B", "revision": first["revision"] - 1},
                  format="json")
    assert stale.status_code == 400


def test_na_leaves_the_domain_only_after_lead_approval(world, eng):
    score_all(world.assessor, eng["id"], {"D08-C": {"score": None, "grade": "", "not_applicable": True, "na_rationale": "No vehicles"}})
    pending = api(world.lead).get(f"/api/engagements/{eng['id']}/calculate/").json()
    assert pending["domains"]["D08"]["applicable"] == 6 and Decimal(pending["domains"]["D08"]["coverage"]) < 1
    assert api(world.assessor).post(f"/api/engagements/{eng['id']}/responses/D08-C/approve-na/").status_code == 403
    api(world.lead).post(f"/api/engagements/{eng['id']}/responses/D08-C/approve-na/")
    done = api(world.lead).get(f"/api/engagements/{eng['id']}/calculate/").json()
    assert done["domains"]["D08"]["applicable"] == 5 and Decimal(done["coverage"]) == 1


def test_evidence_is_hashed_deduplicated_and_validated(world, eng):
    a = attach_evidence(world.assessor, eng["id"], ["D02-G"])
    b = attach_evidence(world.assessor, eng["id"], ["D03-G"])
    assert a["sha256"] == b["sha256"] and len(a["sha256"]) == 64
    from apps.core.models import FileBlob

    assert FileBlob.objects.filter(sha256=a["sha256"]).count() == 1
    bad = api(world.assessor).post(f"/api/engagements/{eng['id']}/evidence/",
                                   {"file": SimpleUploadedFile("x.exe", b"MZ"), "title": "x"}, format="multipart")
    assert bad.status_code == 400
    lie = api(world.assessor).post(f"/api/engagements/{eng['id']}/evidence/",
                                   {"file": SimpleUploadedFile("x.pdf", b"not a pdf"), "title": "x"}, format="multipart")
    assert lie.status_code == 400
    dl = api(world.assessor).get(f"/api/engagements/{eng['id']}/evidence/{a['id']}/download/")
    assert dl.status_code == 200 and b"".join(dl.streaming_content).startswith(b"%PDF")


def test_tenant_isolation_and_client_visibility(world, eng):
    assert api(world.viewer).get("/api/engagements/").json() == []  # not published yet
    assert api(world.other_viewer).get(f"/api/engagements/{eng['id']}/").status_code == 404
    assert api(world.viewer).get(f"/api/engagements/{eng['id']}/responses/").status_code in (403, 404)


def _approve(world, eid):
    c = api(world.assessor)
    assert api(world.assessor).post(f"/api/engagements/{eid}/transition/", {"to": "submitted"}, format="json").status_code == 200
    assert api(world.reviewer).post(f"/api/engagements/{eid}/transition/", {"to": "technical_review"}, format="json").status_code == 200
    return api(world.reviewer).post(f"/api/engagements/{eid}/transition/", {"to": "approved"}, format="json")


def test_workflow_blocks_self_approval_and_wrong_roles(world, eng):
    score_all(world.assessor, eng["id"])
    api(world.assessor).post(f"/api/engagements/{eng['id']}/transition/", {"to": "submitted"}, format="json")
    Engagement.objects.filter(pk=eng["id"]).update(assessor=world.reviewer)  # reviewer is also the assessor
    api(world.reviewer).post(f"/api/engagements/{eng['id']}/transition/", {"to": "technical_review"}, format="json")
    r = api(world.reviewer).post(f"/api/engagements/{eng['id']}/transition/", {"to": "approved"}, format="json")
    assert r.status_code == 403 and "Self-approval" in r.json()["detail"]
    assert api(world.assessor).post(f"/api/engagements/{eng['id']}/transition/", {"to": "published"}, format="json").status_code == 400


def test_final_publication_is_blocked_then_provisional_allowed(world, eng):
    score_all(world.assessor, eng["id"])
    assert _approve(world, eng["id"]).status_code == 200
    blocked = api(world.lead).post(f"/api/engagements/{eng['id']}/transition/", {"to": "published"}, format="json")
    assert blocked.status_code == 400
    codes = {b["code"] for b in blocked.json()["blockers"]}
    assert {"critical_evidence", "legal_register", "critical_gap_no_p1"} <= codes
    ok = api(world.lead).post(f"/api/engagements/{eng['id']}/transition/", {"to": "published", "provisional": True}, format="json")
    assert ok.status_code == 200
    snap = Snapshot.objects.get(engagement_id=eng["id"])
    assert snap.final is False and snap.data["limitations"]
    with pytest.raises(ValueError):
        snap.data = {}
        snap.save()


def test_final_publication_succeeds_when_every_gate_is_met(world, eng):
    over = {c: {"score": 2} for c in CRITICAL}
    score_all(world.assessor, eng["id"], over)
    attach_evidence(world.assessor, eng["id"], sorted(CRITICAL))
    LegalRegisterEntry.objects.update(review_status="reviewed")
    assert _approve(world, eng["id"]).status_code == 200
    assert api(world.lead).get(f"/api/engagements/{eng['id']}/blockers/").json() == []
    r = api(world.lead).post(f"/api/engagements/{eng['id']}/transition/", {"to": "published"}, format="json")
    assert r.status_code == 200 and Snapshot.objects.get(engagement_id=eng["id"]).final
    # published outputs are now visible to the client viewer, and to nobody outside the client
    assert len(api(world.viewer).get("/api/engagements/").json()) == 1
    assert api(world.other_viewer).get("/api/engagements/").json() == []
    dash = api(world.funder_user).get(f"/api/engagements/{eng['id']}/dashboard/")
    assert dash.status_code == 404  # funder not linked to this engagement


def test_reopen_creates_a_new_revision_and_supersedes_the_snapshot(world, eng):
    score_all(world.assessor, eng["id"])
    _approve(world, eng["id"])
    r = api(world.lead).post(f"/api/engagements/{eng['id']}/transition/", {"to": "draft", "comment": "fix D02"}, format="json")
    assert r.status_code == 200 and r.json()["revision"] == 2 and r.json()["status"] == "draft"
    assert Snapshot.objects.get(engagement_id=eng["id"]).superseded


def test_gate_conditional_needs_a_condition_and_pass_needs_evidence_to_publish(world, eng):
    c = api(world.assessor)
    assert c.put(f"/api/engagements/{eng['id']}/gates/G5/", {"status": "conditional"}, format="json").status_code == 400
    ok = c.put(f"/api/engagements/{eng['id']}/gates/G5/", {"status": "conditional", "condition_text": "Apply for licence",
                                                           "due_date": "2027-03-01"}, format="json")
    assert ok.status_code == 200
    c.put(f"/api/engagements/{eng['id']}/gates/G1/", {"status": "pass"}, format="json")
    codes = {b["code"] for b in api(world.lead).get(f"/api/engagements/{eng['id']}/blockers/").json()}
    assert "gate_no_evidence" in codes


def test_client_list_is_staff_only_and_me_is_clean_when_signed_out(world):
    assert [c["name"] for c in api(world.lead).get("/api/clients/").json()] == ["Acme Recyclers", "Other Client"]
    assert api(world.viewer).get("/api/clients/").status_code == 403
    from rest_framework.test import APIClient

    anon = APIClient().get("/api/auth/me/")
    assert anon.status_code == 200 and anon.content in (b"", b"null")  # no user, and no 403 in the console


def test_tier1_returns_indicative_score_without_classification(world):
    r = api(world.lead).post("/api/engagements/", {"name": "Screen", "client": world.client.pk, "tier": 1}, format="json").json()
    score_all(world.assessor, r["id"])
    out = api(world.assessor).get(f"/api/engagements/{r['id']}/calculate/").json()
    assert out["label"] == "indicative" and out["classification"] is None


def test_tracking_is_off_by_default_and_only_the_lead_can_switch_it(world, eng):
    assert eng["tracking_enabled"] is False
    path = f"/api/engagements/{eng['id']}/tracking/"
    assert api(world.assessor).post(path, {"enabled": True}, format="json").status_code == 403
    assert api(world.viewer).post(path, {"enabled": True}, format="json").status_code in (403, 404)
    assert api(world.lead).post(path, {"enabled": "yes"}, format="json").status_code == 400
    r = api(world.lead).post(path, {"enabled": True}, format="json")
    assert r.status_code == 200 and r.json()["tracking_enabled"] is True
    assert api(world.lead).get(f"/api/engagements/{eng['id']}/").json()["tracking_enabled"] is True
    assert api(world.lead).post(path, {"enabled": False}, format="json").json()["tracking_enabled"] is False


def test_whole_domain_not_applicable_waits_for_approval_then_leaves_the_calculation(world, eng):
    base = f"/api/engagements/{eng['id']}/domains/D08/not-applicable/"
    score_all(world.assessor, eng["id"], {})
    assert api(world.assessor).post(base, {"reason": ""}, format="json").status_code == 400
    r = api(world.assessor).post(base, {"reason": "No fleet in this programme"}, format="json")
    assert r.status_code == 200 and r.json()["approved"] is False and r.json()["indicators"] >= 1
    pending = api(world.lead).get(f"/api/engagements/{eng['id']}/calculate/").json()
    assert "D08" in pending["domains"]  # not yet approved: still counted
    assert api(world.assessor).post(base + "approve/").status_code == 403
    api(world.lead).post(base + "approve/")
    done = api(world.lead).get(f"/api/engagements/{eng['id']}/calculate/").json()
    assert "D08" not in done["domains"]
    rows = api(world.lead).get(f"/api/engagements/{eng['id']}/responses/").json()
    d08 = [x for x in rows if x["code"].startswith("D08")]
    assert d08 and all(x["not_applicable"] and x["na_rationale"].startswith("Domain not applicable: ") for x in d08)
    assert api(world.assessor).delete(base).status_code == 200
    back = api(world.lead).get(f"/api/engagements/{eng['id']}/calculate/").json()
    assert "D08" in back["domains"]


def test_lead_marking_a_domain_not_applicable_is_approved_at_once(world, eng):
    base = f"/api/engagements/{eng['id']}/domains/D08/not-applicable/"
    assert api(world.lead).post(base, {"reason": "Out of scope"}, format="json").json()["approved"] is True
    assert "D08" not in api(world.lead).get(f"/api/engagements/{eng['id']}/calculate/").json()["domains"]
    assert api(world.lead).post(f"/api/engagements/{eng['id']}/domains/D99/not-applicable/", {"reason": "x"}, format="json").status_code == 400


def test_risk_only_purpose_drops_funding_parts(world):
    from apps.reports import builder

    def make(purpose):
        r = api(world.lead).post("/api/engagements/", {"name": f"{purpose} audit", "client": world.client.pk, "tier": 2, "segments": ["S2"],
                                                       "fte": 30, "turnover_zar": "800000", "purpose": purpose}, format="json")
        assert r.status_code == 201, r.content
        return r.json()

    assert api(world.lead).post("/api/engagements/", {"name": "x", "client": world.client.pk, "purpose": "other"}, format="json").status_code == 400
    funding, risk = make("funding"), make("risk")
    assert funding["purpose"] == "funding" and risk["purpose"] == "risk"
    # checklist: the gates section is only there for a funding decision
    sec = lambda e: [x["tab"] for x in api(world.lead).get(f"/api/engagements/{e['id']}/section-readiness/").json()["sections"]]
    assert "gates" in sec(funding) and "gates" not in sec(risk)
    # a gate marked pass without evidence blocks a funding audit but not a risk audit
    from apps.assessments.models import GateResult
    for e in (funding, risk):
        GateResult.objects.filter(engagement_id=e["id"]).update(status="pass")
    codes = lambda e: [b["code"] for b in api(world.lead).get(f"/api/engagements/{e['id']}/blockers/").json()]
    assert "gate_no_evidence" in codes(funding) and "gate_no_evidence" not in codes(risk)
    # the funder and investment reports are refused for a risk audit
    score_all(world.assessor, risk["id"])
    assert _approve(world, risk["id"]).status_code == 200
    for t in ("funder", "investment"):
        assert api(world.lead).post(f"/api/engagements/{risk['id']}/reports/", {"type": t}, format="json").status_code == 400
    assert api(world.lead).post(f"/api/engagements/{risk['id']}/reports/", {"type": "risk"}, format="json").status_code in (200, 201)
    # report builders leave funding readiness and gates out of the snapshot's executive summary
    data = Snapshot.objects.filter(engagement_id=risk["id"]).latest("id").data
    assert data["engagement"]["purpose"] == "risk"
    text = " ".join(str(b) for b in builder.full_report(data, False).blocks)
    assert "FRI / status" not in text and "Funding readiness" not in text
    old = {**data, "engagement": {k: v for k, v in data["engagement"].items() if k != "purpose"}}
    assert "FRI / status" in " ".join(str(b) for b in builder.full_report(old, False).blocks)


def test_a_score_of_0_or_1_needs_a_rationale_before_approval(world, eng):
    over = {c: {"score": 2} for c in CRITICAL}
    over["D09-SA"] = {"score": 1, "rationale": ""}  # TF-01 scores D09 at 1 across the board
    score_all(world.assessor, eng["id"], over)
    attach_evidence(world.assessor, eng["id"], sorted(CRITICAL))
    LegalRegisterEntry.objects.update(review_status="reviewed")
    b = {x["code"]: x["message"] for x in api(world.lead).get(f"/api/engagements/{eng['id']}/blockers/").json()}
    assert "rationale_missing" in b and "D09-SA" in b["rationale_missing"]
    api(world.assessor).put(f"/api/engagements/{eng['id']}/responses/D09-SA/", {"rationale": "No budget line in the accounts"}, format="json")
    assert "rationale_missing" not in {x["code"] for x in api(world.lead).get(f"/api/engagements/{eng['id']}/blockers/").json()}
    # not-applicable indicators are exempt
    api(world.assessor).put(f"/api/engagements/{eng['id']}/responses/D09-C/", {"rationale": ""}, format="json")
    api(world.assessor).put(f"/api/engagements/{eng['id']}/responses/D09-C/", {"score": None, "grade": "", "not_applicable": True, "na_rationale": "No fleet"}, format="json")
    assert "rationale_missing" not in {x["code"] for x in api(world.lead).get(f"/api/engagements/{eng['id']}/blockers/").json()}
