from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response as R
from rest_framework.views import APIView

from apps.core.codes import indicator_sort_key
from apps.core.models import AuditLog
from apps.core.security import is_staff, require_role, require_staff
from apps.methodology.models import Dimension, Domain, Gate, Indicator, Question, Segment, SizeThreshold
from apps.methodology.seeding import default_version, ensure_all

from . import services as s
from .models import Engagement, Evidence, GateResult, ReviewComment


def eng_dict(e):
    return {"id": e.pk, "name": e.name, "reference": e.reference, "enterprise_ref": e.enterprise_ref,
            "client": {"id": e.client_id, "name": e.client.name}, "tier": e.tier, "segments": e.segments,
            "sector": e.sector, "size_class": e.size_class, "size_provisional": e.size_provisional,
            "fte": e.fte, "turnover_zar": e.turnover_zar, "funding_requested_zar": e.funding_requested_zar,
            "period_start": e.period_start, "period_end": e.period_end, "scope": e.scope, "profile": e.profile,
            "trading_status": e.trading_status, "trading_basis": e.trading_basis, "trading_as_at": e.trading_as_at,
            "status": e.status, "revision": e.revision, "methodology": e.methodology.code, "edition": "programme" if e.methodology.code.startswith("P") else "enterprise",
            "assessor": e.assessor_id, "reviewer": e.reviewer_id, "lead": e.lead_id,
            "owner_consents_annexures": e.owner_consents_annexures, "tracking_enabled": e.tracking_enabled, "purpose": e.purpose}


def resp_dict(r):
    return {"code": r.indicator.code, "score": r.score, "grade": r.grade, "rationale": r.rationale,
            "target": r.target, "not_applicable": r.not_applicable, "na_rationale": r.na_rationale,
            "na_approved": r.na_approved_by_id is not None, "red_flag": r.red_flag, "red_flag_note": r.red_flag_note,
            "participant_answer": r.participant_answer, "revision": r.revision,
            "evidence": [e.pk for e in r.evidence.all()]}


def ev_dict(e):
    return {"id": e.pk, "kind": e.kind, "title": e.title, "source": e.source, "evidence_date": e.evidence_date,
            "location_ref": e.location_ref, "grade": e.grade, "access": e.access, "file_name": e.file_name,
            "sha256": e.sha256, "size": e.size, "verified": e.verified, "caption": e.caption, "plate": e.plate,
            "plate_problem": s.plate_problem(e) if e.kind == "photo" else None, "gps": [e.gps_lat, e.gps_lon],
            "responses": [r.indicator.code for r in e.responses.select_related("indicator")]}


def gate_dict(g):
    return {"code": g.gate.code, "name": g.gate.name, "test": g.gate.test, "status": g.status,
            "condition_text": g.condition_text, "due_date": g.due_date, "closure_note": g.closure_note,
            "evidence": [e.pk for e in g.evidence.all()]}


def load(request, pk, staff=False, funder_ok=False):
    """Fetch an engagement the user may see. Funders get only what spec 10.1 allows (gate status, FRI, the funder
    brief), so every endpoint refuses them unless it opts in with funder_ok=True."""
    eng = get_object_or_404(s.engagements_for(request.user).select_related("client", "methodology"), pk=pk)
    if staff:
        require_staff(request.user)
    if not funder_ok and request.user.organisation.kind == "funder":
        raise PermissionDenied("Funders can see gate status, the readiness index and the funder brief only.")
    return eng


class Catalogue(APIView):
    """Current methodology for building the assessment screens."""

    def get(self, request):
        """The methodology an engagement is scored against (?engagement=<id>), or the default one for new work."""
        ensure_all()
        if request.query_params.get("engagement"):
            v = load(request, request.query_params["engagement"], funder_ok=True).methodology
        else:
            v = default_version()
        inds = Indicator.objects.filter(version=v, active=True).select_related("domain", "dimension")
        wording = {q.indicator_code: q.text for q in Question.objects.filter(version=v).exclude(indicator_code="")}
        return R({"version": v.code, "status": v.status, "is_default": v.is_default,
                  "domains": [{"code": d.code, "name": d.name, "participant_name": d.participant_name} for d in Domain.objects.filter(version=v)],
                  "dimensions": [{"code": d.code, "name": d.name, "weight": str(d.weight)} for d in Dimension.objects.filter(version=v)],
                  "indicators": [{"code": i.code, "title": i.title, "question": i.question, "domain": i.domain.code,
                                  "domain_name": i.domain.name, "dimension": i.dimension.code, "weight": str(i.weight),
                                  "critical": i.critical, "rapid_screen": i.rapid_screen, "fri_member": i.fri_member,
                                  "anchors": i.anchors, "evidence_checklist": i.evidence_checklist,
                                  "participant_question": wording.get(i.code, "")}
                                 for i in sorted(inds, key=lambda i: indicator_sort_key(i.code))],
                  "gates": [{"code": g.code, "name": g.name, "test": g.test, "typical_evidence": g.typical_evidence}
                            for g in Gate.objects.filter(version=v, active=True)],
                  "segments": [{"code": s.code, "name": s.name} for s in Segment.objects.filter(version=v)],
                  "sectors": sorted(set(SizeThreshold.objects.filter(version=v).values_list("sector", flat=True)))})


class Clients(APIView):
    """The consultancy's client companies, for the new-engagement form."""

    def get(self, request):
        require_staff(request.user)
        from apps.core.models import Organisation

        qs = Organisation.objects.filter(kind="client", parent=request.user.organisation).order_by("name")
        return R([{"id": o.pk, "name": o.name} for o in qs])


class EngagementList(APIView):
    def get(self, request):
        qs = s.engagements_for(request.user).select_related("client", "methodology")
        for f in ("status", "tier", "client"):
            if request.query_params.get(f):
                qs = qs.filter(**{f: request.query_params[f]})
        if request.query_params.get("segment"):
            qs = qs.filter(segments__contains=[request.query_params["segment"]])
        return R([eng_dict(e) for e in qs])

    def post(self, request):
        return R(eng_dict(s.create_engagement(request.user, request.data)), status=201)


class EngagementDetail(APIView):
    def get(self, request, pk):
        return R(eng_dict(load(request, pk, funder_ok=True)))

    def patch(self, request, pk):
        return R(eng_dict(s.update_engagement(request.user, load(request, pk, staff=True), request.data)))


class Tracking(APIView):
    """Turn delivery tracking on or off for one engagement. Allowed at any status: tracking starts after the report."""

    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        return R(eng_dict(s.set_tracking(request.user, eng, request.data.get("enabled"))))


class Responses(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        if s.editable(eng):
            s.sync_engagement(eng)  # picks up indicators added in Settings since the engagement started
        qs = eng.responses.filter(indicator__active=True).select_related("indicator").prefetch_related("evidence")
        return R(sorted((resp_dict(r) for r in qs), key=lambda r: indicator_sort_key(r["code"])))


class ResponseOne(APIView):
    def put(self, request, pk, code):
        eng = load(request, pk, staff=True)
        return R(resp_dict(s.save_response(request.user, eng, code, request.data)))


class PrefillScores(APIView):
    def post(self, request, pk):
        return R(s.prefill_from_answers(request.user, load(request, pk, staff=True)))


class ApproveNA(APIView):
    def post(self, request, pk, code):
        return R(resp_dict(s.approve_na(request.user, load(request, pk, staff=True), code)))


class DomainNA(APIView):
    """POST {reason} marks a whole domain not applicable; DELETE puts it back."""

    def post(self, request, pk, code):
        return R(s.set_domain_na(request.user, load(request, pk, staff=True), code, request.data.get("reason")))

    def delete(self, request, pk, code):
        return R(s.clear_domain_na(request.user, load(request, pk, staff=True), code))


class ApproveDomainNA(APIView):
    def post(self, request, pk, code):
        return R(s.approve_domain_na(request.user, load(request, pk, staff=True), code))


class EvidenceList(APIView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        qs = eng.evidence.prefetch_related("responses__indicator")
        if request.query_params.get("indicator"):
            qs = qs.filter(responses__indicator__code=request.query_params["indicator"])
        return R([ev_dict(e) for e in qs])

    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        meta = {k: v for k, v in request.data.items() if k not in ("file", "responses")}
        codes = request.data.getlist("responses") if hasattr(request.data, "getlist") else request.data.get("responses", [])
        ev = s.add_evidence(request.user, eng, meta, request.FILES.get("file"), codes)
        return R(ev_dict(ev), status=201)


class EvidenceOne(APIView):
    def patch(self, request, pk, eid):
        eng = load(request, pk, staff=True)
        ev = get_object_or_404(Evidence, pk=eid, engagement=eng)
        return R(ev_dict(s.set_plate(request.user, eng, ev, request.data)))


class EvidenceDownload(APIView):
    def get(self, request, pk, eid):
        eng = load(request, pk, staff=True)
        ev = get_object_or_404(Evidence, pk=eid, engagement=eng)
        if not ev.file_path:
            raise Http404
        from django.core.files.storage import default_storage

        AuditLog.record(request.user, "download", ev)
        return FileResponse(default_storage.open(ev.file_path), as_attachment=True, filename=ev.file_name)


class EvidenceVerify(APIView):
    def post(self, request, pk, eid):
        eng = load(request, pk, staff=True)
        require_role(request.user, "reviewer", "engagement_lead")
        ev = get_object_or_404(Evidence, pk=eid, engagement=eng)
        ev.verified, ev.verified_by = True, request.user
        ev.save()
        AuditLog.record(request.user, "verify", ev)
        return R(ev_dict(ev))


class Gates(APIView):
    def get(self, request, pk):
        eng = load(request, pk, funder_ok=True)
        if s.editable(eng):
            s.sync_engagement(eng)  # picks up gates added in Settings since the engagement started
        qs = eng.gates.filter(gate__active=True).select_related("gate").prefetch_related("evidence").order_by("gate__code")
        return R([gate_dict(g) for g in qs])


class GateOne(APIView):
    def put(self, request, pk, code):
        return R(gate_dict(s.set_gate(request.user, load(request, pk, staff=True), code, request.data)))


class Calculate(APIView):
    def get(self, request, pk):
        return R(s.compute(load(request, pk)))

    post = get


class Dashboard(APIView):
    def get(self, request, pk):
        eng = load(request, pk, funder_ok=True)
        data = s.dashboard(eng)
        if request.user.organisation.kind == "funder":  # gate status, FRI and headline only (10.1)
            c = data["calc"]
            return R({"calc": {k: c.get(k) for k in ("headline_display", "fri", "fri_status", "tier")},
                      "gates": [gate_dict(g) for g in eng.gates.filter(gate__active=True).select_related("gate")]})
        return R(data)


class Movement(APIView):
    """What changed since the previous approved assessment (staff only)."""

    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R({"movement": s.jsonable(s.movement(eng))})


class Blockers(APIView):
    def get(self, request, pk):
        return R(s.blockers(load(request, pk, staff=True)))


class Transition(APIView):
    def post(self, request, pk):
        eng = load(request, pk, staff=True)
        eng = s.transition(request.user, eng, request.data.get("to"), request.data.get("comment", ""),
                           bool(request.data.get("provisional")))
        return R(eng_dict(eng))


class Events(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R([{"from": e.from_status, "to": e.to_status, "by": e.by.username if e.by else None,
                   "at": e.at, "comment": e.comment, "revision": e.revision} for e in eng.events.select_related("by")])


class Comments(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R([{"id": c.pk, "code": c.indicator_code, "text": c.text, "resolved": c.resolved,
                   "author": c.author.username if c.author else None, "at": c.at} for c in eng.comments.all()])

    def post(self, request, pk):
        c = s.add_comment(request.user, load(request, pk, staff=True), request.data.get("text"),
                          request.data.get("code", ""))
        return R({"id": c.pk}, status=201)


class CommentResolve(APIView):
    def post(self, request, pk, cid):
        eng = load(request, pk, staff=True)
        s.resolve_comment(request.user, get_object_or_404(ReviewComment, pk=cid, engagement=eng))
        return R(status=204)


class Audit(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        require_role(request.user, "engagement_lead", "reviewer")
        qs = AuditLog.objects.filter(model__startswith="assessments.", object_id__in=[str(eng.pk)])[:200]
        return R([{"user": a.user.username if a.user else None, "action": a.action, "at": a.at,
                   "changes": a.changes} for a in qs.select_related("user")])
