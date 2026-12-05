import io
from decimal import Decimal as D

import pytest
from docx import Document

from apps.engine import risk as rk
from tests.conftest import api, score_all
from tests.test_engine import CRITICAL
from tests.test_reports import published, u  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db


def ri(score, w=20, **kw):
    return rk.RiskInput("D01-G", "D01", "G", D(w), score=score, grade=kw.pop("grade", "B"), **kw)


# ------------------------------------------------------------------ engine
@pytest.mark.parametrize("score,expected", [(0, "Critical"), (1, "Critical"), (2, "High"), (3, "Medium"), (4, "Low"), (5, "Low")])
def test_critical_indicator_ladder(score, expected):
    assert rk.rate(ri(score, critical=True))["level"] == expected


def test_low_weight_indicator_is_never_critical_without_a_red_flag():
    assert [rk.rate(ri(s, w=10))["level"] for s in range(6)] == ["Medium", "Medium", "Low", "Low", "Low", "Low"]
    assert rk.rate(ri(3, w=10, red_flag=True))["level"] == "Critical"
    assert "Red flag" in rk.rate(ri(3, w=10, red_flag=True))["override"]


def test_unscored_and_grade_d_are_not_assessed_never_low():
    assert rk.rate(ri(None))["level"] == "Not assessed"
    r = rk.rate(ri(1, grade="D"))
    assert r["level"] == "Not assessed" and r["risk"] is None and r["score"] is None


def test_na_is_excluded_and_grade_c_lowers_confidence():
    assert rk.rate(ri(2, na=True))["level"] == "N/A"
    assert rk.rate(ri(2, grade="C"))["confidence"] == "low"
    assert rk.rate(ri(2))["confidence"] == "high"


def test_gap_uses_target_else_documented_default():
    assert rk.rate(ri(1, target=4))["gap"] == 3 and rk.rate(ri(1, target=4))["required_source"] == "target"
    assert rk.rate(ri(1))["required"] == 2 and rk.rate(ri(1, critical=True))["required"] == 3
    assert rk.rate(ri(1, fri=True))["required"] == 3 and rk.rate(ri(4, target=2))["gap"] == 0


def test_area_takes_its_worst_level_and_counts_everything():
    rows = [rk.rate(ri(s, w=w)) for s, w in ((0, 20), (4, 20))] + [rk.rate(ri(None))]
    s = rk.summarise(rows)["domains"]["D01"]
    assert s["level"] == "Critical" and s["counts"]["Low"] == 1 and s["counts"]["Not assessed"] == 1


def test_all_unassessed_area_is_not_assessed():
    assert rk.summarise([rk.rate(ri(None))])["domains"]["D01"]["level"] == "Not assessed"


# ------------------------------------------------------------------ API
def test_tf01_critical_risks_match_the_seven_open_critical_gaps(world, eng):
    score_all(world.assessor, eng["id"])
    reg = api(world.assessor).get(u(eng, "risk/")).json()
    crit = {r["code"] for r in reg["rows"] if r["level"] == "Critical"}
    assert crit == CRITICAL  # same seven indicators the maturity engine caps the headline on
    assert len(reg["rows"]) == 72 and reg["summary"]["total"]["counts"]["Not assessed"] == 0
    assert "7 critical" in reg["headline"]
    row = next(r for r in reg["rows"] if r["code"] == "D03-G")
    assert row["domain_name"] and row["dimension_name"] == "Governance" and row["gap"] == 2
    assert row["today"] and row["needed"] and row["actions"][0]["source"] == "suggested"


def test_unscored_engagement_reports_unknown_not_low(world, eng):
    reg = api(world.assessor).get(u(eng, "risk/")).json()
    t = reg["summary"]["total"]["counts"]
    assert t["Not assessed"] == 72 and t["Low"] == 0
    assert all(r["actions"][0]["status"] == "required" for r in reg["rows"])


def test_existing_interventions_replace_suggestions_and_rejected_are_hidden(world, eng):
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    made = a.post(u(eng, "recommend/")).json()
    iv = next(i for i in made if i["indicator_code"] == "D03-G")
    a.patch(u(eng, f"interventions/{iv['id']}/"), {"owner": "Thandi", "due_date": "2026-12-31"}, format="json")
    row = next(r for r in a.get(u(eng, "risk/")).json()["rows"] if r["code"] == "D03-G")
    assert row["actions"][0]["source"] == "intervention" and row["actions"][0]["owner"] == "Thandi"
    api(world.lead).post(u(eng, f"interventions/{iv['id']}/decide/"), {"status": "rejected", "reason": "no"}, format="json")
    row = next(r for r in a.get(u(eng, "risk/")).json()["rows"] if r["code"] == "D03-G")
    assert row["actions"][0]["source"] == "suggested"


def test_funders_cannot_read_the_register(world, eng):
    score_all(world.assessor, eng["id"])
    assert api(world.funder_user).get(u(eng, "risk/")).status_code in (403, 404)
    assert api(world.other_viewer).get(u(eng, "risk/")).status_code in (403, 404)


def test_approved_register_is_frozen_in_the_snapshot(world, published):  # noqa: F811
    reg = api(world.lead).get(u(published, "risk/")).json()
    from apps.assessments.models import Snapshot

    assert Snapshot.objects.get(engagement_id=published["id"]).data["risk"] == reg


def test_risk_report_renders_with_problem_gap_and_action(world, published):  # noqa: F811
    r = api(world.lead).post(u(published, "reports/"), {"type": "risk"}, format="json")
    assert r.status_code == 201, r.content
    rid = r.json()["id"]
    pdf = b"".join(api(world.lead).get(u(published, f"reports/{rid}/download/pdf/")).streaming_content)
    assert pdf.startswith(b"%PDF")
    doc = Document(io.BytesIO(b"".join(api(world.lead).get(u(published, f"reports/{rid}/download/docx/")).streaming_content)))
    body = "\n".join(p.text for p in doc.paragraphs) + "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
    for needle in ("Executive summary", "Where the risk sits", "The biggest risks", "Corrective action plan",
                   "Critical risks: Immediate - 30 days", "7 critical", "Gap (now > needed)", "How the risk rating works"):
        assert needle in body, needle
    # the client may read it once approved; a funder never may
    api(world.lead).post(u(published, f"reports/{rid}/approve/"))
    assert api(world.viewer).get(u(published, f"reports/{rid}/download/pdf/")).status_code == 200
    assert api(world.funder_user).get(u(published, f"reports/{rid}/download/pdf/")).status_code in (403, 404)


def test_target_position_after_actions():
    r = rk.rate(ri(1, critical=True))  # Informal critical control, required 3
    assert (r["likelihood"], r["risk"], r["level"]) == (4, 20, "Critical")
    assert (r["target_likelihood"], r["target_risk"], r["target_level"]) == (2, 10, "Medium")
    met = rk.rate(ri(4, critical=True))  # already above the required level: no change
    assert met["target_likelihood"] == met["likelihood"] and met["target_level"] == met["level"]
    flag = rk.rate(ri(1, critical=True, red_flag=True))
    assert flag["target_level"] == "Critical"  # a red flag does not improve on paper
    assert rk.rate(ri(None))["target_level"] is None


def test_register_ships_the_matrix_levels(world, eng):
    score_all(world.assessor, eng["id"])
    reg = api(world.assessor).get(u(eng, "risk/")).json()
    m = reg["matrix"]
    assert len(m) == 25 and m["5-5"] == "Critical" and m["1-1"] == "Low" and m["4-4"] == "High"
    assert all(r["target_risk"] <= r["risk"] for r in reg["rows"] if r["risk"] is not None)


def test_calculation_trace_is_never_empty_and_tier1_shows_no_classification(world, eng):
    score_all(world.assessor, eng["id"])
    t2 = api(world.assessor).get(u(eng, "dashboard/")).json()["calc"]["trace"]
    assert any(x.startswith("Headline capped") for x in t2) and any(x.startswith("FRI") for x in t2)
    r1 = api(world.lead).post("/api/engagements/", {"name": "T1", "client": world.client.pk, "tier": 1, "segments": ["S2"]}, format="json").json()
    score_all(world.assessor, r1["id"])
    t1 = api(world.assessor).get(u(r1, "dashboard/")).json()["calc"]["trace"]
    assert t1 and not any("class" in x.lower() and "Tier 1" not in x for x in t1) and "Rapid Screen" in t1[-1]


def test_full_report_and_annexure_both_carry_a_readable_trace(world, published):  # noqa: F811
    for t in ("full", "annexure"):
        rep = api(world.lead).post(u(published, "reports/"), {"type": t}, format="json").json()
        doc = Document(io.BytesIO(b"".join(api(world.lead).get(u(published, f"reports/{rep['id']}/download/docx/")).streaming_content)))
        text = "\n".join(p.text for p in doc.paragraphs)
        assert "How the result was calculated" in text, t
        assert "Headline capped at Vulnerable" in text and "indicators scored)" in text, t
        assert "D01:" not in text.replace("D01-", ""), t  # codes replaced by names


# ------------------------------------------------------------------ advisory-product gaps
def test_stale_evidence_is_flagged_in_the_register_and_blocks_a_critical_indicator(world, eng):
    from datetime import date, timedelta

    from apps.assessments.models import Evidence
    from apps.assessments.services import blockers
    from tests.conftest import attach_evidence

    score_all(world.assessor, eng["id"])
    attach_evidence(world.assessor, eng["id"], ["D03-G", "D01-SA"])
    reg = api(world.assessor).get(u(eng, "risk/")).json()
    assert not any(r["stale_evidence"] for r in reg["rows"])  # evidence uploaded today is current
    Evidence.objects.filter(engagement_id=eng["id"]).update(evidence_date=date.today() - timedelta(days=400))
    reg = api(world.assessor).get(u(eng, "risk/")).json()
    stale = {r["code"] for r in reg["rows"] if r["stale_evidence"]}
    assert stale == {"D03-G", "D01-SA"} and "over a year old" in reg["headline"]
    row = next(r for r in reg["rows"] if r["code"] == "D03-G")
    assert any("Refresh the evidence" in a["text"] for a in row["actions"])
    from apps.assessments.models import Engagement

    codes = [b["code"] for b in blockers(Engagement.objects.get(pk=eng["id"]))]
    assert "critical_stale" in codes


def test_questionnaire_tells_participants_when_business_questions_can_no_longer_be_stored(world, published):  # noqa: F811
    from apps.assessments.models import Engagement
    from apps.questionnaire import services as q

    e = Engagement.objects.get(pk=published["id"])
    inv, _ = q.invite(world.lead, e, {"channel": "email", "destination": "late@x.test", "route": "individual_business", "name": "Late"})
    q.ResponseSet.objects.get_or_create(invitation=inv)
    v = q.view(inv)
    assert v["notice"] and not v["closed"]
    assert {x["part"] for x in v["questions"]} <= {"A", "D", "E", "F"}  # no B or C questions are asked for nothing
    q.give_consent(inv, {"agreed": True})
    qs = q.questions_for(inv)
    assert qs and all(x["part"] not in ("B", "C") for x in qs)


def test_client_sees_the_risk_assessment_only_once_published(world, eng):
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    a.post(u(eng, "transition/"), {"to": "submitted"}, format="json")
    api(world.reviewer).post(u(eng, "transition/"), {"to": "technical_review"}, format="json")
    api(world.reviewer).post(u(eng, "transition/"), {"to": "approved"}, format="json")
    assert api(world.viewer).get(u(eng, "risk/")).status_code == 403  # approved, not yet published
    assert api(world.lead).post(u(eng, "transition/"), {"to": "published", "provisional": True}, format="json").status_code == 200
    assert api(world.viewer).get(u(eng, "risk/")).status_code == 200
    assert api(world.funder_user).get(u(eng, "risk/")).status_code in (403, 404)  # funders: deliberately no risk detail


def test_final_risk_report_carries_only_approved_actions_and_advisory_wording(world, published):  # noqa: F811
    from apps.reports import builder
    from apps.assessments.models import Snapshot

    data = Snapshot.objects.get(engagement_id=published["id"]).data

    def text(draft):
        d = builder.risk_report(data, draft)
        parts = []
        for b in d.blocks:
            parts += [b.get("text", "")] + [" ".join(r) for r in b.get("rows", [])] + b.get("items", [])
            parts += [" ".join(b.get("head", []))]
        return "\n".join(parts)

    draft, final = text(True), text(False)
    assert "Draft recommendation, not yet approved" in draft and "Suggested owner" in draft and "Client to confirm" in draft
    assert "Draft suggestion" not in final and "Draft recommendation" not in final  # unapproved advice never reaches a final report
    assert "Recommendation to be confirmed with your consultant" in final  # rows with only unapproved advice say so
    assert "To be assigned" not in final and "Recommended corrective action" in final


def test_client_risk_data_carries_only_approved_or_system_actions(world, published):  # noqa: F811
    staff = api(world.lead).get(u(published, "risk/")).json()
    assert any(a.get("source") == "suggested" or a.get("status") not in ("approved", "required")
               for r in staff["rows"] for a in r["actions"])  # staff do see drafts and suggestions
    client = api(world.viewer).get(u(published, "risk/")).json()
    for r in client["rows"]:
        for a in r["actions"]:
            assert a.get("source") == "system" or a.get("status") == "approved", a
