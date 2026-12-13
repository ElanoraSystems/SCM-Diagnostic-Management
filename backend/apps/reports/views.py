import hashlib

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response as R
from rest_framework.views import APIView

from apps.assessments.views import load
from apps.core.models import AuditLog
from apps.core.security import is_staff, require_role

from . import builder, render
from .models import TYPES, Report

TYPE_KEYS = [t for t, _ in TYPES]


def can_see(user, eng, rtype):
    """Client viewers see approved outputs of a published engagement; funders see the funder brief only,
    and the technical annexure only with the owner's consent (10.1)."""
    if is_staff(user):
        return True
    kind = user.organisation.kind
    if kind == "client":
        return True
    if kind == "funder":
        return rtype == "funder" or (rtype == "annexure" and eng.owner_consents_annexures)
    return False


def rdict(r):
    return {"id": r.pk, "type": r.type, "status": r.status, "template_version": r.template_version,
            "snapshot": r.snapshot_id, "created_at": r.created_at, "approved_at": r.approved_at,
            "docx_sha256": r.docx_sha256, "pdf_sha256": r.pdf_sha256, "pptx_sha256": r.pptx_sha256,
            "provisional": not r.snapshot.final, "narrative_edits": r.narrative_edits}


def _store(name, data):
    return default_storage.save(name, ContentFile(data)), hashlib.sha256(data).hexdigest()


class Reports(APIView):
    def get(self, request, pk):
        eng = load(request, pk, funder_ok=True)
        qs = eng.reports.select_related("snapshot")
        if not is_staff(request.user):
            qs = qs.filter(status="approved")
        return R([rdict(r) for r in qs if can_see(request.user, eng, r.type)])

    def post(self, request, pk):
        """Generate (or regenerate) a report from the latest approved snapshot."""
        eng = load(request, pk, staff=True)
        require_role(request.user, "engagement_lead", "assessor", "reviewer")
        rtype = request.data.get("type")
        if rtype not in TYPE_KEYS:
            raise ValidationError({"type": f"Choose one of {TYPE_KEYS}."})
        if eng.purpose == "risk" and rtype in ("funder", "investment"):
            raise ValidationError({"type": "This is a risk and maturity audit with no funding decision, so the funder and investment reports do not apply."})
        snap = eng.snapshots.filter(superseded=False).order_by("-id").first()
        if snap is None:
            raise ValidationError("Reports are generated from an approved snapshot; approve the assessment first.")
        draft = not snap.final or eng.status != "published"
        if rtype == "vcam":
            from apps.delivery.views import plan_dict

            plans = [plan_dict(p) for p in eng.plans.filter(status="approved").prefetch_related("actions", "owner")]
            base = getattr(eng, "baseline", None)
            doc = builder.vcam_pack(snap.data, draft, plans, base.data if base else None)
        elif rtype == "slides":
            from . import slides

            doc = slides.deck(snap.data, draft)
        else:
            doc = builder.BUILDERS[rtype](snap.data, draft)
        r = Report(engagement=eng, snapshot=snap, type=rtype, generated_by=request.user)
        if rtype == "slides":
            r.pptx_path, r.pptx_sha256 = _store(f"{eng.reference}-{rtype}.pptx", doc)
        else:
            docx, pdf = render.to_docx(doc), render.to_pdf(doc)
            r.docx_path, r.docx_sha256 = _store(f"{eng.reference}-{rtype}.docx", docx)
            r.pdf_path, r.pdf_sha256 = _store(f"{eng.reference}-{rtype}.pdf", pdf)
        r.save()
        AuditLog.record(request.user, "report_generated", r, {"type": rtype, "snapshot": snap.pk})
        return R(rdict(r), status=201)


class ReportApprove(APIView):
    def post(self, request, pk, rid):
        eng = load(request, pk, staff=True)
        require_role(request.user, "engagement_lead")
        r = get_object_or_404(Report, pk=rid, engagement=eng)
        if r.snapshot.superseded:
            raise ValidationError("This report was built from a superseded snapshot; regenerate it.")
        r.status, r.approved_by, r.approved_at = "approved", request.user, timezone.now()
        r.save()
        AuditLog.record(request.user, "report_approved", r, {"type": r.type})
        return R(rdict(r))


class ReportEdit(APIView):
    """Narrative edits are stored with the reviewer's identity (14); they never change figures."""

    def post(self, request, pk, rid):
        eng = load(request, pk, staff=True)
        require_role(request.user, "engagement_lead", "reviewer")
        r = get_object_or_404(Report, pk=rid, engagement=eng)
        r.narrative_edits = r.narrative_edits + [{"section": request.data.get("section", ""), "text": request.data.get("text", ""),
                                                  "by": request.user.username, "at": timezone.now().isoformat()}]
        r.status = "draft"
        r.approved_by = r.approved_at = None
        r.save()
        return R(rdict(r))


class ReportDownload(APIView):
    def get(self, request, pk, rid, fmt):
        eng = load(request, pk, funder_ok=True)
        r = get_object_or_404(Report, pk=rid, engagement=eng)
        if not can_see(request.user, eng, r.type):
            raise PermissionDenied()
        if not is_staff(request.user) and r.status != "approved":
            raise PermissionDenied("Only approved reports can be downloaded.")
        if fmt not in ("docx", "pdf", "pptx"):
            raise ValidationError("Format must be docx, pdf or pptx.")
        path = {"docx": r.docx_path, "pdf": r.pdf_path, "pptx": r.pptx_path}[fmt]
        if not path:
            raise ValidationError(f"This report has no {fmt} version.")
        AuditLog.record(request.user, "report_download", r, {"format": fmt})
        return FileResponse(default_storage.open(path), as_attachment=True, filename=f"{eng.reference}-{r.type}.{fmt}")
