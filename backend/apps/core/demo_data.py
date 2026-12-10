"""Development-only portfolio of dummy engagements: different sectors, maturity, evidence quality and workflow
stages, so every screen (portfolio, risk matrix, dashboard, findings, reports) has something to show.
Everything is fictional. Idempotent: a scenario whose engagement name already exists is skipped."""

import random
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.assessments import services as s
from apps.assessments.models import Engagement
from apps.core.models import Organisation, User
from apps.delivery import services as ds
from apps.delivery.models import Intervention, KPIObservation, MaterialFlow
from apps.methodology.models import Domain, Indicator
from apps.reports import builder, render
from apps.reports.models import Report
from apps.reports.views import _store

DIMS = ["SA", "G", "C", "E", "I", "V"]
CRITICAL = {"D02-G", "D03-G", "D04-G", "D04-E", "D07-G", "D10-G", "D10-E"}
TF01 = {"D01": [3, 2, 3, 2, 2, 2], "D02": [2, 1, 2, 2, 1, 2], "D03": [2, 1, 2, 1, 1, 2], "D04": [2, 1, 2, 1, 1, 2],
        "D05": [3, 2, 3, 3, 2, 3], "D06": [3, 2, 2, 2, 2, 2], "D07": [3, 1, 3, 3, 2, 2], "D08": [3, 2, 3, 3, 2, 3],
        "D09": [1, 1, 1, 1, 1, 1], "D10": [2, 1, 1, 1, 1, 2], "D11": [3, 3, 3, 3, 2, 3], "D12": [2, 2, 2, 2, 2, 2]}

# name, segments, tier, fte, turnover, base maturity by domain (default), spread, stage, extras
SCENARIOS = [
    dict(client="Acme Recyclers (Pty) Ltd", name="Acme Recyclers: buy-back centre diagnostic", segs=["S2"], tier=2, fte=30,
         turnover="2400000", tf01=True, stage="published", findings=True, kpis=True, flow=True, reports=True, funder=True),
    dict(client="GreenLoop Collections", name="GreenLoop Collections: fleet and routes diagnostic", segs=["S1"], tier=2, fte=45,
         turnover="9800000", base=3.0, spread=0.9, stage="approved", findings=True, kpis=True, reports=True,
         weak={"D08": 1.8, "D04": 2.0}),
    dict(client="Karoo Compost Works", name="Karoo Compost Works: composting diagnostic", segs=["S5"], tier=2, fte=18,
         turnover="3100000", base=4.0, spread=0.6, stage="technical_review", kpis=True),
    dict(client="Phakama Reclaimers Co-op", name="Phakama Reclaimers Co-op: first diagnostic", segs=["S2"], tier=2, fte=12,
         turnover="650000", base=1.2, spread=0.8, stage="draft", partial=0.6, findings=True, gates_fail=True),
    dict(client="Metro Tyre Recyclers", name="Metro Tyre Recyclers: fire and compliance diagnostic", segs=["S8"], tier=2, fte=60,
         turnover="18500000", base=2.6, spread=1.0, stage="submitted", red_flag="D10-E", findings=True, gates_fail=True,
         weak={"D10": 1.0, "D04": 1.5}),
    dict(client="Ubuntu Plastics", name="Ubuntu Plastics: rapid screen", segs=["S4"], tier=1, fte=22, turnover="4200000",
         base=2.4, spread=0.9, stage="draft", rapid=True),
    dict(client="Soweto Glass Drop-off", name="Soweto Glass Drop-off: baseline diagnostic", segs=["S2"], tier=2, fte=8,
         turnover="900000", base=2.2, spread=1.0, stage="draft", partial=0.85, findings=True),
]


# Participants per engagement. state: submitted | in_progress | invited | help (asked for an officer)
PARTICIPANTS = {
    "Acme Recyclers: buy-back centre diagnostic": [("Thandi Nkosi", "owner", "individual", "submitted", "self")],  # engagement is published: only Part A is stored
    "Phakama Reclaimers Co-op: first diagnostic": [
        ("Lerato Mokoena", "member", "individual", "submitted", "assisted"), ("Sipho Dlamini", "waste_picker", "individual", "submitted", "self"),
        ("Nomsa Khumalo", "owner", "business", "submitted", "assisted"), ("Bongani Zulu", "member", "individual", "help", "self")],
    "Soweto Glass Drop-off: baseline diagnostic": [
        ("Palesa Molefe", "owner", "individual_business", "submitted", "self"), ("Themba Ndlovu", "worker", "individual", "in_progress", "self"),
        ("Zanele Sithole", "worker", "individual", "invited", "self")],
    "Ubuntu Plastics: rapid screen": [("Ruan Botha", "owner", "business", "submitted", "self")],
    "Demo Recyclers: baseline diagnostic": [("Ayanda Mthembu", "owner", "business", "submitted", "self"),
                                            ("Kagiso Mahlangu", "worker", "individual", "submitted", "self")],
}
YES_RANK = {"yes": 3, "partly": 2, "no": 1}


def _answer(qn, rng, score_of, fte, balanced):
    """A plausible answer for one question. Indicator questions follow the officer's score, a little optimistically,
    so the assessor sees realistic self-report-versus-evidence differences."""
    qid, t = qn["id"], qn["type"]
    opts = [o[0] for o in qn.get("options") or []]
    ind = qn.get("indicator")
    if ind:
        sc = score_of.get(ind)
        pick = "dk" if sc is None else "yes" if sc >= 3 else "partly" if sc == 2 else "no"
        if sc is not None and rng.random() < 0.3:  # optimism
            pick = {"no": "partly", "partly": "yes"}.get(pick, pick)
        return pick if pick in opts else rng.choice(opts), rng.random() < 0.2
    if qid == "C.month":
        return "2026-11-01", False
    if qid.startswith("C1."):
        _, m, f = qid.split(".")
        if m not in ("pet", "cardboard", "glass"):
            return None, False
        base = {"pet": 4200, "cardboard": 6500, "glass": 3100}[m]
        return {"received": base, "sold": int(base * 0.82), "sales": int(base * 0.82 * {"pet": 4.2, "cardboard": 1.6, "glass": 0.9}[m])}.get(f), True
    c2 = {"C2.opening": 1000, "C2.received": 13800, "C2.sold": 11316, "C2.residue": 900, "C2.other_out": 100,
          "C2.closing": 2484 if balanced else 1100}
    if qid in c2:
        return c2[qid], True
    if qid == "C4.paid_total":
        return 21000, False
    if qid == "C4.paid_electronic":
        return 6000, False
    if qid == "C4.paid_cash":
        return 15000, False
    if qid == "C5.injuries_lost":
        return rng.choice([0, 1, 2]), False
    if qid == "C5.hours":
        return 3200, False
    if t == "scale":
        return rng.choice(opts), False
    if t == "choice":
        return rng.choice(opts), False
    if t == "multi":
        return rng.sample(opts, min(len(opts), rng.randint(1, 2))), False
    if t == "date":
        return "2026-11-01", False
    if t in ("number", "kg", "money"):
        if "year" in qid:
            return rng.randint(2012, 2024), False
        if qid in ("B1.paid_perm",):
            return fte, False
        if t == "money":
            return rng.choice([4500, 18000, 85000, 240000, 1200000]), True
        if t == "kg":
            return rng.choice([350, 1800, 9000]), True
        return rng.randint(1, 8), False
    return {"B2.D01.goal": "Get a registered site and a second baler.", "B2.D01.blocker": "No money for the licence application.",
            "B1.registration": "2019/123456/07", "B1.site_address": "12 Industrial Road", "B1.municipality": "City of Johannesburg",
            "B1.district": "Region F"}.get(qid, "Demo answer"), False


def seed_questionnaires(users, log=print):
    """Invitations in every state, answered the way real participants would. Skips engagements that already have any."""
    from apps.questionnaire import services as q
    from apps.questionnaire.models import ResponseSet

    original = q.send_message
    q.send_message = lambda *a, **k: None  # no emails or texts from seed data; restored below
    try:
        return _seed_questionnaires(q, ResponseSet, users, log)
    finally:
        q.send_message = original


def _seed_questionnaires(q, ResponseSet, users, log):
    done = 0
    for name, people in PARTICIPANTS.items():
        eng = Engagement.objects.filter(name=name).first()
        if eng is None or eng.invitations.exists():
            continue
        rng = random.Random("q:" + name)
        score_of = {r.indicator.code: r.score for r in eng.responses.select_related("indicator")}
        for who, role, route, state, mode in people:
            n = eng.invitations.count() + 1
            # ponytail: invite() without the one-time code step; consent and answers go through the real services
            inv, _ = q.invite(users["lee"], eng, {"channel": "email", "destination": f"demo.{eng.pk}.{n}@example.test", "route": route,
                                                  "role": role, "name": who})
            if state == "invited":
                continue
            rs = ResponseSet.objects.get_or_create(invitation=inv)[0]
            rs.mode = mode
            rs.save()
            q.give_consent(inv, {"agreed": True, "special_info": False})
            qs = [x for x in q.questions_for(inv) if not x.get("special")]
            if state == "in_progress":
                qs = qs[: len(qs) // 3]
            payload = {}
            for qn in qs:
                v, est = _answer(qn, rng, score_of, eng.fte or 10, balanced=(eng.pk % 2 == 0))
                if v is not None:
                    payload[qn["id"]] = {"value": v, "estimate": est}
            q.save_answers(inv, payload, by="officer" if mode == "assisted" else "self")
            if state == "help":
                q.request_help(inv)
            if state == "submitted":
                q.submit(inv)
            done += 1
        log(f"  {eng.reference:<22} questionnaires: {', '.join(f'{p[0]} ({p[3]})' for p in people)}")
    return done


DEMO_NAMES = {sc["name"] for sc in SCENARIOS} | {"Demo Recyclers: baseline diagnostic", "Sample E-waste Recycler: paper-form baseline"}
from apps.core.demo_paper_form import ENGAGEMENT as _PAPER_FORM_ENGAGEMENT  # noqa: E402

DEMO_NAMES.add(_PAPER_FORM_ENGAGEMENT)


def _scores(sc, rng):
    out = {}
    for d, row in TF01.items():
        for dim, tf in zip(DIMS, row):
            code = f"{d}-{dim}"
            if sc.get("tf01"):
                out[code] = tf
                continue
            base = sc.get("weak", {}).get(d, sc["base"])
            val = round(min(5, max(0, base + rng.uniform(-sc["spread"], sc["spread"]))))
            if sc.get("base", 3) < 2 and code in CRITICAL:  # struggling enterprises have real critical gaps
                val = min(val, 1)
            out[code] = val
    return out


def _grade(rng, code):
    if code in CRITICAL:
        return "A" if rng.random() < 0.4 else "B"
    return rng.choices(["A", "B", "C"], [0.2, 0.55, 0.25])[0]


def _proof(user, eng, codes, title):
    up = SimpleUploadedFile("proof.pdf", b"%PDF-1.4 demo evidence for " + title.encode(), content_type="application/pdf")
    return s.add_evidence(user, eng, {"title": title, "grade": "B", "kind": "document", "source": "Demo data"}, up, codes)


def _run_scenario(sc, users, scm, log):
    if Engagement.objects.filter(name=sc["name"]).exists():
        log(f"  skip (exists): {sc['name']}")
        return None
    rng = random.Random(sc["name"])
    client, _ = Organisation.objects.get_or_create(name=sc["client"], kind="client", parent=scm)
    for uname, role in ((f"view_{sc['client'].split()[0].lower()}", "client_viewer"),):
        u, _ = User.objects.get_or_create(username=uname, defaults={"role": role, "organisation": client})
        u.set_password("demo-pass-2026")
        u.save()
    lee, ann, rev = users["lee"], users["ann"], users["rev"]
    eng = s.create_engagement(lee, {"name": sc["name"], "client": client.pk, "tier": sc["tier"], "segments": sc["segs"],
                                    "fte": sc["fte"], "turnover_zar": sc["turnover"], "period_start": "2026-07-01",
                                    "period_end": "2026-12-31", "funding_requested_zar": "1500000"})
    eng.assessor = ann
    eng.save()

    scores = _scores(sc, rng)
    rapid = set(Indicator.objects.filter(version=eng.methodology, rapid_screen=True).values_list("code", flat=True))
    scored_codes = []
    for code, score in scores.items():
        if sc.get("rapid") and code not in rapid:
            continue
        if sc.get("partial") and rng.random() > sc["partial"] and code not in CRITICAL:
            continue  # left unscored: the risk view must show these as unknown, not low
        grade = _grade(rng, code)
        body = {"score": score, "grade": grade, "target": 4 if sc.get("base", 0) >= 3.5 else 3,
                "rationale": "Demo data: observed on site visit."}
        if sc.get("red_flag") == code:
            body.update(red_flag=True, red_flag_note="Stacked tyres within 2 m of the boundary fence; no fire break.")
        if code in ("D05-I",) and not sc.get("tf01"):
            body["rationale"] = "Weigh slips kept, but no monthly reconciliation."
        s.save_response(ann, eng, code, body)
        scored_codes.append(code)

    if sc["tier"] > 1:
        crit_scored = [c for c in scored_codes if c in CRITICAL]
        ev = _proof(ann, eng, crit_scored, "Site inspection pack and records")
        gates = list(eng.gates.select_related("gate"))
        for i, g in enumerate(gates):
            if sc.get("gates_fail"):
                st = "fail" if g.gate.code in ("G5", "G6") else "conditional" if g.gate.code in ("G2", "G8") else "pass"
            else:
                st = "conditional" if g.gate.code == "G5" and sc.get("base", 3) < 3.5 else "pass"
            data = {"status": st, "evidence": [ev.pk] if st == "pass" else []}
            if st == "conditional":
                data.update(condition_text="Provide the document within 60 days.", due_date="2027-02-28")
            s.set_gate(ann, eng, g.gate.code, data)

    if sc.get("findings"):
        weakest = sorted(((scores[c], c) for c in scored_codes if c in CRITICAL))[:3]
        text = {"D03-G": ("Cash payments cannot be traced", "No daily cash-up; purchases not matched to weigh slips.", "Losses and fraud cannot be detected."),
                "D10-E": ("Fire risk in storage", "Stacks too high with no fire breaks.", "A fire could close the site and void insurance."),
                "D04-E": ("Unsafe machine operation", "Baler operated without lock-out or certified operators.", "Serious injury and a stop-work order are likely."),
                "D10-G": ("No licence or registration", "Activities may need registration that has not been applied for.", "Enforcement action and loss of funding eligibility."),
                "D02-G": ("Statutory compliance is incomplete", "Tax, UIF or COIDA standing is not evidenced.", "Penalties and ineligibility for public funding."),
                "D04-G": ("Labour and safety rules not followed", "No safety file or incident register.", "Fines and worker harm."),
                "D07-G": ("Scale accuracy is disputed", "No calibration certificate; sellers complain.", "Loss of supplier trust and legal exposure.")}
        for _, code in weakest:
            t, sy, im = text[code]
            ds.save_finding(lee, eng, {"title": t, "symptom": sy, "implication": im, "indicator_codes": [code],
                                       "severity": "high", "shared": True})

    if sc["tier"] > 1 and sc["stage"] != "draft" or sc.get("findings") and sc["tier"] > 1:
        made = ds.recommend(lee, eng)
        for n, iv in enumerate(sorted(made, key=lambda i: (i.priority or "Z", i.pk))[:10]):
            ds.update_intervention(lee, iv, {"owner": rng.choice(["Owner", "Operations manager", "Bookkeeper", "SCM mentor"]),
                                             "due_date": f"2027-0{1 + n % 6}-15"})
            if sc["stage"] in ("approved", "published", "technical_review", "submitted"):
                try:
                    ds.decide(lee, iv, "approved")
                except Exception:  # sequencing rules can legitimately hold an item back
                    pass

    if sc.get("kpis"):
        for i, (p, v) in enumerate((("2026-07-01", 38), ("2026-09-01", 44), ("2026-11-01", 51))):
            KPIObservation.objects.update_or_create(engagement=eng, kpi="recovery_rate", period=p,
                                                    defaults={"unit": "%", "direction": "higher", "actual": Decimal(v + rng.randint(-2, 2)), "target": Decimal(60), "baseline": Decimal(38)})
        for p, v in (("2026-07-01", 7.5), ("2026-09-01", 9.0), ("2026-11-01", 6.2)):
            KPIObservation.objects.update_or_create(engagement=eng, kpi="mass_balance_variance", period=p,
                                                    defaults={"unit": "%", "direction": "zero", "actual": Decimal(str(v)), "target": Decimal(5)})
    if sc.get("flow"):
        for p, mat, tin, tout, res in (("2026-09-01", "pet", 24, 17, 2.4), ("2026-10-01", "pet", 28, 21, 2.9), ("2026-11-01", "pet", 31, 22, 3.6),
                                       ("2026-09-01", "cardboard", 40, 31, 1.5), ("2026-10-01", "cardboard", 44, 35, 1.8)):
            MaterialFlow.objects.create(engagement=eng, period=p, material=mat, stock_open=Decimal(3), tonnes_in=Decimal(tin),
                                        tonnes_out=Decimal(tout), residue=Decimal(str(res)), stock_close=Decimal(tin - tout - res + 3 - 1))
    if sc.get("funder"):
        fund, _ = Organisation.objects.get_or_create(name="Waste Innovation Fund", kind="funder", parent=scm)
        u, _ = User.objects.get_or_create(username="funder_view", defaults={"role": "funder_viewer", "organisation": fund})
        u.set_password("demo-pass-2026")
        u.save()
        eng.funders.add(fund)

    flow = {"submitted": ["submitted"], "technical_review": ["submitted", "technical_review"],
            "approved": ["submitted", "technical_review", "approved"],
            "published": ["submitted", "technical_review", "approved", "published"]}.get(sc["stage"], [])
    for to in flow:
        actor = {"submitted": ann, "technical_review": rev, "approved": rev, "published": lee}[to]
        s.transition(actor, eng, to, provisional=(to == "published"))
    eng.refresh_from_db()

    if sc.get("reports") and eng.status in ("approved", "published"):
        snap = eng.snapshots.filter(superseded=False).latest("id")
        for rtype in ("full", "risk", "owner"):
            doc = builder.BUILDERS[rtype](snap.data, True)
            r = Report(engagement=eng, snapshot=snap, type=rtype, generated_by=lee)
            r.docx_path, r.docx_sha256 = _store(f"{eng.reference}-{rtype}.docx", render.to_docx(doc))
            r.pdf_path, r.pdf_sha256 = _store(f"{eng.reference}-{rtype}.pdf", render.to_pdf(doc))
            r.save()
    log(f"  {eng.reference:<22} {eng.status:<17} {sc['name']}")
    return eng


def seed_portfolio(users, scm, log=print):
    log("Portfolio engagements:")
    made = [e for e in (_run_scenario(sc, users, scm, log) for sc in SCENARIOS) if e]
    log("Questionnaire submissions:")
    seed_questionnaires(users, log)
    log("Paper questionnaire (keyed in):")
    from apps.core.demo_paper_form import seed_paper_form

    seed_paper_form(users, scm, log)
    return made


DEMO_USERS = ["lee", "ann", "rev", "admin_m", "client_view", "client_edit", "funder_view"]


def adopt_demo_data(scm, log=print):
    """Earlier runs may have put demo data under a different consultancy organisation, where your administrator cannot
    see it. Move it (engagements, evidence, participants, client companies, demo users) into `scm`. Idempotent."""
    from apps.assessments.models import Evidence
    from apps.delivery.models import Beneficiary

    engs = Engagement.objects.filter(name__in=DEMO_NAMES).exclude(tenant=scm)
    n = engs.count()
    if not n:
        return 0
    ids = list(engs.values_list("pk", flat=True))
    Evidence.objects.filter(engagement_id__in=ids).update(tenant=scm)
    Beneficiary.objects.filter(engagement_id__in=ids).update(tenant=scm)
    engs.update(tenant=scm)
    clients = Organisation.objects.filter(pk__in=Engagement.objects.filter(pk__in=ids).values("client_id"))
    clients.update(parent=scm)
    User.objects.filter(username__in=DEMO_USERS, organisation__kind="consultancy").exclude(organisation=scm).update(organisation=scm)
    log(f"Moved {n} existing demo engagement(s) into {scm.name}")
    return n
