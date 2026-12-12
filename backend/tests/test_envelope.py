"""Support envelope: budgets on interventions, grouped by funding line, with release conditions."""
from apps.assessments.models import Engagement, Snapshot
from apps.delivery.models import Intervention
from tests.conftest import api, score_all
from tests.test_assessments import _approve


def u(eng, tail):
    return f"/api/engagements/{eng['id']}/{tail}"


def _iv(a, eng, action, **body):
    iv = a.post(u(eng, "interventions/"), {"action": action, "vcam_stage": 3, "indicator_code": "D05-E"}, format="json").json()
    r = a.patch(u(eng, f"interventions/{iv['id']}/"), body, format="json")
    assert r.status_code == 200, r.content
    return iv["id"]


def test_envelope_groups_by_line_and_never_prices_the_unpriced_at_zero(world, eng):
    a = api(world.assessor)
    a1 = _iv(a, eng, "Mentoring", cost_zar="15000", funding_line="Mentorship")
    a2 = _iv(a, eng, "Working capital", cost_zar="20000", funding_line="Working capital", release_condition="Buyer terms and a reconciled batch")
    _iv(a, eng, "Safety kit", cost_zar="5000", funding_line="Mentorship")
    a4 = _iv(a, eng, "No budget yet")
    a5 = _iv(a, eng, "Rejected one", cost_zar="9000", funding_line="Other")
    Intervention.objects.filter(pk=a5).update(status="rejected")
    Intervention.objects.filter(pk=a1).update(status="approved")
    e = api(world.lead).get(u(eng, "envelope/")).json()
    assert e["total"] == "40000.00" and e["approved"] == "15000.00" and e["proposed"] == "25000.00"
    assert e["conditional"] == "20000.00" and e["unpriced"] == 1 and e["priced"] == 3  # the rejected action is left out entirely
    lines = {r["line"]: r for r in e["lines"]}
    assert lines["Mentorship"]["amount"] == "20000.00" and lines["Mentorship"]["actions"] == 2
    assert lines["Working capital"]["conditional"] == "20000.00"
    assert [r["line"] for r in e["lines"]] == ["Working capital", "Mentorship"] or e["lines"][0]["amount"] == "20000.00"
    assert e["requested"] is None
    Engagement.objects.filter(pk=eng["id"]).update(funding_requested_zar="50000")
    e = api(world.lead).get(u(eng, "envelope/")).json()
    assert e["requested"] == "50000.00" and e["against_request"] == "-10000.00"
    assert a2 and a4


def test_budget_is_validated(world, eng):
    a = api(world.assessor)
    iv = a.post(u(eng, "interventions/"), {"action": "x", "vcam_stage": 3, "indicator_code": "D05-E"}, format="json").json()
    p = lambda body: a.patch(u(eng, f"interventions/{iv['id']}/"), body, format="json").status_code
    assert p({"cost_zar": "-1"}) == 400 and p({"cost_zar": "abc"}) == 400 and p({"funding_line": "x" * 81}) == 400
    assert p({"cost_zar": "", "funding_line": "  Training  "}) == 200
    assert Intervention.objects.get(pk=iv["id"]).cost_zar is None  # blank means unpriced, not zero
    assert api(world.reviewer).patch(u(eng, f"interventions/{iv['id']}/"), {"cost_zar": "5"}, format="json").status_code == 403


def test_envelope_reaches_snapshot_and_both_reports(world, eng):
    from apps.reports import builder
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    i1 = _iv(a, eng, "Mentoring", cost_zar="15000", funding_line="Mentorship", release_condition="Monthly report")
    _iv(a, eng, "Unbudgeted")
    Intervention.objects.filter(engagement_id=eng["id"]).update(status="approved", priority="P2")
    Engagement.objects.filter(pk=eng["id"]).update(funding_requested_zar="12000")
    assert _approve(world, eng["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    assert data["envelope"]["total"] == "15000.00" and data["envelope"]["unpriced"] >= 1
    for build in (builder.full_report, builder.funder_brief):
        doc = build(data, False)
        heads = [b["text"] for b in doc.blocks if b["t"] in ("h1", "h2")]
        assert "Proposed support envelope" in heads and "Release conditions" in heads
        text = " ".join(str(b) for b in doc.blocks)
        assert "not a cash grant" in text and "above the request" in text
        build({k: v for k, v in data.items() if k != "envelope"}, False)  # older snapshots still render
    assert i1
