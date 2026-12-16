"""Settings: everything the diagnostic is built from is editable data, versioned, validated and protected."""

import re

import pytest
from django.core import mail
from rest_framework.test import APIClient

from apps.assessments.models import Engagement
from apps.methodology.models import Gate, Indicator, MethodologyVersion
from tests.conftest import api, score_all

pytestmark = pytest.mark.django_db


def vid():
    return MethodologyVersion.objects.get(code="2.0.0").pk


def items(user, area, **q):
    qs = "&".join(f"{k}={v}" for k, v in q.items())
    return api(user).get(f"/api/settings/{area}/?{qs}").json()["items"]


def one(user, area, code, field="code", **q):
    return next(i for i in items(user, area, **q) if i[field] == code)


def approve(world, eid):
    api(world.assessor).post(f"/api/engagements/{eid}/transition/", {"to": "submitted"}, format="json")
    api(world.reviewer).post(f"/api/engagements/{eid}/transition/", {"to": "technical_review"}, format="json")
    return api(world.reviewer).post(f"/api/engagements/{eid}/transition/", {"to": "approved"}, format="json")


def test_seeding_fills_the_database_with_questions_lists_and_kpis(world):
    assert len(items(world.lead, "questions")) == 402 and len(items(world.lead, "kpis")) == 15
    assert {i["code"] for i in items(world.lead, "lookups") if i["list_key"] == "evidence_kind"} >= {"document", "photo"}
    assert MethodologyVersion.objects.get(code="2.0.0").is_default
    lk = api(world.viewer).get("/api/lookups/").json()  # any signed-in user can read the dropdown data
    assert "material" in lk["lists"] and "Manufacturing" in lk["sectors"] and lk["kpis"]["recovery_rate"]["unit"] == "%"


def test_only_methodology_admins_can_change_settings(world):
    body = {"name": "X", "kind": "client"}
    for u in (world.lead, world.assessor, world.reviewer):
        assert api(u).post("/api/settings/gates/", {"code": "G9", "name": "New", "test": "t", "typical_evidence": "e"}, format="json").status_code == 403
    assert api(world.viewer).get("/api/settings/gates/").status_code == 403
    assert api(world.madmin).post("/api/settings/gates/", {"code": "G9", "name": "New", "test": "t", "typical_evidence": "e"}, format="json").status_code == 201


def test_a_new_gate_reaches_new_and_in_progress_engagements_and_can_be_switched_off(world, eng):
    assert len(api(world.assessor).get(f"/api/engagements/{eng['id']}/gates/").json()) == 8
    g = api(world.madmin).post("/api/settings/gates/", {"code": "G9", "name": "Insurance", "test": "Has cover", "typical_evidence": "Policy"}, format="json").json()
    gates = api(world.assessor).get(f"/api/engagements/{eng['id']}/gates/").json()
    assert len(gates) == 9 and "G9" in [x["code"] for x in gates]
    new = api(world.lead).post("/api/engagements/", {"name": "Second", "client": world.client.pk}, format="json").json()
    assert Engagement.objects.get(pk=new["id"]).gates.count() == 9
    api(world.madmin).patch(f"/api/settings/gates/{g['id']}/", {"active": False}, format="json")
    assert len(api(world.assessor).get(f"/api/engagements/{eng['id']}/gates/").json()) == 8
    assert api(world.madmin).delete(f"/api/settings/gates/{one(world.madmin, 'gates', 'G1')['id']}/").status_code == 409  # used by engagements


def test_indicator_validation_and_in_use_protection(world, eng):
    ind = one(world.madmin, "indicators", "D01-SA")
    url = f"/api/settings/indicators/{ind['id']}/"
    assert api(world.madmin).patch(url, {"weight": 0}, format="json").status_code == 400
    assert api(world.madmin).patch(url, {"anchors": [{"score": 0, "description": "x"}]}, format="json").status_code == 400
    ok = api(world.madmin).patch(url, {"title": "Renamed indicator", "question": "How do you know?", "evidence_checklist": ["Plan", "Minutes"]}, format="json")
    assert ok.status_code == 200 and ok.json()["title"] == "Renamed indicator"
    assert api(world.madmin).delete(url).status_code == 409  # has responses: switch it off instead
    assert api(world.madmin).patch(url, {"evidence_checklist": []}, format="json").status_code == 200  # an empty list is valid


def test_deactivating_an_indicator_removes_it_from_scoring_and_the_calculation(world, eng):
    score_all(world.assessor, eng["id"])
    assert len(api(world.assessor).get(f"/api/engagements/{eng['id']}/responses/").json()) == 72
    ind = one(world.madmin, "indicators", "D09-SA")
    api(world.madmin).patch(f"/api/settings/indicators/{ind['id']}/", {"active": False}, format="json")
    assert len(api(world.assessor).get(f"/api/engagements/{eng['id']}/responses/").json()) == 71
    calc = api(world.assessor).get(f"/api/engagements/{eng['id']}/calculate/").json()
    assert calc["domains"]["D09"]["applicable"] == 5


def test_a_new_dimension_and_indicator_appear_in_draft_engagements(world, eng):
    d = api(world.madmin).post("/api/settings/dimensions/", {"code": "ESG", "name": "Sustainability", "weight": "10"}, format="json")
    assert d.status_code == 201
    r = api(world.madmin).post("/api/settings/indicators/", {"domain": "D01", "dimension": "ESG", "title": "Climate risk is assessed"}, format="json")
    assert r.status_code == 201 and r.json()["code"] == "D01-ESG" and r.json()["weight"] == "10.00" and len(r.json()["anchors"]) == 6
    codes = [x["code"] for x in api(world.assessor).get(f"/api/engagements/{eng['id']}/responses/").json()]
    assert "D01-ESG" in codes
    assert api(world.madmin).post("/api/settings/indicators/", {"domain": "D01", "dimension": "ESG", "title": "again"}, format="json").status_code == 400  # duplicate
    assert api(world.madmin).post("/api/settings/indicators/", {"domain": "D99", "dimension": "ESG", "title": "x"}, format="json").status_code == 400


def test_dimension_weight_can_propagate_to_its_indicators(world):
    dim = one(world.madmin, "dimensions", "G")
    api(world.madmin).patch(f"/api/settings/dimensions/{dim['id']}/", {"weight": "25", "propagate_weight": True}, format="json")
    assert {i["weight"] for i in items(world.madmin, "indicators") if i["dimension"] == "G"} == {"25.00"}


def test_versions_are_cloned_read_only_when_approved_and_new_engagements_use_the_default(world, eng):
    c = api(world.madmin)
    clone = c.post("/api/settings/versions/", {"from": vid(), "code": "2.1.0"}, format="json")
    assert clone.status_code == 201 and clone.json()["counts"] == {"indicators": 72, "questions": 402, "gates": 8}
    new_id = clone.json()["id"]
    assert c.post("/api/settings/versions/", {"from": vid(), "code": "2.1.0"}, format="json").status_code == 400  # code taken
    # edits to the copy leave the original untouched
    g = one(world.madmin, "gates", "G1", version=new_id)
    c.patch(f"/api/settings/gates/{g['id']}/", {"name": "Legal entity (revised)"}, format="json")
    assert one(world.madmin, "gates", "G1", version=vid())["name"] == "Legal entity"
    # the default drives new engagements; old engagements keep their own version
    c.post(f"/api/settings/versions/{new_id}/", {"action": "set_default"}, format="json")
    second = api(world.lead).post("/api/engagements/", {"name": "On 2.1.0", "client": world.client.pk}, format="json").json()
    assert second["methodology"] == "2.1.0" and eng["methodology"] == "2.0.0"
    cat = api(world.assessor).get(f"/api/methodology/current/?engagement={eng['id']}").json()
    assert cat["version"] == "2.0.0" and len(cat["indicators"]) == 72
    # approving locks it
    assert c.post(f"/api/settings/versions/{new_id}/", {"action": "approve"}, format="json").json()["status"] == "approved"
    assert c.patch(f"/api/settings/gates/{g['id']}/", {"name": "Nope"}, format="json").status_code == 409
    assert c.post(f"/api/settings/versions/{new_id}/", {"action": "reopen"}, format="json").status_code == 409  # engagements use it


def test_editing_settings_never_changes_an_approved_result(world, eng):
    score_all(world.assessor, eng["id"])
    assert approve(world, eng["id"]).status_code == 200
    before = api(world.lead).get(f"/api/engagements/{eng['id']}/calculate/").json()
    assert before["ehi"] == "40.25"
    ind = one(world.madmin, "indicators", "D01-SA")
    api(world.madmin).patch(f"/api/settings/indicators/{ind['id']}/", {"weight": "90"}, format="json")
    after = api(world.lead).get(f"/api/engagements/{eng['id']}/calculate/").json()
    assert after["ehi"] == "40.25" and after["headline_display"] == before["headline_display"]


def test_questionnaire_is_edited_in_settings_and_participants_see_the_change(world, eng):
    q = one(world.madmin, "questions", "B2.D10-G")
    api(world.madmin).patch(f"/api/settings/questions/{q['id']}/", {"text": "Do you have every licence you need to operate?"}, format="json")
    added = api(world.madmin).post("/api/settings/questions/", {"code": "F4.note", "part": "F", "section": "F3 Where do you want to be in 12 months?",
                                                                "type": "text", "text": "Anything else?", "optional": True}, format="json")
    assert added.status_code == 201
    off = one(world.madmin, "questions", "B2.D01-SA")
    api(world.madmin).patch(f"/api/settings/questions/{off['id']}/", {"active": False}, format="json")
    api(world.lead).post(f"/api/engagements/{eng['id']}/invitations/", {"channel": "email", "destination": "p@x.test", "route": "business"}, format="json")
    body = mail.outbox[-1].body
    anon = APIClient()
    sess = anon.post("/api/p/start/", {"token": re.search(r"#/p/([\w-]+)", body).group(1), "code": re.search(r"code is (\d{6})", body).group(1)}, format="json").json()["session"]
    c = APIClient()
    c.credentials(HTTP_X_PARTICIPANT_TOKEN=sess)
    qs = {x["id"]: x for x in c.get("/api/p/questionnaire/").json()["questions"]}
    assert qs["B2.D10-G"]["text"] == "Do you have every licence you need to operate?"
    assert "F4.note" in qs and "B2.D01-SA" not in qs


def test_question_validation(world):
    base = {"code": "Z1.x", "part": "A", "section": "A1", "type": "choice", "text": "Pick"}
    c = api(world.madmin)
    assert c.post("/api/settings/questions/", base, format="json").status_code == 400  # a choice needs options
    assert c.post("/api/settings/questions/", {**base, "options": [["a", "A"], ["a", "Again"]]}, format="json").status_code == 400
    assert c.post("/api/settings/questions/", {**base, "part": "G", "options": [["a", "A"]]}, format="json").status_code == 400  # officer-only part
    assert c.post("/api/settings/questions/", {**base, "type": "weird"}, format="json").status_code == 400
    assert c.post("/api/settings/questions/", {**base, "options": [["a", "A"]], "indicator_code": "D99-X"}, format="json").status_code == 400
    assert c.post("/api/settings/questions/", {**base, "options": [["a", "A"], ["b", "B"]]}, format="json").status_code == 201


def test_reference_lists_drive_form_validation(world, eng):
    c = api(world.madmin)
    kinds = {k["code"]: k for k in items(world.madmin, "lookups") if k["list_key"] == "evidence_kind"}
    c.patch(f"/api/settings/lookups/{kinds['photo']['id']}/", {"active": False}, format="json")
    r = api(world.assessor).post(f"/api/engagements/{eng['id']}/evidence/", {"title": "Pic", "kind": "photo"}, format="json")
    assert r.status_code == 400 and "kind" in r.json()
    c.post("/api/settings/lookups/", {"list_key": "evidence_kind", "code": "site_visit", "label": "Site visit"}, format="json")
    ok = api(world.assessor).post(f"/api/engagements/{eng['id']}/evidence/", {"title": "Visit", "kind": "site_visit"}, format="json")
    assert ok.status_code == 201
    assert c.post("/api/settings/lookups/", {"list_key": "nonsense", "code": "x", "label": "X"}, format="json").status_code == 400


def test_kpi_definitions_are_data(world, eng):
    assert api(world.assessor).post(f"/api/engagements/{eng['id']}/kpis/", {"kpi": "water_use", "period": "2026-01-01", "actual": 5}, format="json").status_code == 400
    api(world.madmin).post("/api/settings/kpis/", {"code": "water_use", "name": "Water use per tonne", "unit": "kl/t", "direction": "lower"}, format="json")
    ok = api(world.assessor).post(f"/api/engagements/{eng['id']}/kpis/", {"kpi": "water_use", "period": "2026-01-01", "actual": 5}, format="json")
    assert ok.status_code == 201
    assert api(world.madmin).post("/api/settings/kpis/", {"code": "bad", "name": "Bad", "direction": "sideways"}, format="json").status_code == 400


def test_legal_register_review_and_reset_on_edit(world, eng):
    entry = items(world.madmin, "legal-register")[0]
    assert entry["review_status"] == "unreviewed"
    assert api(world.lead).post(f"/api/settings/legal-register/{entry['id']}/review/").status_code == 403
    r = api(world.madmin).post(f"/api/settings/legal-register/{entry['id']}/review/")
    assert r.json()["review_status"] == "reviewed" and r.json()["reviewed_by"] == "mad"
    edited = api(world.madmin).patch(f"/api/settings/legal-register/{entry['id']}/", {"relevance": "Changed wording"}, format="json").json()
    assert edited["review_status"] == "unreviewed"  # any change needs a fresh review


def test_bands_must_keep_a_zero_band(world):
    bands = items(world.madmin, "bands")
    zero = next(b for b in bands if float(b["lower"]) == 0)
    assert api(world.madmin).delete(f"/api/settings/bands/{zero['id']}/").status_code == 400
    assert api(world.madmin).patch(f"/api/settings/bands/{zero['id']}/", {"lower": 150}, format="json").status_code == 400


def test_new_engagement_options_come_from_settings(world):
    c = api(world.lead)
    assert c.post("/api/engagements/", {"name": "x", "client": world.client.pk, "segments": ["S99"]}, format="json").status_code == 400
    assert c.post("/api/engagements/", {"name": "x", "client": world.client.pk, "sector": "Underwater basket weaving"}, format="json").status_code == 400
    assert c.post("/api/engagements/", {"name": "x", "client": world.client.pk, "tier": 9}, format="json").status_code == 400
    api(world.madmin).post("/api/settings/segments/", {"code": "S10", "name": "Reverse logistics", "profile": "p", "emphasis": "e"}, format="json")
    ok = c.post("/api/engagements/", {"name": "x", "client": world.client.pk, "segments": ["S10"], "sector": "Manufacturing"}, format="json")
    assert ok.status_code == 201 and ok.json()["sector"] == "Manufacturing"


def test_settings_changes_are_audited(world):
    from apps.core.models import AuditLog

    api(world.madmin).post("/api/settings/gates/", {"code": "G9", "name": "N", "test": "t", "typical_evidence": "e"}, format="json")
    assert AuditLog.objects.filter(action="settings_create", changes__area="gates").exists()


def test_question_translations_are_validated_and_saved_through_settings(world):
    c = api(world.madmin)
    base = {"code": "Z2.t", "part": "A", "section": "A1", "type": "choice", "text": "Pick", "options": [["a", "A"]]}
    assert c.post("/api/settings/questions/", {**base, "translations": "zulu"}, format="json").status_code == 400
    assert c.post("/api/settings/questions/", {**base, "translations": {"zu": {"options": ["a"]}}}, format="json").status_code == 400
    for bad in ({"zu": {"text": "x", "options": {"a": {"x": 1}}}}, {"zu": {"text": "x", "options": {"a": 5}}}, {"zu": {"text": 5}},
                {"ZU!": {"text": "x"}}, {"zu": {"text": "x", "extra": 1}}, {"zu": {"text": "x" * 2001}}):
        assert c.post("/api/settings/questions/", {**base, "translations": bad}, format="json").status_code == 400, bad
    ok = c.post("/api/settings/questions/", {**base, "translations": {"zu": {"text": "Khetha", "options": {"a": "A (zu)"}}, "xh": {}}}, format="json")
    assert ok.status_code == 201, ok.content
    assert ok.json()["translations"] == {"zu": {"text": "Khetha", "options": {"a": "A (zu)"}}}  # empty languages are dropped
