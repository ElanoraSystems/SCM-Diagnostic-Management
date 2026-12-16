"""Settings API: one validated, audited editor for everything the diagnostic is built from.

Versioned data (dimensions, domains, indicators, bands, gates, size classes, segments, legal register,
questionnaire, action rules) belongs to a methodology version. Only draft or provisional versions can be edited;
an approved version is read-only, and "New version" copies everything so changes never alter past assessments.
Reference data (lookup lists, KPI definitions) is shared by all versions."""

import re
from apps.core import validate as cv
from apps.core.codes import indicator_sort_key
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import AuditLog
from apps.core.security import is_staff, require_role, require_staff

from .models import (
    ClassificationBand, Dimension, Domain, Gate, Indicator, KPIDefinition, LegalRegisterEntry, Lookup,
    MethodologyVersion, Question, Segment, SizeThreshold,
)
from .seeding import default_version, ensure_all

EDITABLE = ("draft", "provisional")
SLUG = re.compile(r"^[A-Za-z0-9_.\-]+$")
LOOKUP_KEYS = {"evidence_kind", "evidence_access", "beneficiary_role", "material", "language"}


class Conflict(APIException):
    status_code = 409
    default_detail = "Conflict"


def _action_template():
    from apps.delivery.models import ActionTemplate

    return ActionTemplate


# name -> spec. fk: field -> model, referenced by its code within the same version.
SPECS = {
    "dimensions": dict(model=Dimension, fields=["code", "name", "weight"]),
    "domains": dict(model=Domain, fields=["code", "name", "participant_name", "official_name"]),
    "indicators": dict(model=Indicator, fk={"domain": Domain, "dimension": Dimension},
                       fields=["code", "title", "question", "weight", "critical", "rapid_screen", "fri_member", "active",
                               "anchors", "evidence_checklist", "overlaps_excluded", "status"]),
    "bands": dict(model=ClassificationBand, fields=["name", "lower", "horizon", "meaning"], order="lower"),
    "gates": dict(model=Gate, fields=["code", "name", "test", "typical_evidence", "active"]),
    "size-classes": dict(model=SizeThreshold, fields=["sector", "size_class", "max_fte", "max_turnover_zar"]),
    "segments": dict(model=Segment, fields=["code", "name", "profile", "emphasis"]),
    "legal-register": dict(model=LegalRegisterEntry, fields=["instrument", "relevance", "linked", "status", "review_status"]),
    "questions": dict(model=Question, fields=["code", "part", "section", "type", "text", "options", "unit", "optional", "special",
                                              "personal", "estimate", "long", "indicator_code", "rapid", "order", "active", "translations"]),
    "action-rules": dict(model=_action_template, version_field="methodology",
                         fields=["code", "indicator_code", "level_min", "level_max", "trigger", "investigate", "action",
                                 "success_kpi", "vcam_stage", "containment", "containment_action", "requires_validated_cause",
                                 "equipment_risk", "market_linkage", "status"]),
    "lookups": dict(model=Lookup, versioned=False, fields=["list_key", "code", "label", "order", "active"], order="list_key"),
    "kpis": dict(model=KPIDefinition, versioned=False, fields=["code", "name", "unit", "direction", "indicators", "active"], order="name"),
}


def _model(spec):
    m = spec["model"]
    return m() if callable(m) and not isinstance(m, type) else m


def _vfield(spec):
    return spec.get("version_field", "version")


def _get_version(request):
    ensure_all()
    pk = request.query_params.get("version") or request.data.get("version") if hasattr(request, "data") else None
    v = MethodologyVersion.objects.filter(pk=pk).first() if pk else default_version()
    if v is None:
        raise ValidationError("No methodology version is loaded.")
    return v


def _need_editable(version):
    if version.status not in EDITABLE:
        raise Conflict(f"Version {version.code} is {version.status} and read-only. Create a new version to make changes.")


def _need_admin(user):
    require_role(user, "methodology_admin")


def serialise(obj, spec):
    out = {"id": obj.pk}
    for f in spec["fields"]:
        v = getattr(obj, f)
        out[f] = str(v) if isinstance(v, Decimal) else v
    for f in spec.get("fk", {}):
        out[f] = getattr(obj, f).code
    return out


def _coerce(model, name, value):
    f = model._meta.get_field(name)
    if isinstance(f, models.BooleanField):
        return bool(value)
    if isinstance(f, models.DecimalField):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            raise ValidationError({name: "Enter a number."})
    if isinstance(f, models.IntegerField):
        try:
            return int(value)
        except (TypeError, ValueError):
            raise ValidationError({name: "Enter a whole number."})
    if isinstance(f, models.JSONField):
        return value
    return "" if value is None else str(value).strip()


def _clean_translations(tr):
    """{"zu": {"text": "...", "options": {"value": "label"}}}. Every piece must be plain text of sensible length, because
    a participant's screen renders it as is; empty languages and empty labels are dropped."""
    import re

    bad = ValidationError({"translations": 'Use {"zu": {"text": "...", "options": {"value": "label"}}}, with text only.'})
    if tr is None:
        return {}
    if not isinstance(tr, dict) or len(tr) > 20:
        raise bad
    out = {}
    for lang, v in tr.items():
        if not (isinstance(lang, str) and re.fullmatch(r"[a-z]{2,8}", lang)) or not isinstance(v, dict) or set(v) - {"text", "options"}:
            raise bad
        text, opts = v.get("text", ""), v.get("options", {})
        if not isinstance(text, str) or len(text) > 2000 or not isinstance(opts, dict) or len(opts) > 50:
            raise bad
        if not all(isinstance(k, str) and len(k) <= 100 and isinstance(x, str) and len(x) <= 300 for k, x in opts.items()):
            raise bad
        opts = {k: x.strip() for k, x in opts.items() if x.strip()}
        if text.strip() or opts:
            out[lang] = {"text": text.strip(), "options": opts}
    return out



def _check(spec_name, obj, version):
    """Rules beyond field types, per resource."""
    if spec_name == "indicators":
        if obj.weight <= 0:
            raise ValidationError({"weight": "Weight must be above zero."})
        a = obj.anchors
        if not (isinstance(a, list) and len(a) == 6 and sorted(x.get("score") for x in a) == [0, 1, 2, 3, 4, 5]
                and all(str(x.get("description", "")).strip() for x in a)):
            raise ValidationError({"anchors": "Give exactly six anchors, for scores 0 to 5, each with a description."})
        if not isinstance(obj.evidence_checklist, list):
            raise ValidationError({"evidence_checklist": "Must be a list."})
    elif spec_name == "dimensions" and obj.weight <= 0:
        raise ValidationError({"weight": "Weight must be above zero."})
    elif spec_name == "bands":
        if not Decimal(0) <= obj.lower < Decimal(100):
            raise ValidationError({"lower": "The lower bound must be from 0 up to (not including) 100."})
    elif spec_name == "size-classes":
        if obj.size_class not in ("micro", "small", "medium"):
            raise ValidationError({"size_class": "Use micro, small or medium."})
        if obj.max_fte < 0 or obj.max_turnover_zar < 0:
            raise ValidationError("Limits cannot be negative.")
    elif spec_name in ("dimensions", "domains", "gates", "segments", "questions", "lookups", "kpis", "action-rules") and not SLUG.match(obj.code or ""):
        raise ValidationError({"code": "Use letters, numbers, dots, dashes and underscores only."})
    if spec_name == "questions":
        if obj.part not in tuple("ABCDEF"):
            raise ValidationError({"part": "Part must be A to F (Part G is officer-only and never served)."})
        if obj.type not in Question.Type.values:
            raise ValidationError({"type": f"Type must be one of {', '.join(Question.Type.values)}."})
        opts = obj.options
        if obj.type in ("choice", "scale", "multi"):
            if not (isinstance(opts, list) and opts and all(isinstance(o, (list, tuple)) and len(o) == 2 and all(str(x).strip() for x in o) for o in opts)):
                raise ValidationError({"options": "Give at least one answer option as [value, label]."})
            if len({o[0] for o in opts}) != len(opts):
                raise ValidationError({"options": "Option values must be unique."})
        if obj.indicator_code and not Indicator.objects.filter(version=version, code=obj.indicator_code).exists():
            raise ValidationError({"indicator_code": "No indicator has that code in this version."})
        if not obj.text:
            raise ValidationError({"text": "The question needs text."})
        obj.translations = _clean_translations(obj.translations)
    elif spec_name == "lookups" and obj.list_key not in LOOKUP_KEYS:
        raise ValidationError({"list_key": f"List must be one of {', '.join(sorted(LOOKUP_KEYS))}."})
    elif spec_name == "kpis":
        if obj.direction not in ("higher", "lower", "zero"):
            raise ValidationError({"direction": "Use higher, lower or zero."})
        if not isinstance(obj.indicators, list):
            raise ValidationError({"indicators": "Must be a list of indicator codes."})
    elif spec_name == "action-rules":
        if obj.vcam_stage not in (2, 3, 4, 5):
            raise ValidationError({"vcam_stage": "Every action needs a VCAM stage from 2 to 5."})
        if not (0 <= obj.level_min <= obj.level_max <= 5):
            raise ValidationError({"level_min": "Levels must satisfy 0 <= from <= to <= 5."})
        if obj.containment and not obj.containment_action.strip():
            raise ValidationError({"containment_action": "A containment rule needs a containment action."})
        if not obj.action.strip():
            raise ValidationError({"action": "The action text is required."})


def _apply(spec_name, spec, obj, data, version, creating):
    model = obj.__class__
    if creating:  # a clear message instead of a database error for anything required that was left out
        for f in spec["fields"]:
            field = model._meta.get_field(f)
            if f not in data and not field.has_default() and not field.blank and not isinstance(field, models.BooleanField):
                if not (spec_name == "indicators" and f in ("code", "weight", "anchors", "title") and f != "title"):
                    raise ValidationError({f: "This field is required."})
    for f in spec["fields"]:
        if f in data:
            setattr(obj, f, _coerce(model, f, data[f]))
    for f, fk_model in spec.get("fk", {}).items():
        if f in data or creating:
            code = str(data.get(f, "")).strip()
            target = fk_model.objects.filter(version=version, code=code).first()
            if target is None:
                raise ValidationError({f: f"Unknown {f}: {code or '(empty)'}."})
            setattr(obj, f, target)
    if spec_name == "indicators":
        if creating:
            obj.code = f"{obj.domain.code}-{obj.dimension.code}"
            if "weight" not in data:
                obj.weight = obj.dimension.weight
            if "anchors" not in data:
                donor = Indicator.objects.filter(version=version).exclude(pk=obj.pk).first()
                obj.anchors = donor.anchors if donor else []
            obj.status = obj.status or "provisional"
    if spec_name == "legal-register":
        if not creating and any(f in data for f in ("instrument", "relevance", "linked", "status")):
            obj.review_status = "unreviewed"  # any change needs a fresh review
            obj.reviewed_by, obj.reviewed_at = None, None
        elif creating:
            obj.review_status = "unreviewed"
    _check(spec_name, obj, version)


def _save(obj):
    try:
        with transaction.atomic():
            skip = [f.name for f in obj._meta.fields
                    if f.name in ("version", "methodology", "domain", "dimension") or isinstance(f, models.JSONField)]
            obj.full_clean(exclude=skip, validate_unique=False, validate_constraints=False)
            obj.save()
    except DjangoValidationError as e:
        raise ValidationError(e.message_dict if hasattr(e, "error_dict") else {"detail": e.messages})
    except IntegrityError:
        raise ValidationError({"code": "An item with that code already exists."})


def _check_bands_after(version):
    if not ClassificationBand.objects.filter(version=version, lower=0).exists():
        raise ValidationError({"lower": "There must always be a band that starts at 0."})


def _resolve(name):
    if name not in SPECS:
        raise ValidationError(f"Unknown settings area: {name}")
    spec = SPECS[name]
    return spec, _model(spec)


class ResourceList(APIView):
    def get(self, request, name):
        require_staff(request.user)
        spec, model = _resolve(name)
        qs = model.objects.all()
        v = None
        if spec.get("versioned", True):
            v = _get_version(request)
            qs = qs.filter(**{_vfield(spec): v})
        if request.query_params.get("q"):
            qs = qs.filter(**{f"{spec['fields'][0]}__icontains": request.query_params["q"]})
        qs = qs.order_by(spec.get("order", "pk"), "pk")
        if spec.get("fk"):
            qs = qs.select_related(*spec["fk"])
        rows = [serialise(o, spec) for o in qs]
        if name == "indicators":
            rows.sort(key=lambda r: indicator_sort_key(r["code"]))
        return Response({"version": v.pk if v else None, "editable": bool(v is None or v.status in EDITABLE),
                         "items": rows})

    def post(self, request, name):
        _need_admin(request.user)
        spec, model = _resolve(name)
        v = None
        obj = model()
        if spec.get("versioned", True):
            v = _get_version(request)
            _need_editable(v)
            setattr(obj, _vfield(spec), v)
        _apply(name, spec, obj, request.data, v, creating=True)
        _save(obj)
        if name == "bands":
            _check_bands_after(v)
        _sync_after(name, v)
        AuditLog.record(request.user, "settings_create", obj, {"area": name})
        return Response(serialise(obj, spec), status=201)


class ResourceOne(APIView):
    def _obj(self, request, name, pk):
        spec, model = _resolve(name)
        obj = get_object_or_404(model.objects.all(), pk=pk)
        v = getattr(obj, _vfield(spec)) if spec.get("versioned", True) else None
        return spec, obj, v

    def patch(self, request, name, pk):
        _need_admin(request.user)
        spec, obj, v = self._obj(request, name, pk)
        if v is not None:
            _need_editable(v)
        old_weight = getattr(obj, "weight", None)
        with transaction.atomic():  # a change that breaks the zero-band rule is rolled back, not half-applied
            _apply(name, spec, obj, request.data, v, creating=False)
            _save(obj)
            if name == "bands":
                _check_bands_after(v)
        if name == "dimensions" and request.data.get("propagate_weight") and old_weight != obj.weight:
            Indicator.objects.filter(version=v, dimension=obj, weight=old_weight).update(weight=obj.weight)
        _sync_after(name, v)
        AuditLog.record(request.user, "settings_update", obj, {"area": name, "fields": sorted(k for k in request.data if k in spec["fields"])})
        return Response(serialise(obj, spec))

    def delete(self, request, name, pk):
        _need_admin(request.user)
        spec, obj, v = self._obj(request, name, pk)
        if v is not None:
            _need_editable(v)
        try:
            with transaction.atomic():
                obj.delete()
                if name == "bands":
                    _check_bands_after(v)  # raises, and so rolls the delete back, if no zero band would remain
        except ProtectedError:
            raise Conflict("This item is used by assessments and cannot be deleted. Switch it off (inactive) instead.")
        AuditLog.record(request.user, "settings_delete", obj, {"area": name})
        return Response(status=204)


def _sync_after(name, version):
    """New indicators and gates reach in-progress engagements; deactivated ones drop out."""
    if name in ("indicators", "gates") and version is not None:
        from apps.assessments.services import sync_version_engagements

        sync_version_engagements(version)


class LegalReview(APIView):
    def post(self, request, pk):
        _need_admin(request.user)
        obj = get_object_or_404(LegalRegisterEntry, pk=pk)
        _need_editable(obj.version)
        obj.review_status, obj.reviewed_by, obj.reviewed_at = "reviewed", request.user, timezone.now()
        obj.save()
        AuditLog.record(request.user, "legal_review", obj)
        return Response(serialise(obj, SPECS["legal-register"]) | {"reviewed_by": request.user.username})


# ---------------------------------------------------------------- versions
def _version_dict(v):
    from apps.assessments.models import Engagement

    return {"id": v.pk, "code": v.code, "status": v.status, "is_default": v.is_default, "notes": v.notes,
            "effective_from": v.effective_from, "editable": v.status in EDITABLE,
            "programme": v.code.startswith("P"), "programme_config": v.programme_config or {},
            "engagements": Engagement.objects.filter(methodology=v).count(),
            "counts": {"indicators": Indicator.objects.filter(version=v).count(),
                       "questions": Question.objects.filter(version=v).count(),
                       "gates": Gate.objects.filter(version=v).count()}}


@transaction.atomic
def clone_version(src, code, user):
    ActionTemplate = _action_template()
    if src.code.startswith("P") != code.startswith("P"):
        raise ValidationError({"code": "A Programme Edition version code starts with P; an enterprise version's must not."})
    v = MethodologyVersion.objects.create(code=code, status="draft", notes=f"Copied from {src.code}",
                                          programme_config=src.programme_config)
    dim_map, dom_map = {}, {}

    def copy(qs, field, **fix):
        for o in qs:
            old = o.pk
            o.pk = None
            setattr(o, field, v)
            for k, val in fix.items():
                setattr(o, k, val(o))
            o.save()
            yield old, o

    dim_map = dict(copy(Dimension.objects.filter(version=src), "version"))
    dom_map = dict(copy(Domain.objects.filter(version=src), "version"))
    for _ in copy(Indicator.objects.filter(version=src).select_related("domain", "dimension"), "version",
                  domain=lambda o: dom_map[o.domain_id], dimension=lambda o: dim_map[o.dimension_id]):
        pass
    for model in (ClassificationBand, Gate, SizeThreshold, Segment, LegalRegisterEntry, Question):
        for _ in copy(model.objects.filter(version=src), "version"):
            pass
    for _ in copy(ActionTemplate.objects.filter(methodology=src), "methodology"):
        pass
    AuditLog.record(user, "settings_new_version", v, {"from": src.code})
    return v


class Versions(APIView):
    def get(self, request):
        require_staff(request.user)
        ensure_all()
        return Response([_version_dict(v) for v in MethodologyVersion.objects.order_by("-id")])

    def post(self, request):
        _need_admin(request.user)
        src = get_object_or_404(MethodologyVersion, pk=request.data.get("from"))
        code = (request.data.get("code") or "").strip()
        if not SLUG.match(code) or MethodologyVersion.objects.filter(code=code).exists():
            raise ValidationError({"code": "Choose a new version code (letters, numbers, dots and dashes), e.g. 2.1.0."})
        return Response(_version_dict(clone_version(src, code, request.user)), status=201)


class VersionOne(APIView):
    def patch(self, request, pk):
        _need_admin(request.user)
        v = get_object_or_404(MethodologyVersion, pk=pk)
        _need_editable(v)
        if "notes" in request.data:
            v.notes = str(request.data["notes"])
        if "effective_from" in request.data:
            v.effective_from = cv.day(request.data["effective_from"], "effective_from")
        if "programme_config" in request.data:
            from apps.delivery.siteconfig import clean_config

            if not v.code.startswith("P"):
                raise ValidationError({"programme_config": "Only a Programme Edition version has site settings."})
            v.programme_config = clean_config(v, request.data["programme_config"])
        v.save()
        return Response(_version_dict(v))

    def post(self, request, pk):
        _need_admin(request.user)
        v = get_object_or_404(MethodologyVersion, pk=pk)
        action = request.data.get("action")
        if action == "set_default":
            MethodologyVersion.objects.update(is_default=False)
            v.is_default = True
            v.save(update_fields=["is_default"])
        elif action == "approve":
            if v.status not in EDITABLE:
                raise ValidationError("Only a draft or provisional version can be approved.")
            v.status, v.effective_from = "approved", v.effective_from or timezone.localdate()
            v.save(update_fields=["status", "effective_from"])
        elif action == "reopen":
            from apps.assessments.models import Engagement

            if Engagement.objects.filter(methodology=v).exists():
                raise Conflict("Engagements already use this version. Create a new version instead.")
            v.status = "draft"
            v.save(update_fields=["status"])
        else:
            raise ValidationError({"action": "Use set_default, approve or reopen."})
        AuditLog.record(request.user, f"settings_version_{action}", v)
        return Response(_version_dict(v))


class Lookups(APIView):
    """Everything the forms need for their dropdowns. Any signed-in user may read it."""

    def get(self, request):
        ensure_all()
        lists = {}
        for row in Lookup.objects.filter(active=True):
            lists.setdefault(row.list_key, []).append({"code": row.code, "label": row.label})
        v = default_version()
        sectors = sorted(set(SizeThreshold.objects.filter(version=v).values_list("sector", flat=True))) if v else []
        segments = list(Segment.objects.filter(version=v).values("code", "name")) if v else []
        kpis = {k.code: {"name": k.name, "unit": k.unit, "direction": k.direction, "indicators": k.indicators}
                for k in KPIDefinition.objects.filter(active=True)}
        return Response({"lists": lists, "sectors": sectors, "segments": segments, "kpis": kpis,
                         "methodology": {"id": v.pk, "code": v.code, "status": v.status} if v else None})
