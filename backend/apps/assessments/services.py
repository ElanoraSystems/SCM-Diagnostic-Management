"""Business rules for engagements: set-up, scoring, calculation, review workflow, quality gates,
snapshot. Views stay thin; everything that must hold is enforced here."""

import re
from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.core import validate as v
from apps.core.models import AuditLog
from apps.core.refs import next_ref
from apps.core.security import check_upload, is_staff, require_role
from apps.engine import calc
from apps.methodology.models import (
    ClassificationBand, Dimension, Domain, Gate, Indicator, KPIDefinition, LegalRegisterEntry, Lookup, MethodologyVersion, Segment,
    SizeThreshold,
)
from apps.methodology.seeding import default_version, ensure_all, programme_version

from .models import (
    Engagement, Evidence, GateResult, Response, ReviewComment, ReviewEvent, Snapshot, Status,
)

EDITABLE = {Status.DRAFT, Status.RETURNED}


def jsonable(obj):
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, dict):
        return {k: jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    return obj


# ---------------------------------------------------------------- visibility
def engagements_for(user):
    """Staff see their tenant; clients and funders see only published engagements they belong to."""
    org = getattr(user, "organisation", None)
    if not user.is_authenticated or org is None:
        return Engagement.objects.none()
    if is_staff(user):
        return Engagement.objects.filter(tenant=org)
    pub = Engagement.objects.filter(status=Status.PUBLISHED)
    if org.kind == "client":
        return pub.filter(client=org)
    if org.kind == "funder":
        return pub.filter(funders=org)
    return Engagement.objects.none()


def editable(eng):
    return eng.status in EDITABLE


def ensure_editable(eng):
    if not editable(eng):
        raise ValidationError(f"Engagement is {eng.status}; reopen it to make changes.")


# ---------------------------------------------------------------- set-up
def derive_size(methodology, sector, fte, turnover):
    """Smallest class whose FTE and turnover limits both hold; provisional when data is missing."""
    rows = list(SizeThreshold.objects.filter(version=methodology, sector__iexact=sector))
    if not rows or fte is None:
        return "", True
    order = {"micro": 0, "small": 1, "medium": 2}
    for r in sorted(rows, key=lambda r: order[r.size_class]):
        if fte <= r.max_fte and (turnover is None or turnover <= r.max_turnover_zar):
            return r.size_class, turnover is None
    return "", True  # above medium: out of scope (2.2); flagged for the engagement lead


@transaction.atomic
def _clean_engagement(methodology, data, partial):
    """Validate and normalise engagement input; used by both create and update so they cannot drift apart."""
    out = {}
    if "name" in data or not partial:
        out["name"] = v.text(data.get("name"), "name", 200, required=True)
    if "tier" in data or not partial:
        out["tier"] = v.choice(v.integer(data.get("tier", 2), "tier", blank_ok=False), "tier", (1, 2, 3))
    if "sector" in data or not partial:
        sectors = sorted(set(SizeThreshold.objects.filter(version=methodology).values_list("sector", flat=True)))
        sector = data.get("sector") or ("Community, Social and Personal Services"
                                         if "Community, Social and Personal Services" in sectors
                                         else (sectors[0] if sectors else ""))
        if not isinstance(sector, str):
            v.fail("sector", "Enter text.")
        if sectors:
            match = {x.lower(): x for x in sectors}.get(sector.lower())
            if match is None:
                v.fail("sector", f"Choose one of the configured sectors: {', '.join(sectors)}.")
            sector = match
        out["sector"] = sector
    if "segments" in data or not partial:
        segs = data.get("segments", [])
        if not isinstance(segs, list) or any(not isinstance(c, str) for c in segs):
            v.fail("segments", "Send a list of segment codes.")
        known = set(Segment.objects.filter(version=methodology).values_list("code", flat=True))
        bad = [c for c in segs if c not in known]
        if bad:
            v.fail("segments", f"Unknown segment(s): {', '.join(bad)}.")
        out["segments"] = segs
    if "fte" in data or not partial:
        out["fte"] = v.integer(data.get("fte"), "fte", 0, 1_000_000)
    for f in ("turnover_zar", "funding_requested_zar"):
        if f in data or not partial:
            out[f] = v.decimal(data.get(f), f)
    for f in ("period_start", "period_end"):
        if f in data or not partial:
            out[f] = v.day(data.get(f), f)
    if "scope" in data or not partial:
        out["scope"] = v.text(data.get("scope", ""), "scope", 5000)
    if any(k in data for k in ("trading_status", "trading_basis", "trading_as_at")):
        status = v.choice(data.get("trading_status") or "", "trading_status", [c for c, _ in Engagement.TRADING])
        basis = data.get("trading_basis") or ("reported" if status else "")
        v.choice(basis, "trading_basis", ["", "reported", "inspected"])
        as_at = v.day(data.get("trading_as_at"), "trading_as_at")
        if basis == "inspected" and not as_at:
            v.fail("trading_as_at", "Say when the inspection took place.")
        if not status:
            basis, as_at = "", None
        out.update(trading_status=status, trading_basis=basis, trading_as_at=as_at)
    if "profile" in data or not partial:
        prof = data.get("profile", {})
        if prof is None:
            prof = {}
        if not isinstance(prof, dict):
            v.fail("profile", "The profile must be an object.")
        out["profile"] = prof
    return out


def _check_period(start, end):
    if start and end and end < start:
        v.fail("period_end", "The period must end on or after the day it starts.")


@transaction.atomic
def create_engagement(user, data):
    require_role(user, "engagement_lead", "assessor")
    from apps.core.models import Organisation

    client = Organisation.objects.filter(pk=v.integer(data.get("client"), "client"), kind="client",
                                         parent=user.organisation).first()
    if client is None:
        raise ValidationError({"client": "Unknown client company."})
    ensure_all()
    programme = data.get("edition") == "programme"
    methodology = programme_version() if programme else default_version()
    if methodology is None:
        raise ValidationError("No methodology version is loaded.")
    c = _clean_engagement(methodology, data, partial=False)
    if programme:
        c["profile"] = {**c["profile"], "edition": "programme"}
    _check_period(c["period_start"], c["period_end"])
    purpose = data.get("purpose") or "funding"
    if purpose not in ("funding", "risk"):
        v.fail("purpose", "Choose funding or risk.")
    ent_ref = v.text(data.get("enterprise_ref"), "enterprise_ref", 30)
    if ent_ref and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", ent_ref):
        v.fail("enterprise_ref", "Use letters, numbers, dots, dashes or underscores.")
    size, prov = derive_size(methodology, c["sector"], c["fte"], c["turnover_zar"])
    ent_ref = ent_ref or next_ref("G" if programme else "E")
    round_no = Engagement.objects.filter(tenant=user.organisation, enterprise_ref=ent_ref).count() + 1
    eng = Engagement.objects.create(
        tenant=user.organisation, client=client, name=c["name"], enterprise_ref=ent_ref,
        reference=f"{ent_ref}-R{round_no}", tier=c["tier"], segments=c["segments"],
        sector=c["sector"], size_class=size, size_provisional=prov, fte=c["fte"],
        turnover_zar=c["turnover_zar"], funding_requested_zar=c["funding_requested_zar"],
        period_start=c["period_start"], period_end=c["period_end"],
        scope=c["scope"], profile=c["profile"], methodology=methodology,
        tracking_enabled=data.get("tracking_enabled") is True, purpose=purpose,
        assessor=user if user.role == "assessor" else None, lead=user if user.role == "engagement_lead" else None,
    )
    sync_engagement(eng)
    AuditLog.record(user, "create", eng, {"reference": eng.reference})
    return eng


def sync_engagement(eng):
    """Give an engagement a response for every active indicator and a result for every active gate of its
    methodology version. Safe to repeat; used on creation and when Settings adds an indicator or gate."""
    have = set(eng.responses.values_list("indicator_id", flat=True))
    Response.objects.bulk_create(Response(engagement=eng, indicator=i) for i in
                                 Indicator.objects.filter(version=eng.methodology, active=True).exclude(pk__in=have))
    have_g = set(eng.gates.values_list("gate_id", flat=True))
    GateResult.objects.bulk_create(GateResult(engagement=eng, gate=g) for g in
                                   Gate.objects.filter(version=eng.methodology, active=True).exclude(pk__in=have_g))


def sync_version_engagements(version):
    for eng in Engagement.objects.filter(methodology=version, status__in=[Status.DRAFT, Status.RETURNED]):
        sync_engagement(eng)


def update_engagement(user, eng, data):
    require_role(user, "engagement_lead", "assessor")
    ensure_editable(eng)
    c = _clean_engagement(eng.methodology, data, partial=True)
    _check_period(c.get("period_start", eng.period_start), c.get("period_end", eng.period_end))
    if "owner_consents_annexures" in data:
        if not isinstance(data["owner_consents_annexures"], bool):
            v.fail("owner_consents_annexures", "Send true or false.")
        c["owner_consents_annexures"] = data["owner_consents_annexures"]
    for f, val in c.items():
        setattr(eng, f, val)
    if "purpose" in data:
        if data["purpose"] not in ("funding", "risk"):
            v.fail("purpose", "Choose funding or risk.")
        eng.purpose = data["purpose"]
    for f in ("assessor", "reviewer", "lead"):
        if f in data:
            from apps.core.models import User

            setattr(eng, f, User.objects.filter(pk=v.integer(data[f], f), organisation=user.organisation).first())
    eng.size_class, eng.size_provisional = derive_size(eng.methodology, eng.sector, eng.fte, eng.turnover_zar)
    eng.save()
    AuditLog.record(user, "update", eng, {k: str(x) for k, x in data.items()})
    return eng


def set_tracking(user, eng, enabled):
    require_role(user, "engagement_lead")
    if not isinstance(enabled, bool):
        raise ValidationError({"enabled": "Send true or false."})
    eng.tracking_enabled = enabled
    eng.save(update_fields=["tracking_enabled"])
    AuditLog.record(user, "tracking_on" if enabled else "tracking_off", eng, {})
    return eng


# ---------------------------------------------------------------- scoring
@transaction.atomic
def save_response(user, eng, code, data):
    require_role(user, "assessor", "engagement_lead")
    ensure_editable(eng)
    resp = get_object_or_404(Response.objects.select_for_update(), engagement=eng, indicator__code=code)
    if "revision" in data and data["revision"] != resp.revision:
        raise ValidationError({"revision": "Someone else changed this response. Reload and review."})
    score = v.integer(data["score"], "score", 0, 5) if "score" in data else resp.score
    grade = data.get("grade", resp.grade)
    if grade not in ("", None, "A", "B", "C", "D"):
        v.fail("grade", "The evidence grade must be A, B, C or D.")
    if "target" in data:
        resp.target = v.integer(data["target"], "target", 0, 5)
    if grade == "D":
        score = None  # insufficient usable evidence: no score (5.3)
    if score is not None and not grade:
        raise ValidationError({"grade": "An evidence grade is required with a score."})
    if "not_applicable" in data and not isinstance(data["not_applicable"], bool):
        v.fail("not_applicable", "Send true or false.")
    if "red_flag" in data and not isinstance(data["red_flag"], bool):
        v.fail("red_flag", "Send true or false.")
    if data.get("not_applicable") and not data.get("na_rationale", resp.na_rationale):
        raise ValidationError({"na_rationale": "N/A needs a rationale."})
    for f, limit in (("rationale", 20000), ("na_rationale", 5000), ("red_flag_note", 5000)):
        if f in data:
            setattr(resp, f, v.text(data[f], f, limit))
    for f in ("not_applicable", "red_flag"):
        if f in data:
            setattr(resp, f, data[f])
    if "not_applicable" in data:
        resp.na_approved_by = None  # any change to N/A needs approval again
    resp.score, resp.grade, resp.assessor = (None if score is None else int(score)), grade or "", user
    resp.revision += 1
    resp.save()
    AuditLog.record(user, "score", resp, {"code": code, "score": resp.score, "grade": resp.grade})
    return resp


PREFILL_SCORE = {"yes": 3, "partly": 2, "no": 1}  # self-report only: never above 3 until evidence supports more


@transaction.atomic
def prefill_from_answers(user, eng):
    """Provisional scores from what participants answered in the questionnaire.

    Yes = 3, Partly = 2, No = 1, all Grade C ("credible interview evidence; provisional only"). An officer's own
    score, a Not applicable mark, a Grade D (no usable evidence) and every Don't know / Doesn't apply answer are left
    alone, so unknown stays unknown and is never turned into low. The officer reviews and changes each one."""
    require_role(user, "assessor", "engagement_lead")
    ensure_editable(eng)
    out = {"scored": 0, "kept": 0, "left_unscored": 0}
    rows = (eng.responses.select_for_update().select_related("indicator")
            .filter(indicator__active=True, participant_answer__isnull=False))
    for r in rows:
        answer = (r.participant_answer or {}).get("answer")
        if r.score is not None or r.not_applicable or r.grade == "D":
            out["kept"] += 1
        elif answer not in PREFILL_SCORE:
            out["left_unscored"] += 1
        else:
            r.score, r.grade, r.assessor = PREFILL_SCORE[answer], "C", user
            if not r.rationale:
                r.rationale = (f"Provisional: scored from the participant's own answer ('{answer}') in the questionnaire. "
                               "Not yet verified against documents or a site visit.")
            r.revision += 1
            r.save()
            out["scored"] += 1
    AuditLog.record(user, "prefill_scores", eng, out)
    return out


def approve_na(user, eng, code):
    require_role(user, "engagement_lead")
    resp = get_object_or_404(Response, engagement=eng, indicator__code=code)
    if not resp.not_applicable:
        raise ValidationError("This indicator is not marked N/A.")
    resp.na_approved_by = user
    resp.score, resp.grade = None, ""
    resp.save()
    AuditLog.record(user, "approve_na", resp, {"code": code})
    return resp


def _lookup_ok(list_key, value):
    """A value must be one of the active entries of its editable list (when the list exists)."""
    codes = set(Lookup.objects.filter(list_key=list_key, active=True).values_list("code", flat=True))
    return not codes or value in codes


def _clean_evidence_meta(meta):
    m = dict(meta)
    for f, n in (("title", 200), ("source", 200), ("location_ref", 200), ("caption", 300)):
        if f in m:
            m[f] = v.text(m[f], f, n)
    m["grade"] = v.choice(m.get("grade") or "C", "grade", ("A", "B", "C", "D"))
    m["evidence_date"] = v.day(m.get("evidence_date"), "evidence_date")
    m["gps_lat"] = v.number(m.get("gps_lat"), "gps_lat", -90, 90)
    m["gps_lon"] = v.number(m.get("gps_lon"), "gps_lon", -180, 180)
    cap = m.get("captured_at")
    if cap in (None, ""):
        m["captured_at"] = None
    else:
        from django.utils.dateparse import parse_datetime

        parsed = parse_datetime(str(cap))
        if parsed is None:
            v.fail("captured_at", "Enter a valid date and time.")
        m["captured_at"] = parsed
    return m


PLATE_TYPES = {".jpg", ".jpeg", ".png"}


def plate_problem(ev):
    """Why this evidence cannot be printed as a photo plate, or None. Reports go to clients and funders, so a plate must be an
    image that was marked open; anything confidential or holding personal data stays in the register."""
    if ev.kind != Evidence.Kind.PHOTO:
        return "Only evidence of type Photo can be a photo plate."
    if not ev.file_path or "." not in ev.file_name or "." + ev.file_name.rsplit(".", 1)[-1].lower() not in PLATE_TYPES:
        return "A photo plate needs a JPEG or PNG image file."
    if ev.access != Evidence.Access.OPEN:
        return "Only photos marked Open can be printed in a report. Photos of people or personal data must not be."
    if ev.scan_status != "clean":
        return "That file did not pass the upload scan."
    if not ev.caption:
        return "Add a caption saying what the photo shows and where."
    return None


def _flag(value, field):
    if isinstance(value, bool):
        return value
    if str(value).lower() in ("true", "on", "1", "yes"):
        return True
    if str(value).lower() in ("false", "off", "0", "no", ""):
        return False
    v.fail(field, "Send true or false.")


def set_plate(user, eng, ev, data):
    """Edit the caption and whether the photo is printed in reports."""
    require_role(user, "assessor", "engagement_lead", "reviewer")
    ensure_editable(eng)
    if "caption" in data:
        ev.caption = v.text(data["caption"], "caption", 300)
    if "plate" in data:
        ev.plate = _flag(data["plate"], "plate")
    if ev.plate:
        why = plate_problem(ev)
        if why:
            v.fail("plate", why)
    ev.save()
    AuditLog.record(user, "photo_plate", ev, {"plate": ev.plate})
    return ev


def photo_plates(eng):
    """Photos to print, as the snapshot keeps them: the file is looked up again when the report is built."""
    out = []
    for e in eng.evidence.filter(plate=True).order_by("evidence_date", "id"):
        if plate_problem(e):
            continue  # access was tightened after the photo was chosen: it drops out rather than being printed
        out.append({"id": e.pk, "title": e.title, "caption": e.caption, "source": e.source, "date": str(e.evidence_date or ""),
                    "location": e.location_ref, "file_path": e.file_path, "sha256": e.sha256})
    return out[:PLATE_LIMIT]


PLATE_LIMIT = 24


def add_evidence(user, eng, meta, upload=None, responses=()):
    require_role(user, "assessor", "engagement_lead", "reviewer")
    if not _lookup_ok("evidence_kind", meta.get("kind", "document")):
        raise ValidationError({"kind": "That evidence type is not in the configured list."})
    if not _lookup_ok("evidence_access", meta.get("access", "confidential")):
        raise ValidationError({"access": "That access level is not in the configured list."})
    meta = _clean_evidence_meta(meta)
    ev = Evidence(tenant=eng.tenant, client=eng.client, engagement=eng, uploaded_by=user,
                  kind=meta.get("kind", "document"), title=meta.get("title") or (upload.name if upload else "Evidence"),
                  source=meta.get("source", ""), evidence_date=meta.get("evidence_date"),
                  location_ref=meta.get("location_ref", ""), grade=meta.get("grade", "C"),
                  access=meta.get("access", "confidential"), gps_lat=meta.get("gps_lat"),
                  gps_lon=meta.get("gps_lon"), captured_at=meta.get("captured_at"),
                  caption=meta.get("caption", ""), plate=_flag(meta.get("plate", False), "plate"))
    if upload is not None:
        check_upload(upload)
        ev.store(upload)
    if ev.plate:
        why = plate_problem(ev)
        if why:
            v.fail("plate", why)
    ev.save()
    ev.responses.set(Response.objects.filter(engagement=eng, indicator__code__in=responses))
    AuditLog.record(user, "evidence", ev, {"sha256": ev.sha256})
    return ev


def set_gate(user, eng, code, data):
    require_role(user, "assessor", "engagement_lead")
    ensure_editable(eng)
    g = get_object_or_404(GateResult, engagement=eng, gate__code=code)
    status = data.get("status", g.status)
    v.choice(status, "status", [c for c, _ in GateResult.State.choices])
    if status == "conditional" and not (data.get("condition_text") or g.condition_text):
        raise ValidationError({"condition_text": "A condition is required for a remediable gate."})
    if "due_date" in data:
        g.due_date = v.day(data["due_date"], "due_date")
    for f, limit in (("condition_text", 5000), ("closure_note", 5000)):
        if f in data:
            setattr(g, f, v.text(data[f], f, limit))
    g.status = status
    if "evidence" in data:
        ids = data["evidence"]
        if not isinstance(ids, list):
            v.fail("evidence", "Send a list of evidence ids.")
        ids = [v.integer(i, "evidence", 1, blank_ok=False) for i in ids]
        g.evidence.set(Evidence.objects.filter(engagement=eng, pk__in=ids))
    g.save()
    AuditLog.record(user, "gate", g, {"code": code, "status": g.status})
    return g


# ---------------------------------------------------------------- calculation
def engine_inputs(eng):
    resps = eng.responses.filter(indicator__active=True).select_related("indicator__domain", "indicator__dimension")
    inds = []
    for r in resps:
        i = r.indicator
        if eng.tier == 1 and not i.rapid_screen:
            continue
        inds.append(calc.Ind(code=i.code, domain=i.domain.code, dimension=i.dimension.code, weight=i.weight,
                             critical=i.critical, score=r.score, grade=r.grade or None, na=r.na_effective,
                             target=r.target, red_flag=r.red_flag))
    return inds


def evidence_is_stale(resp, today=None):
    """True when the response has linked evidence and all of it is older than the allowed age. Evidence with no
    date counts from the day it was uploaded. No evidence at all is a different problem (reported elsewhere)."""
    from apps.engine.risk import EVIDENCE_MAX_AGE_DAYS

    today = today or timezone.localdate()
    dates = [e.evidence_date or timezone.localtime(e.created_at).date() for e in resp.evidence.all()]
    return bool(dates) and (today - max(dates)).days > EVIDENCE_MAX_AGE_DAYS


def compute(eng, live=False):
    """Approved and published engagements report the frozen snapshot, so later changes in Settings can never
    alter a result that has been signed off; everything else is calculated from the current data."""
    if not live and eng.status in (Status.APPROVED, Status.PUBLISHED):
        snap = eng.snapshots.filter(revision=eng.revision, superseded=False).order_by("-id").first()
        if snap is not None:
            return snap.data["calc"]
    bands = [(b.lower, b.name) for b in ClassificationBand.objects.filter(version=eng.methodology)] or calc.DEFAULT_BANDS
    fri_codes = list(Indicator.objects.filter(version=eng.methodology, fri_member=True, active=True).values_list("code", flat=True))
    gates = {g.gate.code: g.status for g in eng.gates.filter(gate__active=True).select_related("gate")}
    inds = engine_inputs(eng)
    if eng.tier == 1:
        out = calc.rapid_screen(inds, bands)
        out["tier"] = 1
        out["gates"] = gates
    else:
        out = calc.calculate(inds, bands=bands, fri_codes=fri_codes, gate_status=gates)
        out["tier"] = eng.tier
    out["methodology"] = eng.methodology.code
    out["computed_at"] = timezone.now().isoformat()
    return jsonable(out)


def progress(eng):
    rows = {}
    for r in eng.responses.filter(indicator__active=True).select_related("indicator__domain").prefetch_related("evidence"):
        d = rows.setdefault(r.indicator.domain.code, {"name": r.indicator.domain.name, "total": 0, "scored": 0,
                                                      "na": 0, "missing_evidence": 0})
        d["total"] += 1
        d["na"] += r.na_effective
        d["scored"] += r.score is not None
        d["missing_evidence"] += r.score is not None and not r.evidence.all()
    return rows


def _programme_score(eng, res):
    try:
        from apps.delivery.services import programme_score

        return programme_score(eng, res)
    except ImportError:  # pragma: no cover
        return None


def dashboard(eng):
    res = compute(eng)
    heat = {}
    for r in eng.responses.filter(indicator__active=True).select_related("indicator__domain", "indicator__dimension"):
        heat.setdefault(r.indicator.domain.code, {})[r.indicator.dimension.code] = {
            "code": r.indicator.code, "score": r.score, "grade": r.grade, "critical": r.indicator.critical,
            "target": r.target, "na": r.na_effective,
            "gap": None if r.score is None or r.target is None else max(0, r.target - r.score)}
    out = {"calc": res, "heatmap": heat, "programme_score": _programme_score(eng, res), "progress": progress(eng),
           "domain_names": {d.code: d.participant_name or d.name for d in Domain.objects.filter(version=eng.methodology)},
           "dimension_names": {d.code: d.name for d in Dimension.objects.filter(version=eng.methodology)}}
    try:
        from apps.delivery.services import priority_distribution

        out["priorities"] = priority_distribution(eng)
        from apps.delivery.services import is_programme, trading_tile

        out["trading"] = None if is_programme(eng) else trading_tile(eng)
    except ImportError:  # pragma: no cover
        out["priorities"] = {}
    return out


# ---------------------------------------------------------------- quality gates (spec 14)
def blockers(eng):
    out = []
    res = compute(eng)
    if res.get("status") != "ok" or res.get("unassessed_critical"):
        out.append(("critical_unassessed", "Critical indicators unassessed: " + (", ".join(res["unassessed_critical"]) if res.get("unassessed_critical") else "all")))
    crit = eng.responses.filter(indicator__critical=True, indicator__active=True, not_applicable=False).prefetch_related("evidence")
    for r in crit:
        if r.score is not None and (r.grade not in ("A", "B") or not r.evidence.exists()):
            out.append(("critical_evidence", f"{r.indicator.code} lacks Grade A/B evidence"))
        elif r.score is not None and evidence_is_stale(r):
            out.append(("critical_stale", f"{r.indicator.code} rests on evidence older than a year; refresh it"))
    bare = [r.indicator.code for r in eng.responses.filter(indicator__active=True, not_applicable=False, score__lte=1, rationale="").select_related("indicator")]
    if bare:
        from apps.core.codes import indicator_sort_key

        bare.sort(key=indicator_sort_key)
        out.append(("rationale_missing", f"{len(bare)} indicator{'s' if len(bare) != 1 else ''} scored 0 or 1 without a rationale: {', '.join(bare[:8])}{' and more' if len(bare) > 8 else ''}. Say why each score is that low."))
    for g in ([] if eng.purpose == "risk" else eng.gates.filter(gate__active=True).select_related("gate").prefetch_related("evidence")):
        if g.status == "pass" and not g.evidence.exists():
            out.append(("gate_no_evidence", f"Gate {g.gate.code} is marked pass without linked evidence"))
    if eng.comments.filter(resolved=False).exists():
        out.append(("open_comments", "Unresolved review comments remain"))
    if LegalRegisterEntry.objects.filter(version=eng.methodology, review_status="unreviewed").exclude(linked="").exists():
        out.append(("legal_register", "Legal-register entries driving a gate or cap have not been reviewed"))
    try:
        from apps.delivery.services import delivery_blockers

        out += delivery_blockers(eng, res)
    except ImportError:  # pragma: no cover
        pass
    return [{"code": c, "message": m} for c, m in out]


# ---------------------------------------------------------------- movement since the previous assessment
def previous_assessment(eng):
    """The assessment to compare against: the last approved earlier round for the same enterprise, else the last
    approved earlier revision of this engagement. Returns (label, engagement, snapshot) or None."""
    if eng.enterprise_ref:
        earlier = (Engagement.objects.filter(tenant=eng.tenant, enterprise_ref=eng.enterprise_ref, created_at__lt=eng.created_at)
                   .exclude(pk=eng.pk).order_by("-created_at"))
        for pe in earlier:
            snap = pe.snapshots.filter(superseded=False).order_by("-id").first()
            if snap is not None:
                return f"Previous round {pe.reference}", pe, snap
    snap = eng.snapshots.filter(revision__lt=eng.revision).order_by("-id").first()
    if snap is not None:
        return f"Earlier revision {snap.revision} of this assessment", eng, snap
    return None


def _num(x):
    return None if x is None else float(x)


def ehi_history(eng, current_ehi):
    """The index at each earlier approved round (oldest first), ending with the live value, for a trend line."""
    points = []
    if eng.enterprise_ref:
        rounds = Engagement.objects.filter(tenant=eng.tenant, enterprise_ref=eng.enterprise_ref, created_at__lt=eng.created_at).exclude(pk=eng.pk).order_by("created_at")
        for pe in rounds:
            snap = pe.snapshots.filter(superseded=False).order_by("-id").first()
            if snap is not None:
                points.append((pe.reference, snap))
    else:
        for snap in eng.snapshots.filter(revision__lt=eng.revision).order_by("revision", "id"):
            points.append((f"Revision {snap.revision}", snap))
    out = [{"label": label, "at": sn.created_at.isoformat(), "ehi": _num(sn.data.get("calc", {}).get("ehi"))} for label, sn in points]
    out.append({"label": "Now", "at": None, "ehi": current_ehi})
    return out


def movement(eng, current_calc=None, current_inds=None):
    """What changed since the previous approved assessment: index, each area, and every indicator whose score or
    grade moved. Never alters a score; it only reads two states."""
    prev = previous_assessment(eng)
    if prev is None:
        return None
    label, pe, snap = prev
    old = snap.data
    cur = current_calc if current_calc is not None else compute(eng)
    if current_inds is None:
        current_inds = {r.indicator.code: r for r in eng.responses.filter(indicator__active=True).select_related("indicator")}
    old_ind = {i["code"]: i for i in old.get("indicators", [])}
    names = {d.code: d.participant_name or d.name for d in Domain.objects.filter(version=eng.methodology)}
    domains = []
    for code in sorted(set(old["calc"].get("domains", {})) | set(cur.get("domains", {}))):
        b = _num((old["calc"].get("domains", {}).get(code) or {}).get("score"))
        n = _num((cur.get("domains", {}).get(code) or {}).get("score"))
        domains.append({"code": code, "name": names.get(code, code), "before": b, "now": n,
                        "delta": None if b is None or n is None else round(n - b, 1)})
    changes = []
    for code, r in current_inds.items():
        o = old_ind.get(code)
        if o is None:
            continue
        now_s, was_s = (None if r.na_effective else r.score), (None if o.get("na") else o.get("score"))
        if now_s != was_s or (r.grade or "") != (o.get("grade") or ""):
            kind = ("newly scored" if was_s is None and now_s is not None else "no longer scored" if now_s is None
                    else "up" if now_s > was_s else "down" if now_s < was_s else "grade changed")
            changes.append({"code": code, "title": r.indicator.title, "before": was_s, "now": now_s,
                            "grade_before": o.get("grade") or "", "grade_now": r.grade or "", "direction": kind,
                            "critical": r.indicator.critical})
    from apps.core.codes import indicator_sort_key

    changes.sort(key=lambda c: indicator_sort_key(c["code"]))
    b, n = _num(old["calc"].get("ehi")), _num(cur.get("ehi"))
    count = lambda k: sum(1 for c in changes if c["direction"] == k)
    return {"baseline": {"label": label, "reference": pe.reference, "revision": snap.revision, "at": snap.created_at.isoformat(),
                         "ehi": b, "headline": old["calc"].get("headline_display") or old["calc"].get("headline")},
            "ehi_before": b, "ehi_now": n, "delta": None if b is None or n is None else round(n - b, 1),
            "headline_now": cur.get("headline_display") or cur.get("headline"),
            "history": ehi_history(eng, n),
            "domains": domains, "changes": changes,
            "summary": {"up": count("up"), "down": count("down"), "newly_scored": count("newly scored"),
                        "no_longer_scored": count("no longer scored"), "grade_changed": count("grade changed")}}


# ---------------------------------------------------------------- snapshot
def build_snapshot_data(eng, final_blockers):
    inds = []
    for r in eng.responses.filter(indicator__active=True).select_related("indicator__domain", "indicator__dimension").prefetch_related("evidence"):
        i = r.indicator
        inds.append({"code": i.code, "title": i.title, "domain": i.domain.code, "domain_name": i.domain.name,
                     "dimension": i.dimension.code, "critical": i.critical, "score": r.score, "grade": r.grade,
                     "rationale": r.rationale, "target": r.target, "na": r.na_effective, "na_rationale": r.na_rationale,
                     "red_flag": r.red_flag, "evidence": [e.pk for e in r.evidence.all()]})
    data = {
        "engagement": {"id": eng.pk, "name": eng.name, "reference": eng.reference, "tier": eng.tier,
                       "client": eng.client.name, "segments": eng.segments, "sector": eng.sector,
                       "size_class": eng.size_class, "size_provisional": eng.size_provisional, "purpose": eng.purpose,
                       "period_start": str(eng.period_start or ""), "period_end": str(eng.period_end or ""),
                       "revision": eng.revision, "scope": eng.scope, "profile": eng.profile},
        "methodology": {"code": eng.methodology.code, "status": eng.methodology.status},
        "legal_register": list(LegalRegisterEntry.objects.filter(version=eng.methodology)
                               .values("instrument", "review_status")),
        "calc": compute(eng, live=True), "indicators": inds,
        "domain_names": {d.code: d.participant_name or d.name for d in Domain.objects.filter(version=eng.methodology)},
        "kpi_names": {k.code: k.name for k in KPIDefinition.objects.all()},
        "gates": [{"code": g.gate.code, "name": g.gate.name, "status": g.status, "condition": g.condition_text,
                   "due": str(g.due_date or ""), "evidence": [e.pk for e in g.evidence.all()]}
                  for g in eng.gates.filter(gate__active=True).select_related("gate").prefetch_related("evidence")],
        "evidence": [{"id": e.pk, "title": e.title, "kind": e.kind, "grade": e.grade, "sha256": e.sha256,
                      "verified": e.verified, "date": str(e.evidence_date or ""), "source": e.source}
                     for e in eng.evidence.all()],
        "plates": photo_plates(eng),
        "history": [{"from": v.from_status, "to": v.to_status, "by": v.by.username if v.by else "",
                     "at": v.at.isoformat(), "comment": v.comment} for v in eng.events.select_related("by")],
        "limitations": [b["message"] for b in final_blockers],
    }
    try:
        data["movement"] = movement(eng, data["calc"])
    except Exception:  # pragma: no cover - a comparison problem must never block approval
        data["movement"] = None
    try:
        from apps.delivery.services import snapshot_extras

        data.update(snapshot_extras(eng))
        from apps.delivery.services import programme_score

        data["programme_score"] = programme_score(eng, data["calc"])
    except ImportError:  # pragma: no cover
        pass
    return jsonable(data)


# ---------------------------------------------------------------- workflow
FLOW = {
    (Status.DRAFT, Status.SUBMITTED): ("assessor", "engagement_lead"),
    (Status.RETURNED, Status.SUBMITTED): ("assessor", "engagement_lead"),
    (Status.SUBMITTED, Status.TECHNICAL_REVIEW): ("reviewer",),
    (Status.TECHNICAL_REVIEW, Status.RETURNED): ("reviewer",),
    (Status.TECHNICAL_REVIEW, Status.APPROVED): ("reviewer",),
    (Status.APPROVED, Status.PUBLISHED): ("engagement_lead",),
}


@transaction.atomic
def transition(user, eng, to, comment="", provisional=False):
    eng = Engagement.objects.select_for_update().get(pk=eng.pk)
    v.choice(to, "to", [c for c, _ in Status.choices])
    if to == "draft":
        return reopen(user, eng, comment)
    key = (Status(eng.status), Status(to))
    if key not in FLOW:
        raise ValidationError(f"Cannot move from {eng.status} to {to}.")
    require_role(user, *FLOW[key])
    if to == Status.SUBMITTED:
        if eng.responses.exclude(score=None).filter(grade="").exists():
            raise ValidationError("Every score needs an evidence grade before submission.")
    if to == Status.TECHNICAL_REVIEW:
        eng.reviewer = user
    if to == Status.APPROVED:
        if eng.assessor_id and eng.assessor_id == user.pk:
            raise PermissionDenied("Self-approval is blocked: the reviewer must differ from the assessor.")
        Snapshot.objects.create(engagement=eng, revision=eng.revision, created_by=user,
                                data=build_snapshot_data(eng, blockers(eng)))
    if to == Status.PUBLISHED:
        found = blockers(eng)
        if found and not provisional:
            raise ValidationError({"blockers": found, "detail": "Final publication is blocked; publish as provisional "
                                                                "or resolve the blockers."})
        snap = eng.snapshots.filter(revision=eng.revision).latest("id")
        snap.final = not found
        snap.save()
    event = ReviewEvent.objects.create(engagement=eng, revision=eng.revision, from_status=eng.status,
                                       to_status=to, by=user, comment=comment)
    eng.status = to
    eng.save(update_fields=["status", "reviewer"])
    AuditLog.record(user, "transition", eng, {"to": to, "event": event.pk})
    return eng


def reopen(user, eng, comment=""):
    """Reopening creates a new revision and invalidates approvals and report approvals (10.1)."""
    require_role(user, "engagement_lead")
    if eng.status not in (Status.APPROVED, Status.PUBLISHED):
        raise ValidationError("Only an approved or published engagement can be reopened.")
    eng.snapshots.update(superseded=True)
    try:
        from apps.reports.models import Report

        Report.objects.filter(engagement=eng).update(approved_by=None, approved_at=None, status="superseded")
    except ImportError:  # pragma: no cover
        pass
    ReviewEvent.objects.create(engagement=eng, revision=eng.revision, from_status=eng.status,
                               to_status=Status.DRAFT, by=user, comment=comment or "Reopened")
    eng.revision += 1
    eng.status = Status.DRAFT
    eng.save(update_fields=["revision", "status"])
    AuditLog.record(user, "reopen", eng, {"revision": eng.revision})
    return eng


def add_comment(user, eng, text, code=""):
    require_role(user, "reviewer", "engagement_lead", "assessor")
    text = v.text(text, "text", 5000, required=True)
    code = v.text(code, "indicator_code", 20)
    return ReviewComment.objects.create(engagement=eng, author=user, text=text, indicator_code=code)


def resolve_comment(user, comment):
    require_role(user, "assessor", "reviewer", "engagement_lead")
    comment.resolved, comment.resolved_by = True, user
    comment.save()
    return comment


DOMAIN_NA_PREFIX = "Domain not applicable: "


@transaction.atomic
def set_domain_na(user, eng, domain_code, reason):
    """Mark every active indicator of one domain Not applicable, with one reason.

    An assessor's mark waits for an engagement lead (same rule as a single indicator); a lead's mark is approved at
    once. The whole domain then leaves the calculation, or if some indicators were already scored they are set aside
    (their score is kept in the record but not used while the exclusion stands)."""
    require_role(user, "assessor", "engagement_lead")
    ensure_editable(eng)
    reason = v.text(reason or "", "reason", 2000).strip()
    if not reason:
        raise ValidationError({"reason": "Say why this domain does not apply."})
    rows = list(Response.objects.select_for_update().filter(
        engagement=eng, indicator__domain__code=domain_code, indicator__active=True).select_related("indicator"))
    if not rows:
        raise ValidationError({"domain": "No active indicators found for that domain."})
    approver = user if user.role == "engagement_lead" else None
    for r in rows:
        r.not_applicable = True
        r.na_rationale = DOMAIN_NA_PREFIX + reason
        r.na_approved_by = approver
        if approver:
            r.score, r.grade = None, ""
        r.revision += 1
        r.save()
    AuditLog.record(user, "domain_na", eng, {"domain": domain_code, "indicators": len(rows), "approved": bool(approver)})
    return {"domain": domain_code, "indicators": len(rows), "approved": bool(approver)}


@transaction.atomic
def approve_domain_na(user, eng, domain_code):
    require_role(user, "engagement_lead")
    ensure_editable(eng)
    rows = list(Response.objects.select_for_update().filter(
        engagement=eng, indicator__domain__code=domain_code, indicator__active=True,
        not_applicable=True, na_rationale__startswith=DOMAIN_NA_PREFIX))
    if not rows:
        raise ValidationError("This domain is not marked not applicable.")
    for r in rows:
        r.na_approved_by, r.score, r.grade = user, None, ""
        r.revision += 1
        r.save()
    AuditLog.record(user, "approve_domain_na", eng, {"domain": domain_code, "indicators": len(rows)})
    return {"domain": domain_code, "indicators": len(rows), "approved": True}


@transaction.atomic
def clear_domain_na(user, eng, domain_code):
    """Put the domain back: only indicators that were excluded by the domain mark are restored."""
    require_role(user, "assessor", "engagement_lead")
    ensure_editable(eng)
    rows = list(Response.objects.select_for_update().filter(
        engagement=eng, indicator__domain__code=domain_code, indicator__active=True,
        not_applicable=True, na_rationale__startswith=DOMAIN_NA_PREFIX))
    if not rows:
        raise ValidationError("This domain is not marked not applicable.")
    for r in rows:
        r.not_applicable, r.na_rationale, r.na_approved_by = False, "", None
        r.revision += 1
        r.save()
    AuditLog.record(user, "clear_domain_na", eng, {"domain": domain_code, "indicators": len(rows)})
    return {"domain": domain_code, "indicators": len(rows), "approved": False}
