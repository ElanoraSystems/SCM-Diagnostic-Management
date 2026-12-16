"""Rules for findings, causes, interventions, KPIs, material flow, VCAM plans and integrations."""

import datetime as dt
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.assessments import services as asvc
from apps.assessments.models import Engagement, Evidence, Response, Status
from apps.core.models import AuditLog
from apps.core.refs import next_ref
from apps.core import validate as cv
from apps.core.security import require_role
from apps.engine import calc as calc_mod
from apps.engine.calc import IPS_WEIGHTS, ips, operational_readiness
from apps.methodology.models import ClassificationBand
from .market import clean_model, market_map, model_dict
from .qual import qual_pack
from .siteconfig import site_config

from .models import (
    AuthoredRisk, Checkpoint, EvidenceRequest, GovernanceItem, ProgrammeSite, RoadmapMeasure, SiteEvent, SpendLine, UnitBasis, Buyer, MarketModel, SupplyArea,
    ActionTemplate, Beneficiary, CompetencyAssessment, DevelopmentPlan, Finding, FundingHandoff, ImportBatch,
    Intervention, KPIObservation, LockedBaseline, ManagementResponse, MaterialFlow, PlanAction, Reassessment,
    RootCause,
)
from apps.methodology.models import KPIDefinition, Lookup
from apps.methodology.seeding import ensure_all

from .rules import ensure_templates


def kpi_defs():
    """The KPI dictionary as data (Settings > Reference data): code -> (name, unit, direction, indicators)."""
    ensure_all()
    return {k.code: (k.name, k.unit, k.direction, k.indicators) for k in KPIDefinition.objects.filter(active=True)}

MIN_COHORT = 5  # minimum cohort size before beneficiary data is shown, to prevent identification (ED-12)
STAFF_EDIT = ("assessor", "engagement_lead")


def D(x):
    return None if x in (None, "") else Decimal(str(x))


# ---------------------------------------------------------------- findings, causes, management response
def save_finding(user, eng, data, finding=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    f = finding or Finding(engagement=eng, created_by=user)
    for k in ("title", "symptom", "indicator_codes", "implication", "severity", "shared"):
        if k in data:
            setattr(f, k, data[k])
    f.save()
    return f


def save_cause(user, finding, data, cause=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(finding.engagement)
    c = cause or RootCause(finding=finding)
    for k in ("hypothesis", "why_chain", "supporting", "contradicting", "validation_test", "validation_result"):
        if k in data:
            setattr(c, k, data[k])
    if data.get("status") == "validated":
        # Causality rule: hypothesis, evidence both ways, a test and its result, then reviewer approval.
        missing = [k for k in ("hypothesis", "supporting", "validation_test", "validation_result") if not getattr(c, k)]
        if missing:
            raise ValidationError({"status": f"Cannot validate a cause without: {', '.join(missing)}"})
        require_role(user, "reviewer", "engagement_lead")
        c.status, c.reviewer, c.approved_at = "validated", user, timezone.now()
    elif data.get("status") in ("hypothesis", "rejected"):
        c.status = data["status"]
    c.save()
    return c


@transaction.atomic
def add_management_response(user, finding, data):
    org = user.organisation
    eng = finding.engagement
    client_ok = (user.role == "client_contributor" and org.kind == "client" and eng.client_id == org.pk
                 and finding.shared and eng.status in (Status.APPROVED, Status.PUBLISHED))
    if not client_ok:
        raise PermissionDenied("Only the client's contributors can respond, and only to findings shared with them.")
    if data.get("stance") not in ("agree", "disagree", "partial") or not data.get("text"):
        raise ValidationError("A stance and response text are required.")
    last = finding.responses.order_by("-version").first()
    mr = ManagementResponse.objects.create(
        finding=finding, version=(last.version + 1 if last else 1), stance=data["stance"], text=data["text"],
        committed_action=data.get("committed_action", ""), owner=data.get("owner", ""),
        due_date=data.get("due_date"), by=user)
    AuditLog.record(user, "management_response", mr, {"finding": finding.pk, "version": mr.version})
    return mr


def review_management_response(user, mr, review, reason=""):
    require_role(user, "reviewer", "engagement_lead", "assessor")
    if review not in ("accepted", "queried", "rejected"):
        raise ValidationError("Unknown review decision.")
    if review in ("queried", "rejected") and not reason:
        raise ValidationError("A reason is required.")
    mr.review, mr.review_reason, mr.reviewed_by = review, reason, user
    mr.save()
    return mr


# ---------------------------------------------------------------- interventions
def rescore(iv):
    res = ips({k: getattr(iv, f"ips_{k}") for k in IPS_WEIGHTS}, override=iv.override_p1)
    iv.ips_score, iv.priority = res["score"], res["priority"] or ""


def _new(eng, tpl, kind, code, resp, action=None, rationale="", **extra):
    iv = Intervention(
        engagement=eng, template=tpl, kind=kind, indicator_code=code, action=action or tpl.action,
        rationale=rationale or f"{code} scored {resp.score} (grade {resp.grade or 'n/a'}).",
        vcam_stage=tpl.vcam_stage, kpi=tpl.success_kpi, equipment_risk=tpl.equipment_risk,
        market_linkage=tpl.market_linkage,
        validation_method=f"Re-assess {code} at Stage 5 with Grade A/B evidence",
        alternatives="Do nothing; monitor and re-assess at the next scheduled re-assessment.", **extra)
    rescore(iv)
    return iv


@transaction.atomic
def recommend(user, eng):
    """Rule precedence (8): 1 critical override, 2 evidence insufficiency, 3 validated cause-specific,
    4 maturity-based, 5 consultant review. Never recommends spend because a score is low."""
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    ensure_templates(eng.methodology)
    by_ind = defaultdict(list)
    for t in ActionTemplate.objects.filter(methodology=eng.methodology):
        by_ind[t.indicator_code].append(t)
    validated = set()
    for c in RootCause.objects.filter(finding__engagement=eng, status="validated").select_related("finding"):
        validated.update(c.finding.indicator_codes)
    seen = set(eng.interventions.values_list("template_id", "kind", "indicator_code"))
    made = []

    def add(iv):
        key = (iv.template_id, iv.kind, iv.indicator_code)
        if key not in seen:
            seen.add(key)
            iv.save()
            made.append(iv)

    for r in eng.responses.select_related("indicator").prefetch_related("evidence"):
        code = r.indicator.code
        if r.na_effective or r.score is None:
            continue
        cands = [t for t in by_ind[code] if t.level_min <= r.score <= t.level_max]
        seed = [t for t in cands if t.code.startswith("SEED")]
        generic = [t for t in cands if t.code.startswith("GEN")]
        weak_evidence = r.grade not in ("A", "B") or not r.evidence.exists()
        gap_open = r.red_flag or (r.indicator.critical and r.score <= 1 and r.grade in ("A", "B"))
        if gap_open:  # 1. critical-risk override: containment first, P1 regardless of IPS
            t = (seed or generic)[0]
            contain = t.containment_action or (
                f"Contain the exposure for {r.indicator.title.lower()} now: stop or limit the activity, "
                "make the area safe and record what was done.")
            add(_new(eng, t, "containment", code, r, rationale=f"Critical gap open on {code}.", override_p1=True,
                     containment_action=contain, due_date=None))
            continue
        if weak_evidence and r.score <= 2:  # 2. evidence insufficiency: investigate before recommending
            t = (seed or generic)[0]
            add(_new(eng, t, "investigate", code, r,
                     action=f"Investigate {code}: obtain Grade A/B evidence ({t.investigate or 'see the indicator checklist'}) "
                            "before recommending action.",
                     rationale=f"{code} scored {r.score} on Grade {r.grade or 'n/a'} evidence."))
            continue
        if r.score <= 2 or (r.target is not None and r.score < r.target):
            for t in (seed + generic)[:1]:  # 3./4. validated cause-specific, then maturity-based
                if t.requires_validated_cause and code not in validated:
                    add(_new(eng, t, "investigate", code, r,
                             action=f"Validate whether a resource constraint causes the {code} gap before any purchase "
                                    "or roll-out is considered."))
                else:
                    add(_new(eng, t, "cause" if code in validated else "maturity", code, r))
    AuditLog.record(user, "recommend", eng, {"created": len(made)})
    return made


EDITABLE_IV = ("action", "rationale", "alternatives", "owner", "start_date", "due_date", "kpi", "validation_method", "cost_range",
               "benefit", "containment_action", "finding", "equipment_risk", "market_linkage")


def update_intervention(user, iv, data):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(iv.engagement)
    for k in EDITABLE_IV:
        if k in data:
            setattr(iv, k, data[k] if k != "finding" else Finding.objects.filter(pk=data[k], engagement=iv.engagement).first())
    for k in ("start_date", "due_date"):
        if k in data:
            setattr(iv, k, cv.day(data[k], k))
    if "cost_zar" in data:
        iv.cost_zar = cv.decimal(data["cost_zar"], "cost_zar")
    if "funding_line" in data:
        iv.funding_line = cv.text(data["funding_line"], "funding_line", 80)
    if "release_condition" in data:
        iv.release_condition = cv.text(data["release_condition"], "release_condition", 300)
    if iv.start_date and iv.due_date and iv.due_date < iv.start_date:
        cv.fail("due_date", "The due date cannot be before the start date.")
    if "vcam_stage" in data and int(data["vcam_stage"]) != iv.vcam_stage:
        if not data.get("vcam_reason"):
            raise ValidationError({"vcam_reason": "Changing the default VCAM stage needs a reason."})
        iv.vcam_stage, iv.vcam_reason = int(data["vcam_stage"]), data["vcam_reason"]
    for k in IPS_WEIGHTS:
        key = f"ips_{k}"
        if key in data:
            v = data[key]
            if v is not None and not 1 <= int(v) <= 5:
                raise ValidationError({key: "Rating must be 1-5."})
            setattr(iv, key, v)
    rescore(iv)
    iv.save()
    if "depends_on" in data:
        iv.depends_on.set(Intervention.objects.filter(engagement=iv.engagement, pk__in=data["depends_on"]).exclude(pk=iv.pk))
    return iv


def support_envelope(eng, statuses=("proposed", "approved")):
    """The proposed support envelope: every recommended action that carries a budget, grouped by funding line, with how
    much of it is released only against evidence. Rejected actions are left out. A budget is a proposal for the funder
    to approve, not a grant; actions without a budget are counted, never priced at zero."""
    ivs = list(eng.interventions.filter(status__in=statuses).order_by("funding_line", "id"))
    lines, items = {}, []
    total = approved = proposed = conditional = Decimal("0")
    unpriced = 0
    for i in ivs:
        if i.cost_zar is None:
            unpriced += 1
            continue
        c = i.cost_zar
        key = i.funding_line.strip() or "Unassigned"
        row = lines.setdefault(key, {"line": key, "amount": Decimal("0"), "actions": 0, "conditional": Decimal("0")})
        row["amount"] += c
        row["actions"] += 1
        total += c
        if i.status == "approved":
            approved += c
        else:
            proposed += c
        if i.release_condition:
            row["conditional"] += c
            conditional += c
        items.append({"id": i.pk, "action": i.action, "line": key, "amount": str(c), "status": i.status, "priority": i.priority,
                      "release_condition": i.release_condition})
    req = eng.funding_requested_zar
    return {"total": str(total), "approved": str(approved), "proposed": str(proposed), "conditional": str(conditional),
            "unpriced": unpriced, "priced": len(items),
            "lines": sorted(({**r, "amount": str(r["amount"]), "conditional": str(r["conditional"])} for r in lines.values()),
                            key=lambda r: -Decimal(r["amount"])),
            "items": items, "requested": None if req is None else str(req),
            "against_request": None if req is None else str(total - req)}


def sequencing_blockers(iv):
    """8.1 sequencing rules; containment overrides all of them."""
    if iv.override_p1 or iv.kind == "containment":
        return []
    eng, out = iv.engagement, []
    if eng.methodology.code.startswith("P"):
        return out  # the Programme Edition has no enterprise D-code sequencing rules
    r = {x.indicator.code: x for x in eng.responses.filter(indicator__code__in=["D04-C", "D07-E"])
         .select_related("indicator").prefetch_related("evidence")}
    if iv.vcam_stage == 4 and iv.equipment_risk:
        c = r.get("D04-C")
        competent = c and c.score is not None and c.score >= 2 and c.grade in ("A", "B") and c.evidence.exists()
        comps = CompetencyAssessment.objects.filter(beneficiary__engagement=eng)
        if not competent and not any(a.scores and sum(a.scores.values()) / len(a.scores) >= 2 for a in comps):
            out.append("Equipment that carries injury risk needs the operators' Stage 2 competency evidenced first.")
    if iv.vcam_stage == 4 and not eng.interventions.filter(vcam_stage=3, status="approved").exists():
        out.append("Stage 4 resources need an approved Stage 3 plan showing how they will be used and paid for.")
    if iv.vcam_stage == 5 and iv.market_linkage:
        m = r.get("D07-E")
        if not (m and m.score is not None and m.score >= 2):
            out.append("Market-linkage support follows evidence that the enterprise meets offtaker quality (D07-E of 2 or more).")
    return out


@transaction.atomic
def decide(user, iv, status, reason="", priority=None):
    require_role(user, "engagement_lead", "reviewer")
    if status not in ("approved", "rejected"):
        raise ValidationError("Decision must be approved or rejected.")
    if status == "rejected" and not reason:
        raise ValidationError({"reason": "A reason is required to reject a recommendation."})
    if status == "approved":
        found = sequencing_blockers(iv)
        if found:
            raise ValidationError({"blockers": found})
    if status == "approved":
        if priority not in (None, ""):
            if priority not in ("P1", "P2", "P3", "P4"):
                raise ValidationError({"priority": "Priority must be P1, P2, P3 or P4."})
            iv.priority = priority
        if not iv.priority and not iv.override_p1:
            raise ValidationError({"priority": "Set a priority (P1 to P4) when approving, or score the intervention so one is derived."})
    iv.status, iv.decision_reason, iv.decided_by = status, reason, user
    iv.save()
    AuditLog.record(user, f"intervention_{status}", iv, {"reason": reason, "priority": iv.priority})
    return iv


def priority_distribution(eng):
    out = {"P1": 0, "P2": 0, "P3": 0, "P4": 0, "unrated": 0}
    for iv in eng.interventions.exclude(status="rejected"):
        out[iv.priority or "unrated"] += 1
    return out


def delivery_blockers(eng, res):
    """Quality gates (14) owned by this app."""
    out = []
    approved = eng.interventions.filter(status="approved")
    for iv in approved:
        if iv.priority in ("P1", "P2") or iv.override_p1:
            miss = [n for n, v in (("owner", iv.owner), ("timing", iv.due_date), ("KPI", iv.kpi),
                                   ("validation method", iv.validation_method)) if not v]
            if miss:
                out.append(("recommendation_incomplete", f"Intervention #{iv.pk} ({iv.indicator_code}) lacks {', '.join(miss)}"))
        if (iv.override_p1 or iv.priority == "P1") and not iv.containment_action:
            out.append(("no_containment", f"P1 intervention #{iv.pk} lacks a containment action"))
        if not iv.override_p1 and not iv.priority:
            out.append(("ips_missing", f"Intervention #{iv.pk} has missing IPS ratings"))
        for b in sequencing_blockers(iv):
            out.append(("sequencing", f"Intervention #{iv.pk}: {b}"))
    for code in res.get("open_critical_gaps", []):
        if not approved.filter(indicator_code=code, override_p1=True).exists():
            out.append(("critical_gap_no_p1", f"Critical gap {code} has no approved P1 containment intervention"))
    return out


# ---------------------------------------------------------------- material flow and KPIs
def balance(row):
    """Mass-balance variance (7.4): (in - out - delta stock) / in, with residue and other losses counted as out."""
    if not row.tonnes_in:
        return None
    out = row.tonnes_out + row.residue + row.other_out
    return (row.tonnes_in - out - (row.stock_close - row.stock_open)) / row.tonnes_in * 100


def flow_summary(eng):
    periods = defaultdict(lambda: defaultdict(Decimal))
    for f in eng.flows.all():
        p = periods[f.period.isoformat()]
        for k in ("stock_open", "tonnes_in", "tonnes_out", "residue", "other_out", "rejected", "stock_close"):
            p[k] += getattr(f, k)
    rows = []
    for period, p in sorted(periods.items()):
        tin = p["tonnes_in"]
        var = (tin - p["tonnes_out"] - p["residue"] - p["other_out"] - (p["stock_close"] - p["stock_open"])) / tin * 100 if tin else None
        rows.append({"period": period, **{k: str(v) for k, v in p.items()},
                     "recovery_rate": str(p["tonnes_out"] / tin * 100) if tin else None,
                     "residue_rate": str(p["residue"] / tin * 100) if tin else None,
                     "mass_balance_variance": None if var is None else str(var),
                     "rejection_rate": str(p["rejected"] / p["tonnes_out"] * 100) if p["tonnes_out"] else None})
    return rows


def trading_tile(eng):
    """Whether the business is trading and what it has actually sold. Revenue comes only from months where sales were
    recorded: a month with no figure stays out of the average instead of counting as nil. None when nothing is recorded."""
    sales = defaultdict(Decimal)
    for f in eng.flows.exclude(sales_zar=None):
        sales[f.period] += f.sales_zar
    if not eng.trading_status and not sales:
        return None
    labels = dict(eng.TRADING)
    months = sorted(sales)
    last3 = months[-3:]
    declared = eng.turnover_zar
    out = {"status": eng.trading_status, "status_label": labels.get(eng.trading_status, ""), "basis": eng.trading_basis,
           "as_at": str(eng.trading_as_at or ""), "confirmed": eng.trading_basis == "inspected",
           "months_recorded": len(months), "revenue_total": str(sum(sales.values(), Decimal(0))) if months else None,
           "latest_month": months[-1].isoformat() if months else None, "latest_revenue": str(sales[months[-1]]) if months else None,
           "average_monthly": str((sum(sales[m] for m in last3) / len(last3)).quantize(Decimal("0.01"))) if months else None,
           "average_over": len(last3), "declared_turnover": None if declared is None else str(declared), "notes": []}
    if eng.trading_status == "trading" and eng.trading_basis != "inspected":
        out["notes"].append("Trading is reported by the owner and has not been confirmed by inspection.")
    if eng.trading_status in ("trading", "trial") and not months:
        out["notes"].append("No sales figures are recorded, so revenue cannot be shown.")
    if eng.trading_status in ("not_started", "closed") and months:
        out["notes"].append("Sales are recorded although the business is shown as not trading: check the status.")
    if declared and months and len(months) >= 3:
        annualised = out["average_monthly"] and Decimal(out["average_monthly"]) * 12
        if annualised is not None and declared > 0 and abs(annualised - declared) / declared > Decimal("0.5"):
            out["notes"].append("Recorded sales differ from the declared annual turnover by more than half: confirm which is right.")
    return out


def kpi_series(eng, kpi):
    """Missing periods are returned as gaps, never interpolated (7.4)."""
    obs = {o.period: o for o in eng.kpis.filter(kpi=kpi)}
    if not obs:
        return []
    out, cur, last = [], min(obs), max(obs)
    while cur <= last:
        o = obs.get(cur)
        out.append({"period": cur.isoformat(), "actual": None if o is None else str(o.actual),
                    "baseline": None if o is None or o.baseline is None else str(o.baseline),
                    "target": None if o is None or o.target is None else str(o.target), "missing": o is None})
        cur = (cur.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
    return out


# ---------------------------------------------------------------- beneficiaries, VCAM plans, baseline
def create_beneficiary(user, eng, data):
    require_role(user, "assessor", "engagement_lead")
    roles = set(Lookup.objects.filter(list_key="beneficiary_role", active=True).values_list("code", flat=True))
    if roles and data.get("role", "worker") not in roles:
        raise ValidationError({"role": "That role is not in the configured list."})
    b = Beneficiary(tenant=eng.tenant, client=eng.client, engagement=eng, enterprise_ref=eng.enterprise_ref,
                    reference=next_ref("P"))
    for k in ("role", "full_name", "phone", "email", "id_number", "consent", "profile", "enrolled_on"):
        if k in data:
            setattr(b, k, data[k])
    b.save()
    AuditLog.record(user, "enrol", b, {"reference": b.reference})
    return b


def cohort_stats(tenant, minimum=MIN_COHORT):
    """Aggregates only; any cell below the minimum cohort size is withheld (11.3, ED-12)."""
    # only people who finished their questionnaire; invited-but-silent people say nothing about the cohort
    people = Beneficiary.objects.filter(tenant=tenant, invitations__response_set__status="submitted").distinct()
    total = people.count()
    if total < minimum:
        return {"total": None, "withheld": True, "minimum_cohort": minimum}
    out = {"total": total, "withheld": False, "minimum_cohort": minimum, "gender": {}, "youth": 0, "disability": 0}
    for b in people:
        g = (b.profile or {}).get("gender") or "not stated"
        out["gender"][g] = out["gender"].get(g, 0) + 1
        out["youth"] += (b.profile or {}).get("age_band") in ("18-24", "25-35")
        out["disability"] += (b.profile or {}).get("disability") == "yes"
    for k in ("youth", "disability"):
        out[k] = out[k] if out[k] >= minimum else None
    out["gender"] = {k: (v if v >= minimum else None) for k, v in out["gender"].items()}
    return out


def readiness(eng):
    if eng.methodology.code.startswith("P"):
        return "Not applicable"
    res = asvc.compute(eng)
    scores = {r.indicator.code: r.score for r in eng.responses.filter(
        indicator__code__in=["D04-E", "D05-C", "D05-G", "D10-C", "D10-G"]).select_related("indicator")}
    gate_map = {"pass": 2, "conditional": 1, "fail": 0}
    for g in eng.gates.filter(gate__code__in=["G5", "G8"]).select_related("gate"):
        scores[g.gate.code] = gate_map.get(g.status)
    return operational_readiness(scores, bool(res.get("open_critical_gaps")))


def _add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    return d.replace(year=d.year + y, month=m + 1, day=min(d.day, 28))


@transaction.atomic
def generate_edp(user, eng):
    require_role(user, "engagement_lead")
    if eng.status not in (Status.APPROVED, Status.PUBLISHED):
        raise ValidationError("The EDP is generated from an approved snapshot.")
    snap = eng.snapshots.filter(revision=eng.revision).latest("id")
    prev = eng.plans.filter(kind="EDP")
    version = prev.count() + 1
    prev.update(status="superseded")
    plan = DevelopmentPlan.objects.create(engagement=eng, kind="EDP", version=version, baseline_snapshot=snap)
    horizon = {"P1": "30", "P2": "60", "P3": "90", "P4": "long"}
    for iv in eng.interventions.filter(status="approved").order_by("vcam_stage"):
        PlanAction.objects.create(plan=plan, intervention=iv, title=iv.action[:300], vcam_stage=iv.vcam_stage,
                                  horizon=horizon.get(iv.priority, "30" if iv.override_p1 else "long"),
                                  owner=iv.owner, target_date=iv.due_date, benefit=iv.benefit)
    for idp in DevelopmentPlan.objects.filter(engagement=eng, kind="IDP", status="approved"):
        for a in idp.actions.all():  # IDPs roll up into the EDP
            PlanAction.objects.create(plan=plan, title=f"[IDP {idp.owner.reference}] {a.title}"[:300],
                                      vcam_stage=a.vcam_stage, horizon="90", target_date=a.target_date)
    AuditLog.record(user, "generate_edp", plan, {"version": version})
    return plan


@transaction.atomic
def approve_plan(user, plan):
    require_role(user, "engagement_lead")
    plan.status, plan.approved_by = "approved", user
    plan.save()
    if plan.kind == "EDP":
        today = timezone.localdate()
        eng = plan.engagement
        eng.reassessments.filter(done=False).delete()
        for n, label in ((6, "6 months"), (12, "12 months"), (24, "Annual 2"), (36, "Annual 3")):
            Reassessment.objects.create(engagement=eng, due_on=_add_months(today, n), label=label)
        lock_baseline(user, eng)
    return plan


def generate_idp(user, beneficiary):
    require_role(user, "assessor", "engagement_lead")
    comp = beneficiary.competencies.order_by("-assessed_on", "-id").first()
    if comp is None or beneficiary.engagement is None:
        raise ValidationError("Record a competency assessment first.")
    plan = DevelopmentPlan.objects.create(engagement=beneficiary.engagement, kind="IDP", owner=beneficiary,
                                          version=beneficiary.plans.count() + 1)
    for element, score in sorted(comp.scores.items()):
        if score < 3:
            PlanAction.objects.create(plan=plan, title=f"Develop {element.replace('_', ' ')} (now {score}/5)",
                                      vcam_stage=2, horizon="90")
    return plan


@transaction.atomic
def lock_baseline(user, eng):
    """Stage 1 baseline: locked once, at EDP approval (4.2)."""
    require_role(user, "engagement_lead")
    if hasattr(eng, "baseline"):
        return eng.baseline
    res = asvc.compute(eng)
    kpis = {o.kpi: str(o.baseline) for o in eng.kpis.exclude(baseline=None).order_by("period")}
    incomes = {b.reference: (b.profile or {}).get("income_baseline") for b in eng.beneficiaries.all()
               if (b.profile or {}).get("income_baseline") is not None}
    data = {"ehi": res.get("ehi"), "fri": res.get("fri"), "headline": res.get("headline_display"),
            "kpi_baselines": kpis, "beneficiary_income_baseline": incomes, "revision": eng.revision}
    return LockedBaseline.objects.create(engagement=eng, data=data, locked_by=user)


def impact_scorecard(eng):
    """12.2: economic, social and environmental measures from the same locked data."""
    res = asvc.compute(eng)
    base = getattr(eng, "baseline", None)
    latest = {k: (kpi_series(eng, k) or [{}])[-1].get("actual") for k in
              ("jobs_fte", "reclaimer_income", "landfill_diversion", "recovery_rate", "residue_rate")}
    people = eng.beneficiaries.all()
    above = [b for b in people if (b.profile or {}).get("income_baseline") is not None
             and (b.profile or {}).get("income_current", 0) > b.profile["income_baseline"]]
    measured = [b for b in people if (b.profile or {}).get("income_baseline") is not None]
    plan_actions = PlanAction.objects.filter(plan__engagement=eng, plan__kind="IDP")
    return {
        "economic": {"fte_jobs": latest["jobs_fte"], "ehi": res.get("ehi"), "fri": res.get("fri"),
                     "baseline_ehi": base.data["ehi"] if base else None,
                     "share_above_baseline": (len(above) / len(measured) * 100) if len(measured) >= MIN_COHORT else None},
        "social": {"reclaimer_income_paid": latest["reclaimer_income"],
                   "idp_actions_done": plan_actions.filter(status="done").count(), "idp_actions_total": plan_actions.count()},
        "environmental": {"tonnes_diverted": latest["landfill_diversion"], "recovery_rate": latest["recovery_rate"],
                          "residue_rate": latest["residue_rate"],
                          "open_licence_gaps": [c for c in res.get("open_critical_gaps", []) if c.startswith(("D10", "P10"))]},
    }


# ---------------------------------------------------------------- authored risks and evidence requests
def _level(score):
    from apps.engine.risk import level_of

    return level_of(score)


def risk_dict(r, today=None):
    today = today or timezone.localdate()
    score = r.likelihood * r.impact
    return {"id": r.pk, "title": r.title, "description": r.description, "indicator_code": r.indicator_code,
            "likelihood": r.likelihood, "impact": r.impact, "score": score, "level": _level(score),
            "mitigation": r.mitigation, "containment": r.containment, "owner": r.owner,
            "due_date": str(r.due_date or ""), "status": r.status,
            "overdue": bool(r.due_date and r.due_date < today and r.status != "closed")}


def authored_risks(eng):
    rows = [risk_dict(r) for r in eng.authored_risks.all()]
    return sorted(rows, key=lambda x: (x["status"] == "closed", -x["score"], x["title"]))


@transaction.atomic
def save_risk(user, eng, data, risk=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    r = risk or AuthoredRisk(engagement=eng, created_by=user)
    if risk is None or "title" in data:
        r.title = cv.text(data.get("title"), "title", 200, required=True)
    for f, limit in (("description", 4000), ("mitigation", 4000), ("containment", 4000), ("owner", 200)):
        if f in data:
            setattr(r, f, cv.text(data[f], f, limit))
    if "indicator_code" in data:
        code = cv.text(data["indicator_code"], "indicator_code", 10)
        if code and not eng.responses.filter(indicator__code=code).exists():
            cv.fail("indicator_code", "That indicator is not part of this assessment.")
        r.indicator_code = code
    for f in ("likelihood", "impact"):
        if risk is None or f in data:
            setattr(r, f, cv.integer(data.get(f), f, 1, 5, blank_ok=False))
    if "due_date" in data:
        r.due_date = cv.day(data["due_date"], "due_date")
    if "status" in data:
        r.status = cv.choice(data["status"], "status", [c for c, _ in AuthoredRisk.State.choices])
    r.save()
    AuditLog.record(user, "authored_risk", r, {"title": r.title, "score": r.likelihood * r.impact})
    return r


def delete_risk(user, eng, risk):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    AuditLog.record(user, "authored_risk_delete", risk, {"title": risk.title})
    risk.delete()


def request_dict(q, open_codes=None):
    """`open_codes` = indicators in this assessment that are unscored or rest on weak evidence (the ones a request can settle)."""
    unlocks = [c for c in q.indicator_codes if open_codes is not None and c in open_codes]
    return {"id": q.pk, "description": q.description, "indicator_codes": q.indicator_codes, "requested_from": q.requested_from,
            "due_date": str(q.due_date or ""), "status": q.status, "note": q.note, "evidence_id": q.evidence_id,
            "unlocks": unlocks,
            "overdue": bool(q.due_date and q.due_date < timezone.localdate() and q.status == "open")}


def open_indicator_codes(eng):
    """Indicators still unscored, or scored on Grade C: the ones more evidence would firm up."""
    out = set()
    for r in eng.responses.filter(indicator__active=True).select_related("indicator"):
        if r.na_effective:
            continue
        if r.score is None or r.grade == "D" or r.grade == "C":
            out.add(r.indicator.code)
    return out


def evidence_requests(eng):
    codes = open_indicator_codes(eng)
    return [request_dict(q, codes) for q in eng.evidence_requests.all()]


@transaction.atomic
def save_evidence_request(user, eng, data, req=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    q = req or EvidenceRequest(engagement=eng, created_by=user)
    if req is None or "description" in data:
        q.description = cv.text(data.get("description"), "description", 300, required=True)
    for f, limit in (("requested_from", 200), ("note", 2000)):
        if f in data:
            setattr(q, f, cv.text(data[f], f, limit))
    if "indicator_codes" in data:
        codes = data["indicator_codes"]
        if not isinstance(codes, list):
            cv.fail("indicator_codes", "Send a list of indicator codes.")
        codes = [cv.text(c, "indicator_codes", 10) for c in codes]
        known = set(eng.responses.values_list("indicator__code", flat=True))
        bad = [c for c in codes if c not in known]
        if bad:
            cv.fail("indicator_codes", f"Not part of this assessment: {', '.join(bad)}.")
        q.indicator_codes = codes
    if "due_date" in data:
        q.due_date = cv.day(data["due_date"], "due_date")
    if "status" in data:
        q.status = cv.choice(data["status"], "status", [c for c, _ in EvidenceRequest.State.choices])
    if "evidence_id" in data:
        q.evidence = Evidence.objects.filter(engagement=eng, pk=data["evidence_id"]).first() if data["evidence_id"] else None
    q.save()
    AuditLog.record(user, "evidence_request", q, {"description": q.description, "status": q.status})
    return q


def delete_evidence_request(user, eng, req):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    AuditLog.record(user, "evidence_request_delete", req, {"description": req.description})
    req.delete()


def snapshot_extras(eng):
    findings = []
    for f in eng.findings.prefetch_related("causes", "responses", "interventions"):
        last = f.responses.order_by("-version").first()
        findings.append({"id": f.pk, "title": f.title, "symptom": f.symptom, "implication": f.implication,
                         "indicators": f.indicator_codes, "severity": f.severity,
                         "causes": [{"hypothesis": c.hypothesis, "status": c.status, "supporting": c.supporting,
                                     "contradicting": c.contradicting, "test": c.validation_test,
                                     "result": c.validation_result} for c in f.causes.all()],
                         "management_response": None if last is None else {
                             "stance": last.stance, "text": last.text, "action": last.committed_action,
                             "owner": last.owner, "due": str(last.due_date or ""), "version": last.version,
                             "review": last.review}})
    ivs = [{"id": i.pk, "kind": i.kind, "indicator": i.indicator_code, "action": i.action, "stage": i.vcam_stage,
            "priority": i.priority, "ips": None if i.ips_score is None else str(i.ips_score),
            "owner": i.owner, "due": str(i.due_date or ""), "kpi": i.kpi, "validation": i.validation_method,
            "containment": i.containment_action, "rationale": i.rationale, "alternatives": i.alternatives,
            "benefit": i.benefit, "cost": i.cost_range, "depends_on": [d.pk for d in i.depends_on.all()]}
           for i in eng.interventions.filter(status="approved").prefetch_related("depends_on")]
    from .riskregister import register

    return {"findings": findings, "interventions": ivs, "flow": flow_summary(eng), "risk": register(eng),
            "authored_risks": authored_risks(eng), "evidence_requests": evidence_requests(eng),
            "programme_sites": programme_sites(eng), "site_rollup": site_rollup(eng),
            "programme_context": [] if is_programme(eng) else programme_context(eng),
            "trading": None if is_programme(eng) else trading_tile(eng),
            "governance": governance_pack(eng), "roadmap": roadmap(eng), "compliance": compliance_tracker(eng), "spend": spend_summary(eng),
            "qualitative": qual_pack(eng), "envelope": support_envelope(eng, ("approved",)),
            "market": market_map(eng),
            "market_buyers": [buyer_dict(b) for b in eng.buyers.all()],
            "kpis": {k: kpi_series(eng, k) for k in sorted(set(eng.kpis.values_list("kpi", flat=True)))},
            "readiness": readiness(eng), "impact": impact_scorecard(eng),
            "beneficiaries": {"enrolled": eng.beneficiaries.count() if eng.beneficiaries.count() >= MIN_COHORT else None}}


# ---------------------------------------------------------------- integrations (M15)
def funding_handoff(user, eng, key):
    require_role(user, "engagement_lead")
    if eng.status not in (Status.APPROVED, Status.PUBLISHED):
        raise ValidationError("Hand off only an approved engagement.")
    existing = FundingHandoff.objects.filter(idempotency_key=key).first()
    if existing:
        return existing
    res = asvc.compute(eng)
    payload = {"reference": eng.reference, "fri": res.get("fri"), "fri_status": res.get("fri_status"),
               "headline": res.get("headline_display"),
               "gates": [{"code": g.gate.code, "status": g.status, "condition": g.condition_text, "due": str(g.due_date or "")}
                         for g in eng.gates.select_related("gate")]}
    return FundingHandoff.objects.create(engagement=eng, idempotency_key=key, payload=payload, created_by=user)


def _num(v, field, errs, i, required=False):
    if v in (None, ""):
        if required:
            errs.append({"row": i, "field": field, "error": "required"})
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        errs.append({"row": i, "field": field, "error": "not a number"})
        return None
    if d < 0:
        errs.append({"row": i, "field": field, "error": "must not be negative"})
    return d


def validate_import(kind, payload):
    errs = []
    known_kpis = kpi_defs()
    if payload.get("schema_version") != "1":
        return [{"row": None, "field": "schema_version", "error": "unknown schema version"}]
    for i, row in enumerate(payload.get("rows", [])):
        try:
            dt.date.fromisoformat(row.get("period") or row.get("evidence_date") or "2000-01-01")
        except ValueError:
            errs.append({"row": i, "field": "period", "error": "must be an ISO 8601 date"})
        if kind == "material_flow":
            if not row.get("material"):
                errs.append({"row": i, "field": "material", "error": "required"})
            _num(row.get("tonnes_in"), "tonnes_in", errs, i, True)
            for f in ("tonnes_out", "residue", "other_out", "rejected", "stock_open", "stock_close"):
                _num(row.get(f), f, errs, i)
        elif kind == "kpi":
            if row.get("kpi") not in known_kpis:
                errs.append({"row": i, "field": "kpi", "error": "unknown KPI"})
            _num(row.get("actual"), "actual", errs, i, True)
        elif kind == "evidence":
            if not row.get("title"):
                errs.append({"row": i, "field": "title", "error": "required"})
            if row.get("grade", "C") not in "ABCD":
                errs.append({"row": i, "field": "grade", "error": "must be A-D"})
        else:
            errs.append({"row": None, "field": "kind", "error": "unknown import kind"})
            break
    return errs


@transaction.atomic
def stage_import(user, eng, key, kind, source, payload):
    require_role(user, "assessor", "engagement_lead")
    existing = ImportBatch.objects.filter(idempotency_key=key).first()
    if existing:
        return existing
    errs = validate_import(kind, payload)
    return ImportBatch.objects.create(engagement=eng, idempotency_key=key, kind=kind, source=source or "manual",
                                      payload=payload, errors=errs, status="rejected" if errs else "staged",
                                      created_by=user)


@transaction.atomic
def commit_import(user, batch, resolution=""):
    """Commit once; never overwrite silently: existing periods need an explicit resolution (overwrite|skip)."""
    require_role(user, "assessor", "engagement_lead")
    eng = batch.engagement
    asvc.ensure_editable(eng)
    if batch.status == "committed":
        return batch
    if batch.status != "staged":
        raise ValidationError("This batch has validation errors; fix and re-submit under a new key.")
    conflicts = []
    for row in batch.payload["rows"]:
        if batch.kind in ("material_flow", "kpi"):
            existing = (MaterialFlow.objects.filter(engagement=eng, period=row["period"], material=row["material"])
                        if batch.kind == "material_flow"
                        else KPIObservation.objects.filter(engagement=eng, kpi=row["kpi"], period=row["period"]))
            if existing.exists():
                conflicts.append(f"{row.get('material') or row['kpi']} {row['period']}")
                if resolution != "overwrite":
                    continue  # skipped, or the whole batch is refused below until a decision is made
                existing.delete()
        if batch.kind == "material_flow":
            f = {k: D(row.get(k)) or 0 for k in ("tonnes_in", "tonnes_out", "residue", "other_out", "rejected",
                                                  "stock_open", "stock_close")}
            MaterialFlow.objects.create(engagement=eng, period=row["period"], material=row["material"],
                                        source_document=row.get("source_document", batch.source), **f)
        elif batch.kind == "kpi":
            _, unit, direction, _ = kpi_defs()[row["kpi"]]
            KPIObservation.objects.create(engagement=eng, kpi=row["kpi"], period=row["period"], unit=unit,
                                          direction=direction, actual=D(row["actual"]), baseline=D(row.get("baseline")),
                                          target=D(row.get("target")), source=row.get("source") or batch.source)
        else:  # evidence: graded on entry, imported evidence never above the grade supplied (default C)
            Evidence.objects.create(tenant=eng.tenant, client=eng.client, engagement=eng, kind="import",
                                    title=row["title"], source=row.get("source") or batch.source,
                                    grade=row.get("grade", "C"), evidence_date=row.get("evidence_date"),
                                    uploaded_by=user)
    if conflicts and not resolution:
        raise ValidationError({"conflicts": conflicts, "detail": "Choose overwrite or skip to resolve explicitly."})
    batch.status = "committed"
    batch.save()
    AuditLog.record(user, "import_commit", batch, {"kind": batch.kind, "rows": len(batch.payload["rows"])})
    return batch


# ---------------------------------------------------------------- programme site register
SITE_TEXT = (("name", 200), ("district", 120), ("municipality", 120), ("host_site", 200), ("notes", 4000), ("gating_issue", 4000))
AUTH_DONE = ("granted", "not_required")


def is_programme(eng):
    return eng.methodology.code.startswith("P")


def _norm(t):
    return "".join(ch for ch in (t or "").lower() if ch.isalnum())


def hub_link(site, ent=None):
    """Summary of the linked enterprise assessment, with a flag when the two names do not obviously refer to one business."""
    ent = ent or site.enterprise
    if ent is None:
        return None
    # Only an approved assessment may put figures into a programme report. A draft's numbers are still moving.
    approved = ent.status in (Status.APPROVED, Status.PUBLISHED)
    c = asvc.compute(ent) if approved else {}
    a, names = _norm(site.host_site or site.name), {_norm(ent.name), _norm(ent.client.name)} - {""}
    mismatch = bool(a) and not any(a in n or n in a for n in names)
    return {"id": ent.pk, "name": ent.name, "client": ent.client.name, "reference": ent.reference, "status": ent.status, "approved": approved,
            "ehi": c.get("ehi"), "headline": c.get("headline_display"), "fri_status": c.get("fri_status"),
            "open_critical_gaps": c.get("open_critical_gaps", []), "name_mismatch": mismatch}


def linkable_enterprises(eng):
    taken = set(eng.programme_sites.exclude(enterprise=None).values_list("enterprise_id", flat=True))
    return [{"id": e.pk, "name": e.name, "client": e.client.name, "reference": e.reference, "status": e.status, "linked": e.pk in taken}
            for e in Engagement.objects.filter(tenant=eng.tenant).exclude(methodology__code__startswith="P").exclude(pk=eng.pk)
            .select_related("client").order_by("name")]


def programme_context(ent):
    """Where the programmes this enterprise's site belongs to stand on it. Empty for a business no programme has linked.
    The enterprise's reports go to its own client, so only the site's status and which authorisations are outstanding cross over;
    the programme team's barriers and gating notes stay on the programme register."""
    out = []
    for x in ent.programme_links.select_related("engagement", "engagement__methodology"):
        cfg = site_config(x.engagement.methodology)
        d = site_dict(x, cfg)
        out.append({"programme": x.engagement.name, "programme_id": x.engagement.pk, "site": x.name, "district": x.district,
                    "activity": x.activity, "authorised": d["authorised"], "inspected": x.inspected,
                    "missing_authorisations": [a["label"] for a in cfg["authorisations"] if d["authorisations"][a["code"]]["status"] not in AUTH_DONE]})
    return out


def site_dict(x, cfg=None):
    cfg = cfg or site_config(x.engagement.methodology)
    held = {}
    for a in cfg["authorisations"]:
        h = x.authorisations.get(a["code"]) or {}
        held[a["code"]] = {"status": h.get("status", "not_started"), "ref": h.get("ref", ""), "expires": h.get("expires", "")}
    out = {"id": x.pk, "activity": x.activity, "barriers": x.barriers, "inspected": x.inspected,
           "distance_to_buyer_km": x.distance_to_buyer_km, "authorisations": held, "gating_issue": x.gating_issue,
           "primary_blocker": x.primary_blocker, "sequence": x.sequence, "lat": x.lat, "lon": x.lon, "geocode_grade": x.geocode_grade,
           "authorised": all(h["status"] in AUTH_DONE for h in held.values()), "enterprise": hub_link(x)}
    for f, _ in SITE_TEXT:
        out[f] = getattr(x, f)
    return out


def programme_sites(eng):
    cfg = site_config(eng.methodology)
    return [site_dict(x, cfg) for x in eng.programme_sites.all()]


def _enterprise_for(eng, site, value):
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        cv.fail("enterprise", "Choose an enterprise assessment from the list.")
    ent = Engagement.objects.filter(pk=value, tenant=eng.tenant).select_related("methodology").first()
    if ent is None or is_programme(ent) or ent.pk == eng.pk:
        cv.fail("enterprise", "Choose an enterprise assessment from the list.")
    clash = eng.programme_sites.filter(enterprise=ent).exclude(pk=site.pk or 0).first()
    if clash:
        cv.fail("enterprise", f"That assessment is already linked to {clash.name}.")
    return ent


def save_site(user, eng, data, site=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    if not is_programme(eng):
        cv.fail("engagement", "The site register belongs to a Programme Edition assessment.")
    cfg = site_config(eng.methodology)
    x = site or ProgrammeSite(engagement=eng)
    if site is None or "name" in data:
        x.name = cv.text(data.get("name"), "name", 200, required=True)
    for f, limit in SITE_TEXT:
        if f != "name" and f in data:
            setattr(x, f, cv.text(data[f], f, limit))
    if "authorisations" in data:
        incoming = data["authorisations"]
        known = {a["code"] for a in cfg["authorisations"]}
        if not isinstance(incoming, dict) or any(k not in known for k in incoming):
            cv.fail("authorisations", "Use the authorisations set for this programme.")
        merged = dict(x.authorisations or {})
        for k, v in incoming.items():
            v = v if isinstance(v, dict) else {"status": v}
            cur = dict(merged.get(k) or {})
            if "status" in v:
                cur["status"] = cv.choice(v["status"], "authorisations", [c for c, _ in ProgrammeSite.AUTH])
            if "ref" in v:
                cur["ref"] = cv.text(v["ref"], "authorisations", 80)
            if "expires" in v:
                e = cv.day(v["expires"], "authorisations")
                cur["expires"] = str(e) if e else ""
            merged[k] = cur
        x.authorisations = merged
    if "activity" in data:
        x.activity = cv.choice(data["activity"], "activity", [c for c, _ in ProgrammeSite.ACTIVITY])
    if "barriers" in data:
        b = data["barriers"]
        known = {c["code"] for c in cfg["barriers"]}
        if not isinstance(b, list) or any(c not in known for c in b):
            cv.fail("barriers", "Choose from the listed barriers.")
        x.barriers = sorted(set(b))
    if "primary_blocker" in data:
        pb = data["primary_blocker"] or ""
        if pb and pb not in {c["code"] for c in cfg["barriers"]}:
            cv.fail("primary_blocker", "Choose one of the programme's barriers.")
        x.primary_blocker = pb
    if "sequence" in data:
        sq = data["sequence"]
        known = {a["code"] for a in cfg["authorisations"]}
        if not isinstance(sq, list) or any(c not in known for c in sq) or len(set(sq)) != len(sq):
            cv.fail("sequence", "List each of the programme's authorisations at most once.")
        x.sequence = sq
    for f, lo, hi in (("lat", -90, 90), ("lon", -180, 180)):
        if f in data:
            v = data[f]
            if v in (None, ""):
                setattr(x, f, None)
            else:
                try:
                    fv = float(v)
                except (TypeError, ValueError):
                    cv.fail(f, "Enter a number.")
                if isinstance(v, bool) or not lo <= fv <= hi:
                    cv.fail(f, f"Enter a value between {lo} and {hi}.")
                setattr(x, f, fv)
    if "geocode_grade" in data:
        x.geocode_grade = cv.choice(data["geocode_grade"] or "", "geocode_grade", ["", "A", "B", "C"])
    if "distance_to_buyer_km" in data:
        x.distance_to_buyer_km = cv.integer(data["distance_to_buyer_km"], "distance_to_buyer_km", 0, 5000)
    if "inspected" in data:
        if not isinstance(data["inspected"], bool):
            cv.fail("inspected", "Send true or false.")
        x.inspected = data["inspected"]
    if "enterprise" in data:
        x.enterprise = _enterprise_for(eng, x, data["enterprise"])
    x.save()
    log_site_event(user, x, data)
    AuditLog.record(user, "programme_site", x, {"name": x.name})
    return x


def delete_site(user, eng, site):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    AuditLog.record(user, "programme_site_delete", site, {"name": site.name})
    site.delete()


def site_rollup(eng):
    """Counts the programme report and dashboard show. Empty when the register is empty or the edition is not Programme."""
    sites = programme_sites(eng)
    if not sites:
        return None
    cfg = site_config(eng.methodology)
    labels = {b["code"]: b["label"] for b in cfg["barriers"]}
    barrier = {c: sum(1 for x in sites if c in x["barriers"]) for c in labels}
    districts = {}
    for x in sites:
        row = districts.setdefault(x["district"] or "Unassigned", {"district": x["district"] or "Unassigned", "sites": 0,
                                                                  "authorised": 0, "trading": 0})
        row["sites"] += 1
        row["authorised"] += x["authorised"]
        row["trading"] += x["activity"] == "trading"
    far = [x["distance_to_buyer_km"] for x in sites if x["distance_to_buyer_km"] is not None]
    return {"total": len(sites), "equipped": sum(x["activity"] in ("equipped", "trading", "paused") for x in sites),
            "authorised": sum(x["authorised"] for x in sites), "trading": sum(x["activity"] == "trading" for x in sites),
            "inspected": sum(x["inspected"] for x in sites),
            "linked": [{"site": x["name"], "enterprise": x["enterprise"]["name"], "headline": x["enterprise"]["headline"],
                        "ehi": x["enterprise"]["ehi"], "name_mismatch": x["enterprise"]["name_mismatch"]}
                       for x in sites if x["enterprise"]],
            "auth_granted": [{"code": a["code"], "label": a["label"],
                              "sites": sum(x["authorisations"][a["code"]]["status"] in AUTH_DONE for x in sites)}
                             for a in cfg["authorisations"]],
            "barriers": [{"code": c, "label": labels[c], "sites": n} for c, n in sorted(barrier.items(), key=lambda t: -t[1]) if n],
            "districts": sorted(districts.values(), key=lambda r: r["district"]),
            "median_distance_km": sorted(far)[len(far) // 2] if far else None,
            "trading_without_authorisation": [x["name"] for x in sites if x["activity"] == "trading" and not x["authorised"]]}


def _h1(x):
    """One decimal place, half up, like the headline index (never Python's float rounding)."""
    return float(Decimal(str(x)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


PROGRAMME_MIX = {"maturity": 70, "sites": 30}          # share of the programme index
SITE_MIX = {"authorised": 40, "trading": 35, "barrier_free": 25}  # share of the site index; inspection is assurance, not performance


def programme_score(eng, calc):
    """Programme index: the maturity index blended with how far the host sites have actually got.
    The maturity index is never altered: this is a separate, reported figure. Not produced until the maturity headline
    is shown and at least one site is registered; the classification can never exceed the maturity headline."""
    if not is_programme(eng):
        return None
    ro = site_rollup(eng)
    ehi, headline = calc.get("ehi"), calc.get("headline_display")
    if ro is None or ehi is None or not headline:
        why = "Register the host sites." if ro is None else "The maturity headline is not yet available (coverage or critical indicators)."
        return {"available": False, "reason": why}
    sites = programme_sites(eng)
    n = ro["total"]
    parts = {"authorised": ro["authorised"] / n * 100, "trading": ro["trading"] / n * 100,
             "barrier_free": sum(1 for x in sites if not x["barriers"]) / n * 100}
    site_index = sum(parts[k] * w for k, w in SITE_MIX.items()) / sum(SITE_MIX.values())
    maturity = float(ehi)
    index = (maturity * PROGRAMME_MIX["maturity"] + site_index * PROGRAMME_MIX["sites"]) / sum(PROGRAMME_MIX.values())
    bands = [(b.lower, b.name) for b in ClassificationBand.objects.filter(version=eng.methodology)] or calc_mod.DEFAULT_BANDS
    arithmetic = calc_mod.classify(index, bands)
    klass = arithmetic
    capped = calc_mod.band_rank(headline, bands) < calc_mod.band_rank(arithmetic, bands)
    if capped:
        klass = headline
    inspected = ro["inspected"] / n * 100
    notes = []
    if capped:
        notes.append(f"Held to {headline} by the maturity headline.")
    if inspected < 50:
        notes.append(f"Only {round(inspected)}% of sites were inspected by the assessment team; the site figures rest largely on what was reported.")
    return {"available": True, "index": _h1(index), "class": klass, "arithmetic_class": arithmetic, "capped": capped,
            "maturity": _h1(maturity), "site_index": _h1(site_index),
            "site_parts": {k: _h1(v) for k, v in parts.items()}, "inspected_share": _h1(inspected),
            "mix": PROGRAMME_MIX, "site_mix": SITE_MIX, "notes": notes}


# ---------------------------------------------------------------- governance pack
GOV_FIRST = {"deliverable": "not_evidenced", "design_risk": "unverified", "decision": "pending", "cadence": "not_started",
             "stakeholder": "not_engaged"}
GOV_TEXT = (("detail", 4000), ("evidence_note", 4000), ("reference", 80), ("owner", 200))
GOV_GOOD = {"deliverable": {"delivered"}, "design_risk": {"in_place"}, "decision": {"approved", "amended"}, "cadence": {"active"},
            "stakeholder": {"committed"}}


def gov_dict(x, today=None):
    today = today or timezone.localdate()
    labels = dict(GovernanceItem.STATUSES[x.kind])
    return {"id": x.pk, "kind": x.kind, "title": x.title, "detail": x.detail, "evidence_note": x.evidence_note,
            "reference": x.reference, "owner": x.owner, "status": x.status, "status_label": labels.get(x.status, x.status),
            "due_date": str(x.due_date or ""), "decided_on": str(x.decided_on or ""), "order": x.order,
            "responsibilities": x.responsibilities or [],
            "overdue": bool(x.due_date and x.due_date < today and x.status not in GOV_GOOD[x.kind] and x.status != "deferred")}


def governance_pack(eng):
    """Items grouped by kind with counts. Empty kinds are kept so the screen and report can say 'none recorded'."""
    out = {k: [] for k, _ in GovernanceItem.KINDS}
    for x in eng.governance_items.all():
        out[x.kind].append(gov_dict(x))
    summary = {k: {"total": len(v), "settled": sum(i["status"] in GOV_GOOD[k] for i in v)} for k, v in out.items()}
    return {**out, "summary": summary, "responsibility_gaps": responsibility_gaps(out["stakeholder"])}


def responsibility_gaps(stakeholders):
    """Every action needs exactly one accountable party. Returns the actions that have none, or more than one."""
    held, names = {}, {}
    for st in stakeholders:
        if st["status"] == "withdrawn":
            continue
        for r in st["responsibilities"]:
            # one action is one intervention where the row is linked to one, else the same words ignoring case and spacing
            key = ("iv", r["intervention"]) if r.get("intervention") else ("t", " ".join(r["action"].casefold().split()))
            names.setdefault(key, r["action"])
            held.setdefault(key, []).append((st["title"], r["role"]))
    gaps = []
    for key, rows in held.items():
        action = names[key]
        owners = [n for n, role in rows if role == "A"]
        if len(owners) != 1:
            gaps.append({"action": action, "accountable": owners, "problem": "No one is accountable" if not owners else "More than one party is accountable"})
    return gaps


def _responsibilities(eng, value):
    if not isinstance(value, list) or len(value) > 60:
        cv.fail("responsibilities", "Send a list of responsibilities.")
    valid = {c for c, _ in GovernanceItem.ROLES}
    out, seen = [], set()
    for r in value:
        if not isinstance(r, dict):
            cv.fail("responsibilities", "Each responsibility needs an action and a role.")
        iv = r.get("intervention")
        action = cv.text(r.get("action"), "responsibilities", 300)
        if iv not in (None, ""):
            i = eng.interventions.filter(pk=cv.integer(iv, "responsibilities", 1, blank_ok=False)).first()
            if i is None:
                cv.fail("responsibilities", "That intervention is not part of this assessment.")
            action = action or i.action[:300]
        if not action:
            cv.fail("responsibilities", "Say which action each responsibility is for.")
        role = cv.choice(r.get("role"), "responsibilities", sorted(valid))
        if action.lower() in seen:
            cv.fail("responsibilities", f"'{action}' is listed twice for one stakeholder.")
        seen.add(action.lower())
        out.append({"action": action, "role": role, "intervention": int(iv) if iv not in (None, "") else None})
    return out


@transaction.atomic
def save_governance_item(user, eng, data, item=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    if item is None:
        kind = cv.choice(data.get("kind"), "kind", [c for c, _ in GovernanceItem.KINDS])
        item = GovernanceItem(engagement=eng, kind=kind, status=GOV_FIRST[kind],
                              order=eng.governance_items.filter(kind=kind).count())
    elif "kind" in data and data["kind"] != item.kind:
        cv.fail("kind", "The kind of an item cannot change.")
    if item.pk is None or "title" in data:
        item.title = cv.text(data.get("title"), "title", 300, required=True)
    for f, limit in GOV_TEXT:
        if f in data:
            setattr(item, f, cv.text(data[f], f, limit))
    if "responsibilities" in data:
        if item.kind != "stakeholder":
            cv.fail("responsibilities", "Only a stakeholder carries responsibilities.")
        item.responsibilities = _responsibilities(eng, data["responsibilities"])
    if "status" in data:
        item.status = cv.choice(data["status"], "status", [c for c, _ in GovernanceItem.STATUSES[item.kind]])
        if item.kind == "decision":
            item.decided_on = timezone.localdate() if item.status != "pending" else None
    for f in ("due_date", "decided_on"):
        if f in data:
            setattr(item, f, cv.day(data[f], f))
    if "order" in data:
        item.order = cv.integer(data["order"], "order", 0, 10000, blank_ok=False)
    item.save()
    AuditLog.record(user, "governance_item", item, {"kind": item.kind, "title": item.title, "status": item.status})
    return item


def delete_governance_item(user, eng, item):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    AuditLog.record(user, "governance_item_delete", item, {"kind": item.kind, "title": item.title})
    item.delete()


# ---------------------------------------------------------------- roadmap and recovery trajectory
def _moves(eng, ivs):
    """The level each intervention is meant to move its indicator to: the approved target, else one level up."""
    resp = {r.indicator.code: r for r in eng.responses.select_related("indicator")}
    moves = {}
    for i in ivs:
        r = resp.get(i.indicator_code)
        if r is None or r.na_effective:
            continue
        base = r.score if r.score is not None else 0
        level = r.target if r.target is not None and r.target > base else min(5, base + 1)
        moves[i.indicator_code] = max(moves.get(i.indicator_code, 0), level)
    return moves


def _step(label, key, inds, moves, bands, base_ehi):
    out = calc_mod.project(inds, moves, bands=bands)
    if out is None:
        return {"key": key, "label": label, "available": False, "moves": len(moves)}
    return {"key": key, "label": label, "available": True, "ehi": _h1(out["ehi"]), "class": out["class"],
            "delta": _h1(Decimal(str(_h1(out["ehi"]))) - Decimal(str(_h1(base_ehi)))), "moves": len(moves)}


def checkpoint_dict(c):
    return {"id": c.pk, "title": c.title, "date": str(c.date), "note": c.note}


def measure_dict(m):
    return {"id": m.pk, "name": m.name, "baseline": m.baseline, "targets": m.targets, "order": m.order, "kind": m.kind,
            "criterion": m.criterion, "met": m.met, "met_on": str(m.met_on or ""), "count": m.count, "goal": m.goal, "nested": m.nested}


def roadmap(eng):
    """Scenario trajectory, dated windows for each approved intervention, checkpoints with the projected index at each,
    and the measures table. Projections are what-ifs on the same basis as the index, not forecasts."""
    ivs = list(eng.interventions.filter(status__in=("approved", "done")).order_by("due_date", "id"))
    bands = [(b.lower, b.name) for b in ClassificationBand.objects.filter(version=eng.methodology)] or calc_mod.DEFAULT_BANDS
    inds = asvc.engine_inputs(eng)
    base = calc_mod.project(inds, {}, bands=bands)
    cps = list(eng.checkpoints.all())
    out = {"windows": [], "checkpoints": [], "measures": [measure_dict(m) for m in eng.roadmap_measures.all()],
           "scenarios": [], "next_band": None}
    start0 = eng.period_start
    for i in ivs:
        out["windows"].append({"id": i.pk, "indicator": i.indicator_code, "action": i.action, "priority": i.priority,
                               "containment": i.kind == "containment", "owner": i.owner, "status": i.status,
                               "start": str(i.start_date or start0 or ""), "due": str(i.due_date or ""),
                               "stage": i.vcam_stage})
    if base is None:
        out["scenarios"] = []
        out["checkpoints"] = [{**checkpoint_dict(c), "projected": None, "interventions": 0} for c in cps]
        return out
    b0 = base["ehi"]
    steps = [{"key": "current", "label": "Today's assessment", "available": True, "ehi": _h1(b0), "class": base["class"], "delta": 0.0, "moves": 0}]
    p1 = [i for i in ivs if i.priority == "P1" or i.kind == "containment"]
    if p1:
        steps.append(_step("After the priority-1 actions", "p1", inds, _moves(eng, p1), bands, b0))
    if ivs and len(ivs) != len(p1):
        steps.append(_step("After every approved intervention", "all", inds, _moves(eng, ivs), bands, b0))
    end = {i.code: i.target for i in inds if i.target is not None and not i.na}
    if end:
        steps.append(_step("Every gap to target closed", "end", inds, end, bands, b0))
    out["scenarios"] = steps
    ordered = sorted(bands, key=lambda t: t[0])
    above = [(lo, name) for lo, name in ordered if float(lo) > float(b0)]
    if above:
        lo, name = above[0]
        out["next_band"] = {"name": name, "lower": float(lo), "levels_needed": calc_mod.levels_to_reach(inds, float(lo), bands=bands)}
    for c in cps:
        due = [i for i in ivs if i.due_date and i.due_date <= c.date]
        proj = _step("", "cp", inds, _moves(eng, due), bands, b0) if due else None
        out["checkpoints"].append({**checkpoint_dict(c), "interventions": len(due),
                                   "projected": None if proj is None or not proj["available"] else {"ehi": proj["ehi"], "class": proj["class"]}})
    return out


def save_checkpoint(user, eng, data, cp=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    cp = cp or Checkpoint(engagement=eng)
    if cp.pk is None or "title" in data:
        cp.title = cv.text(data.get("title"), "title", 200, required=True)
    if cp.pk is None or "date" in data:
        d = cv.day(data.get("date"), "date")
        if d is None:
            cv.fail("date", "Enter the date of the checkpoint.")
        cp.date = d
    if "note" in data:
        cp.note = cv.text(data["note"], "note", 300)
    cp.save()
    AuditLog.record(user, "roadmap_checkpoint", cp, {"title": cp.title, "date": str(cp.date)})
    return cp


def delete_checkpoint(user, eng, cp):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    key = str(cp.pk)
    for m in eng.roadmap_measures.all():
        if key in m.targets:
            m.targets = {k: v for k, v in m.targets.items() if k != key}
            m.save(update_fields=["targets"])
    AuditLog.record(user, "roadmap_checkpoint_delete", cp, {"title": cp.title})
    cp.delete()


def save_measure(user, eng, data, m=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    m = m or RoadmapMeasure(engagement=eng, order=eng.roadmap_measures.count())
    if m.pk is None or "name" in data:
        m.name = cv.text(data.get("name"), "name", 200, required=True)
    if "baseline" in data:
        m.baseline = cv.text(data["baseline"], "baseline", 200)
    if "kind" in data:
        m.kind = cv.choice(data["kind"], "kind", [c for c, _ in RoadmapMeasure.KINDS])
    if "criterion" in data:
        m.criterion = cv.text(data["criterion"], "criterion", 300)
    if m.kind == "graduation" and not m.criterion:
        cv.fail("criterion", "State what must be true for the enterprise to graduate, e.g. three months of positive cash flow.")
    for f in ("count", "goal"):
        if f in data:
            setattr(m, f, cv.integer(data[f], f, 0, 10_000_000))
    for f in ("met", "nested"):
        if f in data:
            if not isinstance(data[f], bool):
                cv.fail(f, "Send true or false.")
            setattr(m, f, data[f])
    if m.kind == "funnel" and m.count is None:
        cv.fail("count", "Enter how many there are now at this stage.")
    if "met_on" in data:
        m.met_on = cv.day(data["met_on"], "met_on")
    if m.kind == "graduation":
        if m.met and not m.met_on:
            m.met_on = timezone.localdate()
        if not m.met:
            m.met_on = None
    if "targets" in data:
        t = data["targets"]
        ids = {str(i) for i in eng.checkpoints.values_list("pk", flat=True)}
        if not isinstance(t, dict) or any(k not in ids for k in t):
            cv.fail("targets", "Targets must be keyed by this assessment's checkpoints.")
        m.targets = {k: cv.text(v, "targets", 200) for k, v in t.items() if v not in ("", None)}
    m.save()
    AuditLog.record(user, "roadmap_measure", m, {"name": m.name})
    return m


def delete_measure(user, eng, m):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    AuditLog.record(user, "roadmap_measure_delete", m, {"name": m.name})
    m.delete()


# ---------------------------------------------------------------- per-site compliance tracker
STUCK_DAYS = 120
EXPIRY_WARN_DAYS = 90
AUTH_RANK = {"unknown": 0, "not_started": 0, "applied": 1, "granted": 2, "not_required": 2, "refused": -1, "expired": -1}
ACT_RANK = {"planned": 0, "equipped": 1, "trading": 2, "paused": 1, "closed": -1}


def _snapshot(x):
    return {"authorisations": {k: (v or {}).get("status", "not_started") for k, v in (x.authorisations or {}).items()},
            "blocker": x.primary_blocker, "activity": x.activity, "gating": x.gating_issue}


def log_site_event(user, x, data):
    """Write a dated reading when anything the tracker watches changes, or when an update note is given."""
    snap, last = _snapshot(x), x.events.order_by("-on", "-id").first()
    note = cv.text(data.get("update_note", ""), "update_note", 2000) if "update_note" in data else ""
    on = cv.day(data.get("as_at"), "as_at") if data.get("as_at") else timezone.localdate()
    if last is not None and last.snapshot == snap and not note:
        return None
    return SiteEvent.objects.create(site=x, on=on, note=note, snapshot=snap, created_by=user)


def _score(snap, codes):
    auth = snap.get("authorisations", {})
    return sum(AUTH_RANK.get(auth.get(c, "not_started"), 0) for c in codes) + ACT_RANK.get(snap.get("activity", "planned"), 0)


def _trajectory(events, codes):
    if len(events) < 2:
        return "unknown"
    a, b = _score(events[0].snapshot, codes), _score(events[-1].snapshot, codes)
    return "progressed" if b > a else "regressed" if b < a else "no_movement"


def _days_in_blocker(events, today):
    """How long the site's current primary blocker has been recorded without a break."""
    if not events or not events[-1].snapshot.get("blocker"):
        return 0
    cur, since = events[-1].snapshot["blocker"], events[-1].on
    for e in reversed(events):
        if e.snapshot.get("blocker") != cur:
            break
        since = e.on
    return (today - since).days


def compliance_tracker(eng, today=None):
    if not is_programme(eng):
        return None
    today = today or timezone.localdate()
    cfg = site_config(eng.methodology)
    codes = [a["code"] for a in cfg["authorisations"]]
    labels = {b["code"]: b["label"] for b in cfg["barriers"]}
    alabel = {a["code"]: a["label"] for a in cfg["authorisations"]}
    rows = []
    for x in eng.programme_sites.prefetch_related("events"):
        d = site_dict(x, cfg)
        events = list(x.events.all())
        done = {c for c, h in d["authorisations"].items() if h["status"] in AUTH_DONE}
        order = [c for c in (x.sequence or []) if c in alabel] + [c for c in codes if c not in (x.sequence or [])]
        nxt = next((c for c in order if c not in done), None)
        expiring = []
        for c, h in d["authorisations"].items():
            if h["expires"] and h["status"] == "granted":
                days = (dt.date.fromisoformat(h["expires"]) - today).days
                if days <= EXPIRY_WARN_DAYS:
                    expiring.append({"code": c, "label": alabel.get(c, c), "expires": h["expires"], "days": days})
        days = _days_in_blocker(events, today)
        rows.append({"id": x.pk, "name": x.name, "district": x.district, "activity": x.activity, "authorisations": d["authorisations"],
                     "authorised": d["authorised"], "gating_issue": x.gating_issue, "primary_blocker": x.primary_blocker,
                     "primary_blocker_label": labels.get(x.primary_blocker, ""), "next_step": alabel.get(nxt, "") if nxt else "",
                     "trajectory": _trajectory(events, codes), "readings": len(events), "days_in_blocker": days,
                     "stuck": bool(x.primary_blocker and not d["authorised"] and days >= STUCK_DAYS),
                     "expiring": expiring, "operating_unauthorised": x.activity == "trading" and not d["authorised"],
                     "last_reading": str(events[-1].on) if events else ""})
    counts = {k: sum(r["trajectory"] == k for r in rows) for k in ("progressed", "no_movement", "regressed", "unknown")}
    blockers = {}
    for r in rows:
        if r["primary_blocker"] and not r["authorised"]:
            blockers[r["primary_blocker_label"]] = blockers.get(r["primary_blocker_label"], 0) + 1
    return {"authorisations": cfg["authorisations"], "rows": rows, "trajectory": counts, "stuck_days": STUCK_DAYS,
            "stuck": [r["name"] for r in rows if r["stuck"]],
            "expiring": [{"site": r["name"], **e} for r in rows for e in r["expiring"]],
            "blockers": sorted(({"label": k, "sites": v} for k, v in blockers.items()), key=lambda t: -t["sites"]),
            "operating_unauthorised": [r["name"] for r in rows if r["operating_unauthorised"]]}


def site_history(eng, site):
    return [{"id": e.pk, "on": str(e.on), "note": e.note, "snapshot": e.snapshot} for e in site.events.all()]


# ---------------------------------------------------------------- spend and unit costs
MONEY_MAX = Decimal("999999999999.99")
SMALL_BASE = 10


def line_dict(x):
    return {"id": x.pk, "phase": x.phase, "phase_label": x.get_phase_display(), "category": x.category, "description": x.description,
            "currency": x.currency, "amount_original": str(x.amount_original), "fx_rate": None if x.fx_rate is None else str(x.fx_rate),
            "amount_zar": str(x.amount_zar), "source": x.source, "verified": x.verified, "assumed": x.assumed, "note": x.note}


def basis_dict(x):
    return {"id": x.pk, "name": x.name, "count": x.count, "source": x.source, "note": x.note, "auto": False}


def save_spend_line(user, eng, data, line=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    x = line or SpendLine(engagement=eng)
    if line is None or "phase" in data:
        x.phase = cv.choice(data.get("phase"), "phase", [c for c, _ in SpendLine.Phase.choices])
    if line is None or "description" in data:
        x.description = cv.text(data.get("description"), "description", 300, required=True)
    for f, limit in (("category", 80), ("source", 300), ("note", 300)):
        if f in data:
            setattr(x, f, cv.text(data[f], f, limit))
    if line is None or "currency" in data:
        x.currency = cv.choice(data.get("currency", "ZAR"), "currency", [c for c, _ in SpendLine.CURRENCIES])
    if line is None or "amount_original" in data:
        amt = cv.decimal(data.get("amount_original"), "amount_original")
        if amt is None or amt < 0 or amt > MONEY_MAX:
            cv.fail("amount_original", "Enter an amount of zero or more.")
        x.amount_original = amt.quantize(Decimal("0.01"))
    if "fx_rate" in data:
        fx = cv.decimal(data["fx_rate"], "fx_rate", hi=Decimal("999999"))
        x.fx_rate = None if fx is None else fx.quantize(Decimal("0.0001"))
    if x.currency == "ZAR":
        x.fx_rate = None
        x.amount_zar = x.amount_original
    else:
        if x.fx_rate is None or x.fx_rate <= 0:
            cv.fail("fx_rate", "Give the exchange rate in rand per unit of the currency.")
        x.amount_zar = (x.amount_original * x.fx_rate).quantize(Decimal("0.01"))
        if x.amount_zar > MONEY_MAX:
            cv.fail("amount_original", "That amount is too large once converted.")
    for f in ("verified", "assumed"):
        if f in data:
            if not isinstance(data[f], bool):
                cv.fail(f, "Send true or false.")
            setattr(x, f, data[f])
    x.save()
    AuditLog.record(user, "spend_line", x, {"phase": x.phase, "amount_zar": str(x.amount_zar)})
    return x


def delete_spend_line(user, eng, x):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    AuditLog.record(user, "spend_line_delete", x, {"description": x.description})
    x.delete()


def save_unit_basis(user, eng, data, b=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    b = b or UnitBasis(engagement=eng)
    if b.pk is None or "name" in data:
        b.name = cv.text(data.get("name"), "name", 120, required=True)
    if b.pk is None or "count" in data:
        n = cv.integer(data.get("count"), "count", 1, 10_000_000, blank_ok=False)
        b.count = n
    for f, limit in (("source", 300), ("note", 300)):
        if f in data:
            setattr(b, f, cv.text(data[f], f, limit))
    b.save()
    AuditLog.record(user, "unit_basis", b, {"name": b.name, "count": b.count})
    return b


def delete_unit_basis(user, eng, b):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    AuditLog.record(user, "unit_basis_delete", b, {"name": b.name})
    b.delete()


def spend_bases(eng):
    """Recorded counts plus, for a programme, the counts the site register already holds."""
    out = [basis_dict(b) for b in eng.unit_bases.all()]
    ro = site_rollup(eng) if is_programme(eng) else None
    if ro:
        for name, n in (("Host sites registered", ro["total"]), ("Sites equipped", ro["equipped"]),
                        ("Sites trading", ro["trading"]), ("Sites holding every authorisation", ro["authorised"])):
            if n:
                out.append({"id": None, "name": name, "count": n, "source": "Site register", "note": "", "auto": True})
    return out


def spend_summary(eng):
    lines = list(eng.spend_lines.all())
    if not lines:
        return None
    zero = Decimal("0")
    phase = {p: sum((x.amount_zar for x in lines if x.phase == p), zero) for p, _ in SpendLine.Phase.choices}
    spent = [x for x in lines if x.phase == "spent"]
    cats = {}
    for x in spent:
        cats[x.category or "Uncategorised"] = cats.get(x.category or "Uncategorised", zero) + x.amount_zar
    shares = [{"category": k, "amount": str(v), "share": _h1(v / phase["spent"] * 100) if phase["spent"] else None}
              for k, v in sorted(cats.items(), key=lambda t: -t[1])]
    bases = spend_bases(eng)
    numerators = [("Spent", phase["spent"])]
    if phase["uncommitted"]:
        numerators.append(("Uncommitted", phase["uncommitted"]))
    if phase["committed"]:
        numerators.append(("Committed, not yet spent", phase["committed"]))
    if len(cats) > 1:
        for k, v in sorted(cats.items(), key=lambda t: -t[1])[:2]:
            numerators.append((f"Spent on {k.lower()}", v))
    units = []
    for b in bases:
        row = {"basis": b["name"], "count": b["count"], "source": b["source"], "small": b["count"] < SMALL_BASE, "costs": {}}
        for label, amount in numerators:
            if amount:
                row["costs"][label] = str((amount / b["count"]).quantize(Decimal("1")))
        units.append(row)
    budget = phase["budget"]
    return {"phase": {k: str(v) for k, v in phase.items()}, "burn_rate": _h1(phase["spent"] / budget * 100) if budget else None,
            "shares": shares, "bases": bases, "unit_costs": units, "numerators": [n for n, a in numerators if a],
            "quality": {"lines": len(lines), "without_source": sum(1 for x in lines if not x.source),
                        "unverified_spent": str(sum((x.amount_zar for x in spent if not x.verified), zero)),
                        "assumed_spent": str(sum((x.amount_zar for x in spent if x.assumed), zero)),
                        "foreign": sorted({x.currency for x in lines if x.currency != "ZAR"})}}


# ---------------------------------------------------------------- market mapping records
def buyer_dict(b):
    return {"id": b.pk, "name": b.name, "kind": b.kind, "kind_label": b.get_kind_display(), "district": b.district, "location": b.location,
            "lat": b.lat, "lon": b.lon, "price_per_kg": None if b.price_per_kg is None else str(b.price_per_kg), "source": b.source, "note": b.note}


def supply_dict(a):
    from .market import area_context

    return {"id": a.pk, "name": a.name, "district": a.district, "tonnes_per_year": str(a.tonnes_per_year), "basis": a.basis,
            "population": a.population, "households": a.households, "poverty_pct": None if a.poverty_pct is None else str(a.poverty_pct),
            "context_source": a.context_source, "context": area_context(a)}


def _coords(data, obj):
    for f, lo, hi in (("lat", -90, 90), ("lon", -180, 180)):
        if f in data:
            v = data[f]
            if v in (None, ""):
                setattr(obj, f, None)
                continue
            try:
                fv = float(v)
            except (TypeError, ValueError):
                cv.fail(f, "Enter a number.")
            if isinstance(v, bool) or not lo <= fv <= hi:
                cv.fail(f, f"Enter a value between {lo} and {hi}.")
            setattr(obj, f, fv)
    if (obj.lat is None) != (obj.lon is None):
        cv.fail("lat", "Give both latitude and longitude, or neither.")


def save_buyer(user, eng, data, b=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    b = b or Buyer(engagement=eng)
    if b.pk is None or "name" in data:
        b.name = cv.text(data.get("name"), "name", 200, required=True)
    if b.pk is None or "kind" in data:
        b.kind = cv.choice(data.get("kind", "specialist"), "kind", [c for c, _ in Buyer.KINDS])
    for f, n in (("district", 120), ("location", 300), ("source", 300), ("note", 300)):
        if f in data:
            setattr(b, f, cv.text(data[f], f, n))
    if "price_per_kg" in data:
        b.price_per_kg = cv.decimal(data["price_per_kg"], "price_per_kg", hi=Decimal("999999"))
    _coords(data, b)
    b.save()
    AuditLog.record(user, "buyer", b, {"name": b.name, "kind": b.kind})
    return b


def delete_buyer(user, eng, b):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    AuditLog.record(user, "buyer_delete", b, {"name": b.name})
    b.delete()


def save_supply_area(user, eng, data, a=None):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    a = a or SupplyArea(engagement=eng)
    if a.pk is None or "name" in data:
        a.name = cv.text(data.get("name"), "name", 200, required=True)
    if a.pk is None or "tonnes_per_year" in data:
        t = cv.decimal(data.get("tonnes_per_year"), "tonnes_per_year", hi=Decimal("9999999999"))
        if t is None:
            cv.fail("tonnes_per_year", "Enter the tonnes generated a year.")
        a.tonnes_per_year = t.quantize(Decimal("0.01"))
    for f, n in (("district", 120), ("basis", 300), ("context_source", 300)):
        if f in data:
            setattr(a, f, cv.text(data[f], f, n))
    for f in ("population", "households"):
        if f in data:
            setattr(a, f, cv.integer(data[f], f, 0, 1_000_000_000))
    if "poverty_pct" in data:
        p = cv.decimal(data["poverty_pct"], "poverty_pct", hi=Decimal("100"))
        a.poverty_pct = None if p is None else p.quantize(Decimal("0.1"))
    if a.population and a.households and a.households > a.population:
        cv.fail("households", "There cannot be more households than people.")
    a.save()
    AuditLog.record(user, "supply_area", a, {"name": a.name})
    return a


def delete_supply_area(user, eng, a):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    AuditLog.record(user, "supply_area_delete", a, {"name": a.name})
    a.delete()


def hub_site_dict(x):
    return {"id": x.pk, "name": x.name, "address": x.address, "municipality": x.municipality, "district": x.district,
            "lat": x.lat, "lon": x.lon, "geocode_grade": x.geocode_grade}


def save_hub_site(user, eng, data, x=None):
    """An enterprise's own site: where it trades from. A programme's sites belong on its site register."""
    from apps.assessments.models import Site

    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    if is_programme(eng):
        cv.fail("engagement", "A programme's sites are kept on its site register.")
    x = x or Site(engagement=eng)
    if x.pk is None or "name" in data:
        x.name = cv.text(data.get("name"), "name", 200, required=True)
    for f, n in (("address", 300), ("municipality", 120), ("district", 120)):
        if f in data:
            setattr(x, f, cv.text(data[f], f, n))
    if "geocode_grade" in data:
        x.geocode_grade = cv.choice(data["geocode_grade"] or "", "geocode_grade", ["", "A", "B", "C"])
    _coords(data, x)
    x.save()
    AuditLog.record(user, "hub_site", x, {"name": x.name})
    return x


def delete_hub_site(user, eng, x):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    AuditLog.record(user, "hub_site_delete", x, {"name": x.name})
    x.delete()


def save_market_model(user, eng, data):
    require_role(user, *STAFF_EDIT)
    asvc.ensure_editable(eng)
    m, _ = MarketModel.objects.get_or_create(engagement=eng)
    clean_model(data, m)
    m.save()
    AuditLog.record(user, "market_model", m, {})
    return m
