"""A real client's filled-in paper questionnaire (Waste to Work field form, edition 1.0), keyed in the way an officer
would capture it in assisted mode. Development/demo data only.

The participant's identity (name, cellphone, area, business, registration number, site) is NOT in this file or in git.
It is read from the PAPER_FORM_IDENTITY environment variable (JSON), else a git-ignored file,
`backend/private/paper_form_identity.json` (or the path in PAPER_FORM_IDENTITY_FILE), with keys name, phone, area, business, enterprise, entrepreneur, registration, site_address.
Without that file, placeholders are used.

How the paper conventions are keyed (this is the rule the officer follows):
  * "N/A" or "?" or a blank on a figure        -> no value, `unknown` flag on (the answer exists, the data does not)
  * a figure with the wrong kind of mark in it -> same as above (e.g. a tick in "days a week", a place name in m²)
  * a date written where a year is asked       -> the year
  * "Part G officer only" is never served to participants, so it is not part of this record.
The form has no ticked consent box or signature; consent is recorded as given on paper, as confirmed by the owner."""

import json
import os
from pathlib import Path

from apps.assessments import services as s
from apps.assessments.models import Engagement
from apps.core.models import Organisation
from apps.questionnaire import content

PLACEHOLDER = {"name": "Sample participant", "phone": "", "area": "", "business": "Sample E-waste Recycling",
               "enterprise": "Sample E-waste Recycling", "entrepreneur": "Sample participant",
               "registration": "", "site_address": ""}
PRIVATE_FILE = Path(__file__).resolve().parents[2] / "private" / "paper_form_identity.json"


def identity():
    """Placeholders, overridden by the JSON in PAPER_FORM_IDENTITY (an environment variable, for hosted demos), else by
    the private file."""
    raw = os.environ.get("PAPER_FORM_IDENTITY")
    path = Path(os.environ.get("PAPER_FORM_IDENTITY_FILE") or PRIVATE_FILE)
    given = json.loads(raw) if raw else json.loads(path.read_text()) if path.is_file() else {}
    return {**PLACEHOLDER, **given}


ID = identity()
ENGAGEMENT = f"{ID['enterprise']}: baseline diagnostic" if ID["enterprise"] != PLACEHOLDER["enterprise"] \
    else "Sample E-waste Recycler: paper-form baseline"
CLIENT = f"{ID['enterprise']} (Pty) Ltd" if ID["enterprise"] != PLACEHOLDER["enterprise"] else "Sample E-waste Recycler (Pty) Ltd"
PHONE = ID["phone"] or "0820000000"
UNKNOWN = object()  # paper said N/A, ? or was blank / unusable


def _all(prefix, value):
    return {q["id"]: value for q in content.QUESTIONS if q["id"].startswith(prefix)}


def _pick(prefix, keys, value):
    return {f"{prefix}.{k}": value for k in keys}


def _scale(prefix, rows):
    return {f"{prefix}.{k}": v for k, v in rows.items()}


# ---------------------------------------------------------------------------------------------------- Part A
A = {
    "A1.name": ID["name"], "A1.phone": PHONE, "A1.area": ID["area"] or UNKNOWN, "A1.municipality": "Elias Motsoaledi",
    "A1.business": ID["business"],
    "A1.age_band": "25-35", "A1.language": "en",
    "A2.school": "g8_11", "A2.dependants": 4, "A2.waste_main": "yes", "A2.other_income": ["family"], "A2.bank": "yes",
    "A2.phone_type": "smart", "A2.whatsapp": "yes", "A2.data": "sometimes",
    "A3.years": "1_3", "A3.how": ["owner"],
    "A3.work": ["collect", "trolley", "sort", "weigh", "bale", "drive", "buy_sell", "supervise", "process"],
    "A3.days": UNKNOWN,  # a tick was written in the box, not a number
    "A3.hours": UNKNOWN, "A3.move": ["wheelbarrow"], "A3.trolley_own": "none", "A3.trolley_kg": UNKNOWN,
    "A3.trolley_loads": UNKNOWN, "A3.sawprs": "never_heard", "A3.association": "yes",
    "A3.where": ["streets", "landfill", "garden", "buyback", "recycling"],
    "A4.materials": ["cardboard", "paper", "pet", "ewaste"],
    # A5: money fields all "N/A" while the band says "No income" and waste is the main earning: kept as written.
    "A5.weekly": UNKNOWN, "A5.month": UNKNOWN, "A5.costs": UNKNOWN, "A5.kg_week": UNKNOWN, "A5.stipend": UNKNOWN,
    "A5.regular": "sometimes", "A5.know_prices": "some", "A5.slips": "always", "A5.paid": "bank", "A5.band": "none",
    "A8.injury_days": 0,
    "A9.own_business": "yes", "A9.started": "yes", "A9.new_customer": "yes", "A9.managed": "yes", "A9.training": "yes",
    "A9.compare": "always", "A9.save": "regularly", "A9.prefer": "either",
    "A9.r1000": "I would buy tools and safety gloves and e-waste.",
    "A9.two_buyers": "I would choose the buyer who pays a fair price, pays on time and is honest.",
    "A9.trolley_broke": "I would try to fix it myself first. If I cannot fix it I would borrow a trolley from someone.",
    "A9.earn_more": "I talk to more people and I look for new customers.",
    "A10.help": [o[0] for o in next(q for q in content.QUESTIONS if q["id"] == "A10.help")["options"]],  # every box ticked
}
A.update(_all("A2.rwn.", "own"))
A.update(_all("A6.skill.", "own"))
A["A6.skill.elanora"] = "help"
A.update(_all("A6.training.", "not_trained"))
A["A6.training.site"] = "trained"
A.update(_pick("A7.kit", ["gloves", "boots", "overalls", "vest", "mask"], "working"))
A.update(_pick("A7.kit", ["trolley", "wheels", "bags", "tools", "wheelbarrow", "glasses", "raincoat", "storage"], "none"))
A.update(_scale("A8.safety", {"water": "yes", "toilet": "no", "wash": "no", "safe_store": "yes", "wear_ppe": "yes",
                              "vehicles": "yes", "needles": "sometimes", "injured": "no", "stolen": "no", "harassed": "no"}))

# ---------------------------------------------------------------------------------------------------- Part B
B1 = {
    "B1.enterprise": ID["enterprise"], "B1.entrepreneur": ID["entrepreneur"],
    "B1.municipality": "Elias Motsoaledi", "B1.district": "Sekhukhune",
    "B1.year_started": 2025,  # written as the date 12/12/2025; the form asks for the year
    "B1.registration": ID["registration"] or UNKNOWN,
    "B1.site_address": ID["site_address"] or UNKNOWN,  # on the form the line runs off the page: the end is missing
    "B1.sites": UNKNOWN, "B1.owners": 1,  # "I am the owner"
    "B1.paid_perm": UNKNOWN, "B1.paid_part": UNKNOWN, "B1.unpaid": UNKNOWN, "B1.hours_week": UNKNOWN,
    "B1.suppliers": UNKNOWN, "B1.sales_year": UNKNOWN,
    "B1.type": "company", "B1.activities": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"],
    "B1.main": "E-waste recycling", "B1.other": "Weaving",
}
Y, P, N, DK, NA = "yes", "partly", "no", "dk", "na"
DOMAINS = {  # six answers in dimension order: SA, G, C, E, I, V
    "D01": [P, Y, DK, P, N, NA], "D02": [Y, Y, Y, Y, N, N], "D03": [Y, N, Y, N, N, P], "D04": [Y, Y, Y, Y, Y, N],
    "D05": [Y, Y, N, N, Y, DK], "D06": [Y, Y, Y, Y, Y, P], "D07": [N, NA, NA, NA, Y, Y], "D08": [Y, NA, N, Y, N, N],
    "D09": [Y, Y, P, Y, Y, Y], "D10": [Y, Y, N, N, N, N], "D11": [Y, P, N, N, DK, NA], "D12": [Y, Y, Y, P, Y, P],
}
B2 = {f"B2.{d}-{dim}": a for d, row in DOMAINS.items() for dim, a in zip(content.DIMS, row)}
B2.update({
    "B2.D01.goal": "I want to grow my business.", "B2.D01.blocker": "Lack of money to buy materials; lack of transport.",
    "B2.D03.bank": "yes", "B2.D03.mix": "no", "B2.D03.records": ["notebook"], "B2.D03.cash_check": "daily",
    "B2.D03.owed_to_you": UNKNOWN, "B2.D03.you_owe": UNKNOWN, "B2.D03.funding_before": ["none"],
    "B2.D06.sell_to": ["buyback", "recyclers", "scrap", "manufacturers", "coops", "other"],
    "B2.D08.transport": ["trolley", "bags", "own", "hired", "municipal", "buyer"],
})
B2.update(_scale("B2.D09.elanora", {"registered": "no", "login": "yes", "collected": "no", "sold": "no",
                                    "attendance": "no", "reports": "no"}))
NEED = {"trolleys": 4, "wheelbarrows": 3, "scales": 3, "sorting_tables": 6, "storage_cages": 2, "balers": 4,
        "forklifts": 4, "bakkies": 4, "trucks": 4, "shredders": 4}
for _e, _n in NEED.items():
    B2[f"B2.D05.equip.{_e}.have"] = 0
    B2[f"B2.D05.equip.{_e}.work"] = UNKNOWN  # "N/A": none owned, so none work
    B2[f"B2.D05.equip.{_e}.need"] = _n

# ---------------------------------------------------------------------------------------------------- Part C
# Every figure is "?" and the reporting month (C.month) is blank, so nothing is stored as a monthly record.
C = {q["id"]: UNKNOWN for q in content.QUESTIONS if q["part"] == "C"}

# ---------------------------------------------------------------------------------------------------- Parts D, E, F
HAVE, APPLIED, NONE, UNSURE = "have", "applied", "none", "unsure"
DOC_ANSWERS = [HAVE, HAVE, HAVE, HAVE, HAVE, HAVE, NONE, NONE, NONE, APPLIED, UNSURE, NONE, HAVE, NONE, NONE, HAVE, NONE, NONE]
D = {f"D1.{i + 1:02d}": a for i, a in enumerate(DOC_ANSWERS)}
D.update({"D2.need": "yes", "D2.amount": 50000, "D2.jobs": 4,
          "D2.ready.quotes": "unsure", "D2.ready.maintenance": "unsure", "D2.ready.storage": "yes",
          "D2.ready.operators": "yes", "D2.ready.increase": "yes",
          "D2.purpose": ["ppe", "tools", "vehicles", "sorting", "balers", "machinery", "capital", "site", "training",
                         "technology", "registration"]})
E = _scale("E1.site", {"permanent": "no", "permission": "yes", "space": "no", "fenced": "no", "security": "yes",
                       "electricity": "no", "water": "yes", "toilets": "yes", "shelter": "yes", "storage": "yes",
                       "truck": "no", "extinguishers": "no", "first_aid": "no", "hazard_area": "yes", "drainage": "yes"})
E.update({"E1.area": UNKNOWN,  # a place name was written where square metres are asked
          "E1.owner": "municipality", "E2.ewaste": "Dismantling e-waste."})
F = {
    "F1.challenges": ["waste", "site", "transport", "transport_cost", "buyers", "money", "tools", "coop", "theft",
                      "municipal", "funding", "registration", "technology"],
    "F2.1.problem": "No laptop", "F2.1.help": "A place to work", "F2.2.problem": "No security", "F2.2.help": "Transport",
    "F2.3.problem": "No land for my business", "F2.3.help": "Money",
    "F3.kg": 500, "F3.income": 100000, "F3.workers": 2, "F3.materials": "New products from weaving material.",
    "F3.equipment": "Tools", "F3.goal": "I want to grow my business, get more customers and earn more money to support my family.",
}

ANSWERS = {**A, **B1, **B2, **C, **D, **E, **F}


def payload(allowed_ids):
    """question id -> {value, unknown}; refuses an answer that is not a question in the bank."""
    out = {}
    for qid, v in ANSWERS.items():
        if qid not in allowed_ids:
            raise KeyError(f"paper form answer {qid} is not a question in the bank")
        out[qid] = {"value": None, "unknown": True} if v is UNKNOWN else {"value": v}
    return out


def seed_paper_form(users, scm, log=print):
    """Create the sample engagement and submit the transcribed paper form through the real services. Idempotent."""
    from apps.questionnaire import services as q
    from apps.questionnaire.models import ResponseSet

    if Engagement.objects.filter(name=ENGAGEMENT).exists():
        log(f"  skip (exists): {ENGAGEMENT}")
        return None
    client, _ = Organisation.objects.get_or_create(name=CLIENT, kind="client", parent=scm)
    eng = s.create_engagement(users["lee"], {"name": ENGAGEMENT, "client": client.pk, "tier": 2, "segments": ["S7"],
                                             "period_start": "2026-12-01", "period_end": "2027-03-31"})
    eng.assessor = users["ann"]
    eng.save()
    original = q.send_message
    q.send_message = lambda *a, **k: None  # no messages from seed data
    try:
        inv, _ = q.invite(users["lee"], eng, {"channel": "sms", "destination": PHONE, "route": "individual_business",
                                              "role": "owner", "name": ID["name"]})
    finally:
        q.send_message = original
    rs = ResponseSet.objects.get_or_create(invitation=inv)[0]
    rs.mode = "assisted"
    rs.save()
    q.give_consent(inv, {"agreed": True, "special_info": False})
    rs.refresh_from_db()
    rs.consent = {**rs.consent, "how": "paper (no box ticked or signature on the form; owner confirms consent is in place)"}
    rs.save(update_fields=["consent"])
    allowed = {x["id"] for x in q.questions_for(inv)}
    q.save_answers(inv, payload(allowed), by="officer")
    q.submit(inv)
    log(f"  {eng.reference:<22} paper questionnaire keyed in: {ENGAGEMENT}")
    assess_provisionally(users, eng, log)
    return eng


# ---------------------------------------------------------------------------------------------------- assessment
SCORE = {"yes": 3, "partly": 2, "no": 1}  # provisional, from the client's own answer; never above 3 without evidence
GATES = {"G1": "pending", "G2": "pass", "G3": "pending", "G4": "pending", "G5": "pending", "G6": "fail",
         "G7": "pass", "G8": "fail"}  # as ticked by the field officer in Part G of the paper form


def assess_provisionally(users, eng, log=print):
    """Provisional assessment from the client's own answers, then the review steps up to Approved, and draft reports.

    Every score is Grade C ("credible interview evidence; provisional only") and says so. "Don't know" and
    "Doesn't apply" answers are left unscored, so the risk view shows them as unknown rather than low. Gate results
    are the officer's ticks from Part G. Nothing is published: the reports are marked as drafts."""
    from apps.delivery import services as ds
    from apps.reports import builder, render
    from apps.reports.models import Report
    from apps.reports.views import _store

    ann, rev, lee = users["ann"], users["rev"], users["lee"]
    for code in [i for i in (r.indicator.code for r in eng.responses.select_related("indicator"))]:
        a = ANSWERS.get(f"B2.{code}")
        if a in SCORE:
            s.save_response(ann, eng, code, {
                "score": SCORE[a], "grade": "C", "target": 3,
                "rationale": f"Provisional: scored from the client's own answer ('{a}') on the paper questionnaire. "
                             "Not yet verified against documents or a site visit."})
        else:
            s.save_response(ann, eng, code, {
                "rationale": "Left unscored: the client answered "
                             f"'{'don' + chr(39) + 't know' if a == DK else 'does not apply'}'. Verify on site."})
    ev = s.add_evidence(ann, eng, {"title": "Officer evidence check: documents and site (paper form, Part G)", "grade": "B",
                                   "kind": "observation", "source": "Field officer, paper questionnaire Part G"})
    for code, status in GATES.items():
        s.set_gate(ann, eng, code, {"status": status, "evidence": [ev.pk] if status == "pass" else []})
    ds.recommend(lee, eng)
    for to, actor in (("submitted", ann), ("technical_review", rev), ("approved", rev)):
        s.transition(actor, eng, to)
    eng.refresh_from_db()
    snap = eng.snapshots.filter(superseded=False).latest("id")
    for rtype in ("full", "risk", "owner"):
        doc = builder.BUILDERS[rtype](snap.data, True)
        r = Report(engagement=eng, snapshot=snap, type=rtype, generated_by=lee)
        r.docx_path, r.docx_sha256 = _store(f"{eng.reference}-{rtype}.docx", render.to_docx(doc))
        r.pdf_path, r.pdf_sha256 = _store(f"{eng.reference}-{rtype}.pdf", render.to_pdf(doc))
        r.save()
    log(f"  {eng.reference:<22} provisional assessment approved; draft reports generated")
