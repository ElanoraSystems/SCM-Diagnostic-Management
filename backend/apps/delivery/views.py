import csv

from apps.core import validate as cv
from apps.core.codes import indicator_sort_key
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response as R
from rest_framework.views import APIView

from apps.assessments import services as asvc
from apps.assessments.models import Engagement, Site, Status
from apps.assessments.views import load
from apps.core.security import is_staff, mask, require_role, require_staff

from . import qual
from . import services as s
from .siteconfig import site_config
from .models import (
    Contradiction, QualQuote, QualSource, QualTheme, Triangulation,
    AuthoredRisk, Checkpoint, RoadmapMeasure, SpendLine, UnitBasis, Buyer, MarketModel, SupplyArea, Beneficiary, DevelopmentPlan, EvidenceRequest, Finding, ImportBatch, Intervention, KPIObservation, ManagementResponse,
    GovernanceItem, MaterialFlow, PlanAction, ProgrammeSite, RootCause,
)


def d(obj, fields):
    out = {"id": obj.pk}
    for f in fields:
        v = getattr(obj, f)
        out[f] = str(v) if hasattr(v, "quantize") else v
    return out


FINDING = ("title", "symptom", "indicator_codes", "implication", "severity", "shared")
CAUSE = ("hypothesis", "why_chain", "supporting", "contradicting", "validation_test", "validation_result", "status")
MRESP = ("version", "stance", "text", "committed_action", "owner", "due_date", "review", "review_reason", "at")
IV = ("kind", "indicator_code", "action", "rationale", "alternatives", "vcam_stage", "vcam_reason", "ips_strategic",
      "ips_stakeholder", "ips_urgency", "ips_feasibility", "ips_dependency", "ips_risk", "ips_value", "ips_score",
      "priority", "override_p1", "containment_action", "owner", "start_date", "due_date", "kpi", "validation_method", "cost_range",
      "cost_zar", "funding_line", "release_condition", "benefit", "status", "decision_reason", "finding_id", "equipment_risk", "market_linkage")


def iv_dict(i):
    out = d(i, IV)
    out["depends_on"] = [x.pk for x in i.depends_on.all()]
    out["sequencing_blockers"] = s.sequencing_blockers(i) if i.status == "proposed" else []
    return out


def load_for_findings(request, pk):
    """Staff see the engagement; client contributors see approved/published ones, but only shared findings."""
    user = request.user
    if is_staff(user):
        return load(request, pk), True
    org = user.organisation
    eng = get_object_or_404(Engagement, pk=pk, client=org if org.kind == "client" else None,
                            status__in=[Status.APPROVED, Status.PUBLISHED])
    return eng, False


class Findings(APIView):
    def get(self, request, pk):
        eng, staff = load_for_findings(request, pk)
        qs = eng.findings.prefetch_related("causes", "responses")
        if not staff:
            qs = qs.filter(shared=True)
        out = []
        for f in qs:
            row = d(f, FINDING)
            row["causes"] = [d(c, CAUSE) for c in f.causes.all()] if staff else []
            row["responses"] = [d(m, MRESP) for m in f.responses.all()]
            out.append(row)
        return R(out)

    def post(self, request, pk):
        f = s.save_finding(request.user, load(request, pk, staff=True), request.data)
        return R(d(f, FINDING), status=201)


class FindingOne(APIView):
    def patch(self, request, pk, fid):
        eng = load(request, pk, staff=True)
        f = s.save_finding(request.user, eng, request.data, get_object_or_404(Finding, pk=fid, engagement=eng))
        return R(d(f, FINDING))


class Causes(APIView):
    def post(self, request, pk, fid):
        eng = load(request, pk, staff=True)
        c = s.save_cause(request.user, get_object_or_404(Finding, pk=fid, engagement=eng), request.data)
        return R(d(c, CAUSE), status=201)

    def patch(self, request, pk, fid, cid):
        eng = load(request, pk, staff=True)
        f = get_object_or_404(Finding, pk=fid, engagement=eng)
        c = s.save_cause(request.user, f, request.data, get_object_or_404(RootCause, pk=cid, finding=f))
        return R(d(c, CAUSE))


class MgmtResponses(APIView):
    def post(self, request, pk, fid):
        eng, _ = load_for_findings(request, pk)
        mr = s.add_management_response(request.user, get_object_or_404(Finding, pk=fid, engagement=eng), request.data)
        return R(d(mr, MRESP), status=201)


class MgmtReview(APIView):
    def post(self, request, pk, fid, rid):
        eng = load(request, pk, staff=True)
        mr = get_object_or_404(ManagementResponse, pk=rid, finding__pk=fid, finding__engagement=eng)
        return R(d(s.review_management_response(request.user, mr, request.data.get("review"),
                                                request.data.get("reason", "")), MRESP))


class Risk(APIView):
    """Risk register and heat map data. Staff see it live; client users only the published snapshot's register.
    Funders deliberately do not see it: they get the funding view and the funder brief, which carry the key risks."""

    def get(self, request, pk):
        from .riskregister import current

        eng, staff = load_for_findings(request, pk)
        if not staff and eng.status != Status.PUBLISHED:  # same rule as the client's engagement list and reports
            raise PermissionDenied("The risk assessment is available once the engagement is published.")
        reg = current(eng, live=staff and request.query_params.get("live") == "1")
        if not staff:  # advice not yet approved by a reviewer is a draft and stays with the consultants
            for row in reg["rows"]:
                row["actions"] = [a for a in row["actions"] if a.get("source") == "system" or a.get("status") == "approved"]
        return R(reg)


class AuthoredRisks(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R({"risks": s.authored_risks(eng)})

    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.risk_dict(s.save_risk(request.user, eng, request.data)), status=201)


class AuthoredRiskOne(APIView):
    def patch(self, request, pk, rid):
        eng = load(request, pk, staff=True)
        r = get_object_or_404(AuthoredRisk, pk=rid, engagement=eng)
        return R(s.risk_dict(s.save_risk(request.user, eng, request.data, r)))

    def delete(self, request, pk, rid):
        eng = load(request, pk, staff=True)
        s.delete_risk(request.user, eng, get_object_or_404(AuthoredRisk, pk=rid, engagement=eng))
        return R(status=204)


class EvidenceRequests(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R({"requests": s.evidence_requests(eng)})

    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.request_dict(s.save_evidence_request(request.user, eng, request.data), s.open_indicator_codes(eng)), status=201)


class EvidenceRequestOne(APIView):
    def patch(self, request, pk, qid):
        eng = load(request, pk, staff=True)
        q = get_object_or_404(EvidenceRequest, pk=qid, engagement=eng)
        return R(s.request_dict(s.save_evidence_request(request.user, eng, request.data, q), s.open_indicator_codes(eng)))

    def delete(self, request, pk, qid):
        eng = load(request, pk, staff=True)
        s.delete_evidence_request(request.user, eng, get_object_or_404(EvidenceRequest, pk=qid, engagement=eng))
        return R(status=204)


class Recommend(APIView):
    def post(self, request, pk):
        made = s.recommend(request.user, load(request, pk, staff=True))
        return R([iv_dict(i) for i in made], status=201)


class Interventions(APIView):
    def get(self, request, pk):
        eng = load(request, pk)
        qs = eng.interventions.prefetch_related("depends_on")
        if not is_staff(request.user):
            qs = qs.filter(status="approved")
        return R([iv_dict(i) for i in qs])

    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        require_role(request.user, "assessor", "engagement_lead")
        asvc.ensure_editable(eng)
        if not request.data.get("vcam_stage"):
            raise ValidationError({"vcam_stage": "Every intervention needs a VCAM stage tag."})
        iv = Intervention(engagement=eng, kind="manual", action=request.data.get("action", ""),
                          indicator_code=request.data.get("indicator_code", ""), vcam_stage=cv.integer(request.data.get("vcam_stage"), "vcam_stage", 1, 20, blank_ok=False))
        iv.save()
        iv = s.update_intervention(request.user, iv, {k: v for k, v in request.data.items() if k != "vcam_stage"})
        return R(iv_dict(iv), status=201)


class InterventionOne(APIView):
    def patch(self, request, pk, iid):
        eng = load(request, pk, staff=True)
        return R(iv_dict(s.update_intervention(request.user, get_object_or_404(Intervention, pk=iid, engagement=eng),
                                               request.data)))


class Envelope(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.support_envelope(eng))


class InterventionDecide(APIView):
    def post(self, request, pk, iid):
        eng = load(request, pk, staff=True)
        iv = get_object_or_404(Intervention, pk=iid, engagement=eng)
        return R(iv_dict(s.decide(request.user, iv, request.data.get("status"), request.data.get("reason", ""), request.data.get("priority"))))


class KPIs(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        defs = s.kpi_defs()
        return R({"dictionary": {k: {"name": v[0], "unit": v[1], "direction": v[2], "indicators": v[3]} for k, v in defs.items()},
                  "series": {k: s.kpi_series(eng, k) for k in sorted(set(eng.kpis.values_list("kpi", flat=True)))}})

    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        require_role(request.user, "assessor", "engagement_lead")
        asvc.ensure_editable(eng)
        kpi = request.data.get("kpi")
        defs = s.kpi_defs()
        if kpi not in defs:
            raise ValidationError({"kpi": "Unknown KPI."})
        _, unit, direction, _ = defs[kpi]
        o, _ = KPIObservation.objects.update_or_create(
            engagement=eng, kpi=kpi, period=cv.text(request.data.get("period"), "period", 20, required=True),
            defaults={"unit": unit, "direction": direction, "actual": s.D(request.data.get("actual")),
                      "baseline": s.D(request.data.get("baseline")), "target": s.D(request.data.get("target")),
                      "source": request.data.get("source", "")})
        return R(d(o, ("kpi", "period", "actual", "baseline", "target", "unit", "direction", "source")), status=201)


class Flow(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R({"summary": s.flow_summary(eng),
                  "rows": [d(f, ("period", "material", "tonnes_in", "tonnes_out", "residue", "other_out", "rejected",
                                 "stock_open", "stock_close", "source_document")) |
                           {"variance": None if s.balance(f) is None else str(s.balance(f))} for f in eng.flows.all()]})

    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        require_role(request.user, "assessor", "engagement_lead")
        asvc.ensure_editable(eng)
        row = request.data
        errs = s.validate_import("material_flow", {"schema_version": "1", "rows": [row]})
        if errs:
            raise ValidationError(errs)
        f = MaterialFlow.objects.create(engagement=eng, period=row["period"], material=row["material"],
                                        source_document=row.get("source_document", ""),
                                        **{k: s.D(row.get(k)) or 0 for k in ("tonnes_in", "tonnes_out", "residue", "other_out",
                                                                             "rejected", "stock_open", "stock_close")})
        return R({"id": f.pk, "variance": None if s.balance(f) is None else str(s.balance(f))}, status=201)


def ben_dict(b, staff_full):
    row = d(b, ("reference", "role", "full_name", "phone", "email", "id_number", "consent", "profile", "enrolled_on",
                "exit_on", "enterprise_ref"))
    return row if staff_full else mask(row)


class Beneficiaries(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R([ben_dict(b, True) for b in eng.beneficiaries.all()])

    def post(self, request, pk):
        b = s.create_beneficiary(request.user, load(request, pk, staff=True), request.data)
        return R(ben_dict(b, True), status=201)


class Competency(APIView):
    def post(self, request, pk, bid):
        eng = load(request, pk, staff=True)
        require_role(request.user, "assessor", "engagement_lead")
        b = get_object_or_404(Beneficiary, pk=bid, engagement=eng)
        scores = request.data.get("scores", {})
        if not scores or any(not 0 <= int(v) <= 5 for v in scores.values()):
            raise ValidationError({"scores": "Element scores 0-5 are required."})
        c = b.competencies.create(framework=request.data.get("framework", "general"), scores=scores,
                                  method=request.data.get("method", ""), assessor=request.user)
        return R({"id": c.pk}, status=201)


class IDP(APIView):
    def post(self, request, pk, bid):
        eng = load(request, pk, staff=True)
        plan = s.generate_idp(request.user, get_object_or_404(Beneficiary, pk=bid, engagement=eng))
        return R({"id": plan.pk, "actions": plan.actions.count()}, status=201)


def plan_dict(p):
    return {"id": p.pk, "kind": p.kind, "version": p.version, "status": p.status, "owner": p.owner.reference if p.owner else None,
            "actions": [d(a, ("title", "vcam_stage", "horizon", "owner", "mentor", "target_date", "milestone", "status",
                              "cost", "benefit", "actual")) for a in p.actions.order_by("vcam_stage", "id")]}


class Plans(APIView):
    def get(self, request, pk):
        eng = load(request, pk)
        qs = eng.plans.filter(status__in=["approved"]) if not is_staff(request.user) else eng.plans.all()
        return R([plan_dict(p) for p in qs.prefetch_related("actions")])

    def post(self, request, pk):  # generate a new EDP from the approved snapshot
        return R(plan_dict(s.generate_edp(request.user, load(request, pk, staff=True))), status=201)


class PlanApprove(APIView):
    def post(self, request, pk, plid):
        eng = load(request, pk, staff=True)
        return R(plan_dict(s.approve_plan(request.user, get_object_or_404(DevelopmentPlan, pk=plid, engagement=eng))))


class PlanActionOne(APIView):
    def patch(self, request, pk, plid, aid):
        eng = load(request, pk, staff=True)
        require_role(request.user, "assessor", "engagement_lead")
        a = get_object_or_404(PlanAction, pk=aid, plan__pk=plid, plan__engagement=eng)
        for f in ("status", "actual", "mentor", "owner", "target_date", "milestone", "cost", "completion_evidence"):
            if f in request.data:
                setattr(a, f, request.data[f])
        a.save()
        return R(d(a, ("title", "status", "actual")))


class Baseline(APIView):
    def get(self, request, pk):
        eng = load(request, pk)
        b = getattr(eng, "baseline", None)
        return R(None if b is None else {"data": b.data, "locked_at": b.locked_at})

    def post(self, request, pk):
        b = s.lock_baseline(request.user, load(request, pk, staff=True))
        return R({"data": b.data, "locked_at": b.locked_at}, status=201)


class Readiness(APIView):
    def get(self, request, pk):
        eng = load(request, pk)
        return R({"readiness": s.readiness(eng), "impact": s.impact_scorecard(eng),
                  "reassessments": [{"due_on": r.due_on, "label": r.label, "done": r.done} for r in eng.reassessments.all()]})


class Handoff(APIView):
    def post(self, request, pk):
        key = request.headers.get("Idempotency-Key") or request.data.get("idempotency_key")
        if not key:
            raise ValidationError("An Idempotency-Key is required.")
        h = s.funding_handoff(request.user, load(request, pk, staff=True), key)
        return R(h.payload, status=201)


class ImportValidate(APIView):
    def post(self, request, pk):
        load(request, pk, staff=True)
        return R({"errors": s.validate_import(request.data.get("kind"), request.data.get("payload", {}))})


class ImportCommit(APIView):
    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        key = request.headers.get("Idempotency-Key") or request.data.get("idempotency_key")
        if not key:
            raise ValidationError("An Idempotency-Key is required.")
        batch = s.stage_import(request.user, eng, key, request.data.get("kind"), request.data.get("source"),
                               request.data.get("payload", {}))
        if batch.status == "rejected":
            return R({"status": "rejected", "errors": batch.errors}, status=422)
        batch = s.commit_import(request.user, batch, request.data.get("resolution", ""))
        return R({"status": batch.status})


class Portfolio(APIView):
    """Cohort views across the tenant. Benchmarks and beneficiary figures appear only above the minimum cohort size."""

    def get(self, request):
        require_staff(request.user)
        qs = Engagement.objects.filter(tenant=request.user.organisation, status__in=["approved", "published"])
        rows, by_seg = [], {}
        for e in qs:
            c = asvc.compute(e)
            if c.get("status") == "ok" and c.get("ehi") is not None:
                rows.append(float(c["ehi"]))
                for seg in e.segments or ["unassigned"]:
                    by_seg.setdefault(seg, []).append(float(c["ehi"]))
        bench = {k: round(sum(v) / len(v), 1) for k, v in by_seg.items() if len(v) >= s.MIN_COHORT}
        return R({"engagements": qs.count(), "assessed": len(rows),
                  "average_ehi": round(sum(rows) / len(rows), 1) if len(rows) >= s.MIN_COHORT else None,
                  "benchmarks_by_segment": bench, "minimum_cohort": s.MIN_COHORT,
                  "beneficiaries": s.cohort_stats(request.user.organisation)})


class Export(APIView):
    """Indicator-level CSV. Free-text rationale is withheld from client and funder audiences."""

    def get(self, request, pk):
        eng = load(request, pk)
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="{eng.reference}-scores.csv"'
        w = csv.writer(resp)
        w.writerow(["indicator", "score", "grade", "target"] + (["rationale"] if is_staff(request.user) else []))
        for r in sorted(eng.responses.select_related("indicator"), key=lambda r: indicator_sort_key(r.indicator.code)):
            w.writerow([r.indicator.code, r.score, r.grade, r.target] + ([r.rationale] if is_staff(request.user) else []))
        return resp


class ProgrammeSites(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        cfg = site_config(eng.methodology)
        return R({"sites": s.programme_sites(eng), "rollup": s.site_rollup(eng), "authorisations": cfg["authorisations"],
                  "barrier_options": cfg["barriers"], "linkable": s.linkable_enterprises(eng),
                  "authorisation_states": [{"code": c, "label": n} for c, n in ProgrammeSite.AUTH]})

    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.site_dict(s.save_site(request.user, eng, request.data)), status=201)


class ProgrammeSiteOne(APIView):
    def patch(self, request, pk, sid):
        eng = load(request, pk, staff=True)
        x = get_object_or_404(ProgrammeSite, pk=sid, engagement=eng)
        return R(s.site_dict(s.save_site(request.user, eng, request.data, x)))

    def delete(self, request, pk, sid):
        eng = load(request, pk, staff=True)
        s.delete_site(request.user, eng, get_object_or_404(ProgrammeSite, pk=sid, engagement=eng))
        return R(status=204)


class Governance(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R({**s.governance_pack(eng), "kinds": [{"code": c, "label": n} for c, n in GovernanceItem.KINDS],
                  "statuses": {k: [{"code": c, "label": n} for c, n in v] for k, v in GovernanceItem.STATUSES.items()},
                  "roles": [{"code": c, "label": n} for c, n in GovernanceItem.ROLES]})

    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.gov_dict(s.save_governance_item(request.user, eng, request.data)), status=201)


class GovernanceOne(APIView):
    def patch(self, request, pk, gid):
        eng = load(request, pk, staff=True)
        x = get_object_or_404(GovernanceItem, pk=gid, engagement=eng)
        return R(s.gov_dict(s.save_governance_item(request.user, eng, request.data, x)))

    def delete(self, request, pk, gid):
        eng = load(request, pk, staff=True)
        s.delete_governance_item(request.user, eng, get_object_or_404(GovernanceItem, pk=gid, engagement=eng))
        return R(status=204)


class Roadmap(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.roadmap(eng))


class Checkpoints(APIView):
    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.checkpoint_dict(s.save_checkpoint(request.user, eng, request.data)), status=201)


class CheckpointOne(APIView):
    def patch(self, request, pk, cid):
        eng = load(request, pk, staff=True)
        c = get_object_or_404(Checkpoint, pk=cid, engagement=eng)
        return R(s.checkpoint_dict(s.save_checkpoint(request.user, eng, request.data, c)))

    def delete(self, request, pk, cid):
        eng = load(request, pk, staff=True)
        s.delete_checkpoint(request.user, eng, get_object_or_404(Checkpoint, pk=cid, engagement=eng))
        return R(status=204)


class RoadmapMeasures(APIView):
    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.measure_dict(s.save_measure(request.user, eng, request.data)), status=201)


class RoadmapMeasureOne(APIView):
    def patch(self, request, pk, mid):
        eng = load(request, pk, staff=True)
        m = get_object_or_404(RoadmapMeasure, pk=mid, engagement=eng)
        return R(s.measure_dict(s.save_measure(request.user, eng, request.data, m)))

    def delete(self, request, pk, mid):
        eng = load(request, pk, staff=True)
        s.delete_measure(request.user, eng, get_object_or_404(RoadmapMeasure, pk=mid, engagement=eng))
        return R(status=204)


class Compliance(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        cfg = site_config(eng.methodology)
        return R({"tracker": s.compliance_tracker(eng), "barrier_options": cfg["barriers"],
                  "authorisation_states": [{"code": c, "label": n} for c, n in ProgrammeSite.AUTH]})


class SiteHistory(APIView):
    def get(self, request, pk, sid):
        eng = load(request, pk, staff=True)
        return R({"events": s.site_history(eng, get_object_or_404(ProgrammeSite, pk=sid, engagement=eng))})


class Spend(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R({"lines": [s.line_dict(x) for x in eng.spend_lines.all()], "summary": s.spend_summary(eng), "bases": s.spend_bases(eng),
                  "phases": [{"code": c, "label": n} for c, n in SpendLine.Phase.choices],
                  "currencies": [{"code": c, "label": n} for c, n in SpendLine.CURRENCIES]})


class SpendLines(APIView):
    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.line_dict(s.save_spend_line(request.user, eng, request.data)), status=201)


class SpendLineOne(APIView):
    def patch(self, request, pk, lid):
        eng = load(request, pk, staff=True)
        x = get_object_or_404(SpendLine, pk=lid, engagement=eng)
        return R(s.line_dict(s.save_spend_line(request.user, eng, request.data, x)))

    def delete(self, request, pk, lid):
        eng = load(request, pk, staff=True)
        s.delete_spend_line(request.user, eng, get_object_or_404(SpendLine, pk=lid, engagement=eng))
        return R(status=204)


class SpendBases(APIView):
    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.basis_dict(s.save_unit_basis(request.user, eng, request.data)), status=201)


class SpendBasisOne(APIView):
    def patch(self, request, pk, bid):
        eng = load(request, pk, staff=True)
        b = get_object_or_404(UnitBasis, pk=bid, engagement=eng)
        return R(s.basis_dict(s.save_unit_basis(request.user, eng, request.data, b)))

    def delete(self, request, pk, bid):
        eng = load(request, pk, staff=True)
        s.delete_unit_basis(request.user, eng, get_object_or_404(UnitBasis, pk=bid, engagement=eng))
        return R(status=204)


class Market(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R({"map": s.market_map(eng), "model": s.model_dict(MarketModel.objects.filter(engagement=eng).first()),
                  "buyers": [s.buyer_dict(b) for b in eng.buyers.all()], "supply": [s.supply_dict(a) for a in eng.supply_areas.all()],
                  "kinds": [{"code": c, "label": n} for c, n in Buyer.KINDS]})

    def put(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.model_dict(s.save_market_model(request.user, eng, request.data)))


class HubSites(APIView):
    """An enterprise's own site or sites, the starting points for its market and economics."""

    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R({"sites": [s.hub_site_dict(x) for x in eng.sites.all()]})

    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.hub_site_dict(s.save_hub_site(request.user, eng, request.data)), status=201)


class HubSiteOne(APIView):
    def patch(self, request, pk, sid):
        eng = load(request, pk, staff=True)
        return R(s.hub_site_dict(s.save_hub_site(request.user, eng, request.data, get_object_or_404(Site, pk=sid, engagement=eng))))

    def delete(self, request, pk, sid):
        eng = load(request, pk, staff=True)
        s.delete_hub_site(request.user, eng, get_object_or_404(Site, pk=sid, engagement=eng))
        return R(status=204)


class Buyers(APIView):
    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.buyer_dict(s.save_buyer(request.user, eng, request.data)), status=201)


class BuyerOne(APIView):
    def patch(self, request, pk, bid):
        eng = load(request, pk, staff=True)
        b = get_object_or_404(Buyer, pk=bid, engagement=eng)
        return R(s.buyer_dict(s.save_buyer(request.user, eng, request.data, b)))

    def delete(self, request, pk, bid):
        eng = load(request, pk, staff=True)
        s.delete_buyer(request.user, eng, get_object_or_404(Buyer, pk=bid, engagement=eng))
        return R(status=204)


class SupplyAreas(APIView):
    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(s.supply_dict(s.save_supply_area(request.user, eng, request.data)), status=201)


class SupplyAreaOne(APIView):
    def patch(self, request, pk, aid):
        eng = load(request, pk, staff=True)
        a = get_object_or_404(SupplyArea, pk=aid, engagement=eng)
        return R(s.supply_dict(s.save_supply_area(request.user, eng, request.data, a)))

    def delete(self, request, pk, aid):
        eng = load(request, pk, staff=True)
        s.delete_supply_area(request.user, eng, get_object_or_404(SupplyArea, pk=aid, engagement=eng))
        return R(status=204)


class Qualitative(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R({"pack": qual.qual_pack(eng), "kinds": [{"code": c, "label": n} for c, n in QualSource.KINDS],
                  "verdict_options": [{"code": c, "label": n} for c, n in Triangulation.VERDICTS]})

    def put(self, request, pk):
        eng = load(request, pk, staff=True)
        return R({"robust_share": str(qual.save_settings(request.user, eng, request.data).robust_share)})


def _crud(model, save, delete, dictf, name):
    """Create / patch / delete views for one qualitative record kind, always scoped to the engagement in the URL."""
    class Many(APIView):
        def post(self, request, pk):
            eng = load(request, pk, staff=True)
            return R(dictf(save(request.user, eng, request.data)), status=201)

    class One(APIView):
        def patch(self, request, pk, rid):
            eng = load(request, pk, staff=True)
            return R(dictf(save(request.user, eng, request.data, get_object_or_404(model, pk=rid, engagement=eng))))

        def delete(self, request, pk, rid):
            eng = load(request, pk, staff=True)
            delete(request.user, eng, get_object_or_404(model, pk=rid, engagement=eng))
            return R(status=204)

    Many.__name__, One.__name__ = f"{name}Many", f"{name}One"
    return Many, One


def _theme_dict(t):
    return {"id": t.pk, "code": t.code, "title": t.title, "description": t.description, "sources": t.sources}


QualSources, QualSourceOne = _crud(QualSource, qual.save_source, qual.delete_source, qual.source_dict, "QualSource")
QualThemes, QualThemeOne = _crud(QualTheme, qual.save_theme, qual.delete_theme, _theme_dict, "QualTheme")
Triangulations, TriangulationOne = _crud(Triangulation, qual.save_triangulation, qual.delete_triangulation, qual.triangulation_dict, "Triangulation")
Contradictions, ContradictionOne = _crud(Contradiction, qual.save_contradiction, qual.delete_contradiction, qual.contradiction_dict, "Contradiction")


class QualQuotes(APIView):
    def post(self, request, pk, rid):
        eng = load(request, pk, staff=True)
        return R(qual.quote_dict(qual.save_quote(request.user, eng, get_object_or_404(QualTheme, pk=rid, engagement=eng), request.data)), status=201)


class QualQuoteOne(APIView):
    def delete(self, request, pk, rid, qid):
        eng = load(request, pk, staff=True)
        qual.delete_quote(request.user, eng, get_object_or_404(QualQuote, pk=qid, theme__pk=rid, theme__engagement=eng))
        return R(status=204)


class SectionReadiness(APIView):
    def get(self, request, pk):
        from .readiness import readiness

        return R(readiness(load(request, pk, staff=True)))
