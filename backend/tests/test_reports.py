import io

import pytest
from docx import Document

from apps.assessments.models import Engagement
from tests.conftest import api, score_all

pytestmark = pytest.mark.django_db


def u(eng, tail):
    return f"/api/engagements/{eng['id']}/{tail}"


@pytest.fixture
def published(world, eng):
    """TF-01 scored, interventions recommended and approved, data captured, approved and published provisionally."""
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    for p, v in (("2026-01-01", 10), ("2026-03-01", 14)):
        a.post(u(eng, "kpis/"), {"kpi": "recovery_rate", "period": p, "actual": v, "target": 20}, format="json")
    a.post(u(eng, "flow/"), {"period": "2026-02-01", "material": "pet", "tonnes_in": "10", "tonnes_out": "7", "residue": "1",
                             "stock_open": "0", "stock_close": "2"}, format="json")
    f = a.post(u(eng, "findings/"), {"title": "Cash is not traceable", "symptom": "No daily cash-up", "indicator_codes": ["D03-G"],
                                     "implication": "Losses cannot be detected", "shared": True}, format="json").json()
    a.post(u(eng, f"findings/{f['id']}/causes/"), {"hypothesis": "Nobody owns cash-up"}, format="json")
    for iv in a.post(u(eng, "recommend/")).json()[:8]:
        a.patch(u(eng, f"interventions/{iv['id']}/"), {"owner": "Owner", "due_date": "2026-12-31"}, format="json")
        api(world.lead).post(u(eng, f"interventions/{iv['id']}/decide/"), {"status": "approved"}, format="json")
    a.post(u(eng, "transition/"), {"to": "submitted"}, format="json")
    api(world.reviewer).post(u(eng, "transition/"), {"to": "technical_review"}, format="json")
    api(world.reviewer).post(u(eng, "transition/"), {"to": "approved"}, format="json")
    r = api(world.lead).post(u(eng, "transition/"), {"to": "published", "provisional": True}, format="json")
    assert r.status_code == 200, r.content
    return eng


@pytest.mark.parametrize("rtype", ["owner", "funder", "investment", "full", "vcam", "annexure"])
def test_every_report_renders_to_docx_and_pdf_from_the_snapshot(world, published, rtype):
    r = api(world.lead).post(u(published, "reports/"), {"type": rtype}, format="json")
    assert r.status_code == 201, r.content
    rep = r.json()
    assert rep["provisional"] is True and rep["status"] == "draft" and len(rep["docx_sha256"]) == 64
    pdf = api(world.lead).get(u(published, f"reports/{rep['id']}/download/pdf/"))
    docx = api(world.lead).get(u(published, f"reports/{rep['id']}/download/docx/"))
    pdf_bytes, docx_bytes = b"".join(pdf.streaming_content), b"".join(docx.streaming_content)
    assert pdf_bytes.startswith(b"%PDF") and len(pdf_bytes) > 3000
    doc = Document(io.BytesIO(docx_bytes))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "DRAFT" in "\n".join(p.text for p in doc.sections[0].header.paragraphs)
    assert len(doc.paragraphs) > 5 and text


def test_full_report_states_the_cap_and_limitations_and_reconciles_with_the_snapshot(world, published):
    rep = api(world.lead).post(u(published, "reports/"), {"type": "full"}, format="json").json()
    docx = Document(io.BytesIO(b"".join(api(world.lead).get(u(published, f"reports/{rep['id']}/download/docx/")).streaming_content)))
    body = "\n".join(p.text for p in docx.paragraphs) + "\n".join(c.text for t in docx.tables for row in t.rows for c in row.cells)
    assert "Vulnerable (capped — 7 critical gaps open; EHI 40.3)" in body
    assert "Exhibit 1" in body and "Limitations of this provisional report" in body
    assert "40.3" in body and "40.2" not in body  # half-up Decimal rounding: the table matches the headline
    assert "Management's view" not in body  # no response yet


def test_owner_brief_uses_plain_language_without_index_arithmetic(world, published):
    rep = api(world.lead).post(u(published, "reports/"), {"type": "owner"}, format="json").json()
    docx = Document(io.BytesIO(b"".join(api(world.lead).get(u(published, f"reports/{rep['id']}/download/docx/")).streaming_content)))
    text = "\n".join(p.text for p in docx.paragraphs)
    assert "What to do in the next 30 days" in text and "40.25" not in text and "EHI" not in text


def test_approval_is_human_and_audience_rules_apply(world, published):
    lead = api(world.lead)
    owner = lead.post(u(published, "reports/"), {"type": "owner"}, format="json").json()
    funder_rep = lead.post(u(published, "reports/"), {"type": "funder"}, format="json").json()
    annex = lead.post(u(published, "reports/"), {"type": "annexure"}, format="json").json()
    assert api(world.viewer).get(u(published, "reports/")).json() == []  # nothing approved yet
    assert api(world.assessor).post(u(published, f"reports/{owner['id']}/approve/")).status_code == 403
    for r in (owner, funder_rep, annex):
        assert lead.post(u(published, f"reports/{r['id']}/approve/")).status_code == 200
    assert {r["type"] for r in api(world.viewer).get(u(published, "reports/")).json()} == {"owner", "funder", "annexure"}
    dl = api(world.viewer).get(u(published, f"reports/{owner['id']}/download/pdf/"))
    assert dl.status_code == 200
    # funder: not linked to the engagement yet, then funder brief only; annexure needs the owner's consent
    assert api(world.funder_user).get(u(published, "reports/")).status_code == 404
    Engagement.objects.get(pk=published["id"]).funders.add(world.funder)
    assert [r["type"] for r in api(world.funder_user).get(u(published, "reports/")).json()] == ["funder"]
    Engagement.objects.filter(pk=published["id"]).update(owner_consents_annexures=True)
    assert {r["type"] for r in api(world.funder_user).get(u(published, "reports/")).json()} == {"funder", "annexure"}
    dash = api(world.funder_user).get(u(published, "dashboard/")).json()
    assert set(dash["calc"]) == {"headline_display", "fri", "fri_status", "tier"} and "heatmap" not in dash


def test_reopening_invalidates_report_approvals_and_edits_reset_approval(world, published):
    lead = api(world.lead)
    r = lead.post(u(published, "reports/"), {"type": "full"}, format="json").json()
    lead.post(u(published, f"reports/{r['id']}/approve/"))
    edited = lead.post(u(published, f"reports/{r['id']}/edit/"), {"section": "Executive summary", "text": "Reworded"}, format="json").json()
    assert edited["status"] == "draft" and edited["narrative_edits"][0]["by"] == "lee"
    lead.post(u(published, f"reports/{r['id']}/approve/"))
    lead.post(u(published, "transition/"), {"to": "draft"}, format="json")
    listing = lead.get(u(published, "reports/")).json()
    assert listing[0]["status"] == "superseded"
    assert lead.post(u(published, f"reports/{r['id']}/approve/")).status_code == 400  # snapshot superseded
    assert lead.post(u(published, "reports/"), {"type": "full"}, format="json").status_code == 400  # no approved snapshot yet


def test_reports_need_an_approved_snapshot(world, eng):
    r = api(world.lead).post(u(eng, "reports/"), {"type": "full"}, format="json")
    assert r.status_code == 400


def test_investment_case_is_assembled_from_existing_sections_and_hidden_from_funders_until_decided(world, published):
    from apps.assessments.models import Engagement, Snapshot
    from apps.reports import builder

    data = Snapshot.objects.filter(engagement_id=published["id"]).latest("id").data
    doc = builder.investment_case(data, False)
    heads = [b["text"] for b in doc.blocks if b["t"] == "h1"]
    assert heads[:2] == ["The proposal", "Can support lawfully be given?"] and "What could go wrong" in heads
    assert any(b["t"] == "callout" and b.get("title") == "Where the enterprise stands" for b in doc.blocks)
    builder.investment_case({k: v for k, v in data.items() if k not in ("envelope", "roadmap", "market", "plates")}, False)  # older snapshots
    Engagement.objects.get(pk=published["id"]).funders.add(world.funder)
    rep = api(world.lead).post(u(published, "reports/"), {"type": "investment"}, format="json").json()
    api(world.lead).post(u(published, f"reports/{rep['id']}/approve/"), {}, format="json")
    assert "investment" not in [r["type"] for r in api(world.funder_user).get(u(published, "reports/")).json()]


def test_full_report_gives_each_domain_its_indicators_scores_and_reasoning(world, published):
    from apps.assessments.models import Snapshot
    from apps.reports import builder, render

    data = Snapshot.objects.filter(engagement_id=published["id"]).latest("id").data
    doc = builder.full_report(data, False)
    heads = [b["text"] for b in doc.blocks if b["t"] in ("h1", "h2")]
    assert "Domain by domain" in heads
    domains = {i["domain"] for i in data["indicators"]}
    assert all(any(h.startswith(d + " ") for h in heads) for d in domains)
    tables = [b for b in doc.blocks if b["t"] == "table" and b["head"][:2] == ["Indicator", "What is judged"]]
    assert len(tables) == len(domains) and sum(len(t["rows"]) for t in tables) == len(data["indicators"])  # nothing dropped
    # an unscored indicator is shown as not scored, never as zero; a recorded reason is printed
    ind = data["indicators"][0]
    ind.update(score=None, na=False, rationale="Waiting for the 2026 accounts")
    other = data["indicators"][1]
    other.update(score=3, na=False, rationale="Seen on site with records")
    rows = [r for t in [b for b in builder.full_report(data, False).blocks if b["t"] == "table" and b["head"][:2] == ["Indicator", "What is judged"]] for r in t["rows"]]
    by = {r[0].split(" ")[0]: r for r in rows}
    assert by[ind["code"]][2] == "Not scored" and by[ind["code"]][5] == "Waiting for the 2026 accounts"
    assert by[other["code"]][2] == "3" and by[other["code"]][5] == "Seen on site with records"
    assert render.to_pdf(builder.full_report(data, False))[:4] == b"%PDF"
    builder.full_report({**data, "indicators": []}, False)
