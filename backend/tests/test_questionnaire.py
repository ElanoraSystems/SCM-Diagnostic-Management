import re

import pytest
from django.core import mail
from rest_framework.test import APIClient

from apps.assessments.models import Evidence, Response
from apps.delivery.models import MaterialFlow
from apps.questionnaire import content
from apps.questionnaire.services import part_c_checks
from tests.conftest import api

pytestmark = pytest.mark.django_db


def invite(world, eng, route="business", scope_tier=None, channel="email"):
    r = api(world.assessor).post(f"/api/engagements/{eng['id']}/invitations/",
                                 {"channel": channel, "destination": "pat@example.test", "route": route, "name": "Pat"},
                                 format="json")
    assert r.status_code == 201, r.content
    body = mail.outbox[-1].body
    return r.json(), re.search(r"#/p/([\w-]+)", body).group(1), re.search(r"code is (\d{6})", body).group(1)


def login(token, code):
    anon = APIClient()
    r = anon.post("/api/p/start/", {"token": token, "code": code}, format="json")
    assert r.status_code == 200, r.content
    c = APIClient()
    c.credentials(HTTP_X_PARTICIPANT_TOKEN=r.json()["session"])
    return c


def fill(questions, skip=()):
    out = {}
    for q in questions:
        if q["id"] in skip or q.get("special"):
            continue
        t, opts = q["type"], q["options"]
        v = ("2026-03-01" if t == "date" else "5" if t in ("number", "money", "kg") else "ok" if t == "text"
             else [opts[0][0]] if t == "multi" else opts[0][0])
        out[q["id"]] = {"value": v}
    return out


def test_questionnaire_has_72_reworded_indicator_questions_and_no_part_g():
    ind = [q for q in content.QUESTIONS if q.get("indicator")]
    assert len(ind) == 72 and {q["part"] for q in content.QUESTIONS} == set("ABCDEF")
    text = {q["indicator"]: q["text"] for q in ind}
    assert text["D10-G"] == "Do you hold all the waste licences or registrations you need?"
    assert text["D01-V"] == "Does the business make a profit after all costs?"
    assert len([q for q in ind if q["rapid"]]) == 24  # G and E of each domain


def test_one_time_code_login_locks_after_five_wrong_attempts(world, eng):
    _, token, code = invite(world, eng)
    anon = APIClient()
    for _ in range(5):
        assert anon.post("/api/p/start/", {"token": token, "code": "000000"}, format="json").status_code in (401, 403)
    locked = anon.post("/api/p/start/", {"token": token, "code": code}, format="json")
    assert locked.status_code in (401, 403)
    assert "locked" in locked.json()["detail"]  # says why, and who can fix it
    assert anon.get("/api/p/questionnaire/").status_code in (401, 403)


def test_consent_gates_answers_and_special_information(world, eng):
    _, token, code = invite(world, eng, "individual")
    c = login(token, code)
    assert c.put("/api/p/answers/", {"answers": {"A1.age_band": {"value": "18-24"}}}, format="json").status_code == 403
    assert c.post("/api/p/consent/", {"agreed": False}, format="json").status_code == 400
    assert c.post("/api/p/consent/", {"agreed": True, "special_info": False}, format="json").status_code == 200
    ok = c.put("/api/p/answers/", {"answers": {"A1.age_band": {"value": "18-24"}, "A1.disability": {"value": "yes"}}}, format="json")
    assert ok.status_code == 200 and "A1.disability" not in ok.json()["answers"]  # no special-information consent
    assert c.put("/api/p/answers/", {"answers": {"A1.age_band": {"value": "99"}}}, format="json").status_code == 400
    assert c.put("/api/p/answers/", {"answers": {"A5.weekly": {"value": "-5"}}}, format="json").status_code == 400
    assert c.put("/api/p/answers/", {"answers": {"B2.D01-SA": {"value": "yes"}}}, format="json").status_code == 400  # not in this route


def test_full_business_submission_prefills_but_never_scores(world, eng):
    _, token, code = invite(world, eng, "business")
    c = login(token, code)
    c.post("/api/p/consent/", {"agreed": True}, format="json")
    qs = c.get("/api/p/questionnaire/").json()
    assert qs["participant_reference"].startswith("P-") and {q["part"] for q in qs["questions"]} == set("BCDEF")
    early = c.post("/api/p/submit/")
    assert early.status_code == 400 and early.json()["missing"]
    answers = fill(qs["questions"])
    answers["B2.D10-G"] = {"value": "no"}
    answers["C1.pet.received"] = {"value": "12000", "estimate": True}
    answers["C1.pet.sold"] = {"value": "9000"}
    assert c.put("/api/p/answers/", {"answers": answers}, format="json").status_code == 200
    done = c.post("/api/p/submit/")
    assert done.status_code == 200 and done.json()["status"] == "submitted"
    r = Response.objects.get(engagement_id=eng["id"], indicator__code="D10-G")
    assert r.participant_answer["answer"] == "no" and r.score is None  # self-report only
    ev = Evidence.objects.get(engagement_id=eng["id"], kind="interview")
    assert ev.grade == "C" and ev.access == "restricted"  # grade-C ceiling
    flow = MaterialFlow.objects.get(engagement_id=eng["id"], material="pet")
    assert str(flow.tonnes_in) == "12.000" and str(flow.tonnes_out) == "9.000"
    assert c.put("/api/p/answers/", {"answers": {"B1.main": {"value": "x"}}}, format="json").status_code == 400  # locked once submitted


def test_person_submission_stores_profile_with_special_consent(world, eng):
    _, token, code = invite(world, eng, "individual")
    c = login(token, code)
    c.post("/api/p/consent/", {"agreed": True, "special_info": True}, format="json")
    qs = c.get("/api/p/questionnaire/").json()["questions"]
    answers = fill(qs)
    answers.update({"A1.gender": {"value": "female"}, "A1.disability": {"value": "no"}, "A1.age_band": {"value": "25-35"},
                    "A5.month": {"value": "1800"}})
    c.put("/api/p/answers/", {"answers": answers}, format="json")
    assert c.post("/api/p/submit/").status_code == 200
    from apps.delivery.models import Beneficiary

    b = Beneficiary.objects.get(engagement_id=eng["id"])
    assert b.profile["gender"] == "female" and b.profile["disability"] == "no" and b.profile["income_baseline"] == 1800.0


def test_rapid_screen_shows_only_governance_and_execution_questions(world):
    r = api(world.lead).post("/api/engagements/", {"name": "Screen", "client": world.client.pk, "tier": 1}, format="json").json()
    _, token, code = invite(world, r)
    c = login(token, code)
    ind = [q for q in c.get("/api/p/questionnaire/").json()["questions"] if q.get("indicator")]
    assert len(ind) == 24 and all(q["indicator"].split("-")[1] in ("G", "E") for q in ind)


def test_officer_can_complete_on_behalf_and_it_is_recorded_as_assisted(world, eng):
    meta, token, code = invite(world, eng, "individual")
    c = api(world.assessor)
    login(token, code)  # create the response set
    consent = {"agreed": True}
    r = c.put(f"/api/engagements/{eng['id']}/invitations/{meta['id']}/answers/",
              {"consent": consent, "answers": {"A1.age_band": {"value": "36-45"}}}, format="json")
    assert r.status_code == 200 and r.json()["mode"] == "assisted"
    assert c.get(f"/api/engagements/{eng['id']}/invitations/").json()[0]["status"] == "in_progress"


def test_part_c_system_computes_totals_and_flags_problems():
    out = part_c_checks({"C1.pet.received": "100", "C1.glass.received": "50", "C1.pet.sold": "400",
                         "C2.opening": "0", "C2.received": "150", "C2.sold": "100", "C2.residue": "10", "C2.closing": "20",
                         "C3.in.sales": "1000", "C3.in.grants": "500", "C4.paid_total": "100", "C4.paid_electronic": "30",
                         "C4.paid_cash": "50"})
    assert out["C1_total_received"] == "150" and out["money_in"] == "1500"
    assert any("more sold than received" in w for w in out["warnings"])
    assert any("Mass balance" in w for w in out["warnings"])
    assert any("does not equal total paid" in w for w in out["warnings"])


def test_a_client_user_cannot_invite(world, eng):
    r = api(world.contributor).post(f"/api/engagements/{eng['id']}/invitations/", {"destination": "a@b.c"}, format="json")
    assert r.status_code in (403, 404)


def test_staff_see_progress_and_can_send_a_reminder_with_a_fresh_code(world, eng):
    inv, token, code = invite(world, eng, "business")
    row = api(world.assessor).get(f"/api/engagements/{eng['id']}/invitations/").json()[0]
    assert row["status"] == "invited" and row["answered"] == 0 and row["total"] > 0
    assert {p["part"] for p in row["parts"]} >= {"B", "C"}

    c = login(token, code)
    c.post("/api/p/consent/", {"agreed": True}, format="json")
    qs = c.get("/api/p/questionnaire/").json()["questions"]
    first = next(q for q in qs if q["part"] == "B" and not q.get("special"))
    c.put("/api/p/answers/", {"answers": fill([first])}, format="json")
    row = api(world.assessor).get(f"/api/engagements/{eng['id']}/invitations/").json()[0]
    assert row["status"] == "in_progress" and row["answered"] == 1

    mail.outbox.clear()
    r = api(world.assessor).post(f"/api/engagements/{eng['id']}/invitations/{inv['id']}/resend/")
    assert r.status_code == 200
    new_token = re.search(r"#/p/([\w-]+)", mail.outbox[-1].body).group(1)
    new_code = re.search(r"code is (\d{6})", mail.outbox[-1].body).group(1)
    assert APIClient().post("/api/p/start/", {"token": token, "code": code}, format="json").status_code in (401, 403)
    assert APIClient().post("/api/p/start/", {"token": new_token, "code": new_code}, format="json").status_code == 200


def test_reminder_refused_for_revoked_and_for_clients(world, eng):
    inv, _, _ = invite(world, eng, "individual")
    assert api(world.viewer).post(f"/api/engagements/{eng['id']}/invitations/{inv['id']}/resend/").status_code in (403, 404)
    api(world.assessor).post(f"/api/engagements/{eng['id']}/invitations/{inv['id']}/revoke/")
    assert api(world.assessor).post(f"/api/engagements/{eng['id']}/invitations/{inv['id']}/resend/").status_code == 400


def test_translations_are_used_only_where_entered_and_fall_back_to_english(world, eng):
    from apps.methodology.models import Question
    _, token, code = invite(world, eng, "individual")
    c = login(token, code)
    en = c.get("/api/p/questionnaire/").json()
    assert [l["code"] for l in en["languages"]] == ["en"]  # no translations yet: no language pick that changes nothing
    from apps.assessments.models import Engagement
    q = Question.objects.filter(version=Engagement.objects.get(pk=eng["id"]).methodology, part="A", type="choice").first()
    q.translations = {"zu": {"text": "Isiphi ulimi?", "options": {q.options[0][0]: "Inketho yokuqala"}}}
    q.save()
    zu = c.get("/api/p/questionnaire/?lang=zu").json()
    assert "zu" in [l["code"] for l in zu["languages"]] and zu["language"] == "zu"
    got = next(x for x in zu["questions"] if x["id"] == q.code)
    assert got["text"] == "Isiphi ulimi?" and got["options"][0][1] == "Inketho yokuqala"
    assert got["options"][0][0] == q.options[0][0] and got["options"][1:] == q.options[1:]  # values never change; missing labels stay English
    assert "_t" not in got
    other = next(x for x in zu["questions"] if x["id"] != q.code)
    assert other["text"] == next(x for x in en["questions"] if x["id"] == other["id"])["text"]  # untranslated question stays English
    af = c.get("/api/p/questionnaire/?lang=af").json()
    assert next(x for x in af["questions"] if x["id"] == q.code)["text"] == next(x for x in en["questions"] if x["id"] == q.code)["text"]


def test_the_start_limit_follows_the_link_not_the_address(world, eng, monkeypatch):
    from django.core.cache import cache
    from apps.questionnaire.views import LinkThrottle, OtpThrottle
    cache.clear()
    monkeypatch.setitem(LinkThrottle.THROTTLE_RATES, "otp_link", "3/hour")
    monkeypatch.setitem(OtpThrottle.THROTTLE_RATES, "otp", "100/hour")
    _, t1, c1 = invite(world, eng)
    _, t2, c2 = invite(world, eng)
    anon = APIClient()
    for _ in range(3):
        assert anon.post("/api/p/start/", {"token": t1, "code": c1}, format="json").status_code == 200
    assert anon.post("/api/p/start/", {"token": t1, "code": c1}, format="json").status_code == 429  # this link is used up
    assert anon.post("/api/p/start/", {"token": t2, "code": c2}, format="json").status_code == 200  # same address, other link
    cache.clear()
