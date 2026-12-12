"""Qualitative themes: sources, themes coded from the narrative evidence, quotations, triangulation against the numbers,
and a log of contradictions. Themes are the assessors' coding; the module counts and cross-checks, it does not code."""
import math
from decimal import Decimal

from django.db import transaction

from apps.assessments import services as asvc
from apps.core import validate as cv
from apps.core.models import AuditLog
from apps.core.security import require_role

from .models import Contradiction, QualQuote, QualSettings, QualSource, QualTheme, Triangulation

EDIT = ("assessor", "engagement_lead")
DEFAULT_SHARE = Decimal("0.70")


def _gate(user, eng):
    require_role(user, *EDIT)
    asvc.ensure_editable(eng)


def source_dict(x):
    return {"id": x.pk, "name": x.name, "kind": x.kind, "kind_label": x.get_kind_display(), "dated": x.dated, "entries": x.entries, "note": x.note}


def quote_dict(q):
    return {"id": q.pk, "theme": q.theme_id, "source": q.source_id, "text": q.text, "attributed_to": q.attributed_to}


def triangulation_dict(t):
    return {"id": t.pk, "finding": t.finding, "themes": t.themes, "indicator_codes": t.indicator_codes, "verdict": t.verdict,
            "verdict_label": t.get_verdict_display(), "adds": t.adds}


def contradiction_dict(c):
    return {"id": c.pk, "topic": c.topic, "said": c.said, "said_source": c.said_source, "record": c.record, "record_source": c.record_source,
            "reading": c.reading, "resolved": c.resolved}


def needed(n_sources, share):
    return max(1, math.ceil(float(share) * n_sources)) if n_sources else 0


def qual_pack(eng):
    """Everything the screen and the report need; None when nothing has been recorded."""
    sources = list(eng.qual_sources.all())
    themes = list(eng.qual_themes.prefetch_related("quotes"))
    tri = list(eng.triangulations.all())
    contra = list(eng.contradictions.all())
    if not (sources or themes or tri or contra):
        return None
    st = QualSettings.objects.filter(engagement=eng).first()
    share = st.robust_share if st else DEFAULT_SHARE
    need = needed(len(sources), share)
    sids = {s.pk for s in sources}
    out_themes = []
    for t in themes:
        carried = [i for i in t.sources if i in sids]
        out_themes.append({"id": t.pk, "code": t.code, "title": t.title, "description": t.description, "sources": carried,
                           "carried_by": len(carried), "robust": bool(need) and len(carried) >= need,
                           "quotes": [quote_dict(q) for q in t.quotes.all()]})
    tcode = {t.pk: t.code for t in themes}
    verdicts = {k: sum(1 for x in tri if x.verdict == k) for k, _ in Triangulation.VERDICTS}
    return {"sources": [source_dict(s) for s in sources], "themes": out_themes, "robust_share": float(share), "robust_needed": need,
            "triangulation": [{**triangulation_dict(x), "theme_codes": [tcode[i] for i in x.themes if i in tcode]} for x in tri],
            "verdicts": verdicts, "contradictions": [contradiction_dict(c) for c in contra],
            "unresolved": sum(1 for c in contra if not c.resolved),
            "robust": sum(1 for t in out_themes if t["robust"]),
            "kinds": [{"code": c, "label": n} for c, n in QualSource.KINDS],
            "verdict_options": [{"code": c, "label": n} for c, n in Triangulation.VERDICTS]}


def next_theme_code(eng):
    nums = [int(t.code[1:]) for t in eng.qual_themes.all() if t.code[1:].isdigit()]
    return f"T{max(nums, default=0) + 1}"


def _ids(value, model, eng, field):
    if value is None:
        return []
    if not isinstance(value, list) or any(isinstance(i, bool) or not isinstance(i, int) for i in value):
        cv.fail(field, "Send a list of ids.")
    ok = set(model.objects.filter(engagement=eng, pk__in=value).values_list("pk", flat=True))
    if set(value) - ok:
        cv.fail(field, "Use items that belong to this assessment.")
    return sorted(set(value))


@transaction.atomic
def save_source(user, eng, data, x=None):
    _gate(user, eng)
    x = x or QualSource(engagement=eng, order=eng.qual_sources.count())
    if x.pk is None or "name" in data:
        x.name = cv.text(data.get("name"), "name", 200, required=True)
    if x.pk is None or "kind" in data:
        x.kind = cv.choice(data.get("kind", "report"), "kind", [c for c, _ in QualSource.KINDS])
    for f, n in (("dated", 40), ("note", 300)):
        if f in data:
            setattr(x, f, cv.text(data[f], f, n))
    if "entries" in data:
        x.entries = cv.integer(data["entries"], "entries", 0, 1_000_000)
    x.save()
    AuditLog.record(user, "qual_source", x, {"name": x.name})
    return x


@transaction.atomic
def delete_source(user, eng, x):
    _gate(user, eng)
    for t in eng.qual_themes.all():
        if x.pk in t.sources:
            t.sources = [i for i in t.sources if i != x.pk]
            t.save(update_fields=["sources"])
    AuditLog.record(user, "qual_source_delete", x, {"name": x.name})
    x.delete()


@transaction.atomic
def save_theme(user, eng, data, t=None):
    _gate(user, eng)
    t = t or QualTheme(engagement=eng, code=next_theme_code(eng), order=eng.qual_themes.count())
    if t.pk is None or "title" in data:
        t.title = cv.text(data.get("title"), "title", 200, required=True)
    if "description" in data:
        t.description = cv.text(data["description"], "description", 4000)
    if "sources" in data:
        t.sources = _ids(data["sources"], QualSource, eng, "sources")
    t.save()
    AuditLog.record(user, "qual_theme", t, {"code": t.code, "title": t.title})
    return t


@transaction.atomic
def delete_theme(user, eng, t):
    _gate(user, eng)
    for x in eng.triangulations.all():
        if t.pk in x.themes:
            x.themes = [i for i in x.themes if i != t.pk]
            x.save(update_fields=["themes"])
    AuditLog.record(user, "qual_theme_delete", t, {"code": t.code})
    t.delete()


def save_quote(user, eng, theme, data):
    _gate(user, eng)
    q = QualQuote(theme=theme)
    q.text = cv.text(data.get("text"), "text", 400, required=True)
    q.attributed_to = cv.text(data.get("attributed_to", ""), "attributed_to", 120)
    if data.get("source") not in (None, ""):
        q.source = QualSource.objects.filter(engagement=eng, pk=data["source"]).first()
        if q.source is None:
            cv.fail("source", "Use a source from this assessment.")
    q.save()
    AuditLog.record(user, "qual_quote", q, {"theme": theme.code})
    return q


def delete_quote(user, eng, q):
    _gate(user, eng)
    AuditLog.record(user, "qual_quote_delete", q, {"theme": q.theme.code})
    q.delete()


def save_triangulation(user, eng, data, x=None):
    _gate(user, eng)
    x = x or Triangulation(engagement=eng, order=eng.triangulations.count())
    if x.pk is None or "finding" in data:
        x.finding = cv.text(data.get("finding"), "finding", 400, required=True)
    if x.pk is None or "verdict" in data:
        x.verdict = cv.choice(data.get("verdict"), "verdict", [c for c, _ in Triangulation.VERDICTS])
    if "themes" in data:
        x.themes = _ids(data["themes"], QualTheme, eng, "themes")
    if "indicator_codes" in data:
        codes = data["indicator_codes"]
        if not isinstance(codes, list) or any(not isinstance(c, str) for c in codes):
            cv.fail("indicator_codes", "Send a list of indicator codes.")
        known = set(eng.responses.filter(indicator__code__in=codes).values_list("indicator__code", flat=True))
        if set(codes) - known:
            cv.fail("indicator_codes", "Those indicators are not part of this assessment.")
        x.indicator_codes = codes
    if "adds" in data:
        x.adds = cv.text(data["adds"], "adds", 4000)
    x.save()
    AuditLog.record(user, "triangulation", x, {"verdict": x.verdict})
    return x


def delete_triangulation(user, eng, x):
    _gate(user, eng)
    AuditLog.record(user, "triangulation_delete", x, {})
    x.delete()


def save_contradiction(user, eng, data, c=None):
    _gate(user, eng)
    c = c or Contradiction(engagement=eng, order=eng.contradictions.count())
    if c.pk is None or "topic" in data:
        c.topic = cv.text(data.get("topic"), "topic", 200, required=True)
    for f, n, req in (("said", 4000, True), ("record", 4000, True), ("said_source", 200, False), ("record_source", 200, False), ("reading", 4000, False)):
        if c.pk is None or f in data:
            setattr(c, f, cv.text(data.get(f), f, n, required=req))
    if "resolved" in data:
        if not isinstance(data["resolved"], bool):
            cv.fail("resolved", "Send true or false.")
        c.resolved = data["resolved"]
    c.save()
    AuditLog.record(user, "contradiction", c, {"topic": c.topic})
    return c


def delete_contradiction(user, eng, c):
    _gate(user, eng)
    AuditLog.record(user, "contradiction_delete", c, {"topic": c.topic})
    c.delete()


def save_settings(user, eng, data):
    _gate(user, eng)
    st, _ = QualSettings.objects.get_or_create(engagement=eng)
    if "robust_share" in data:
        v = cv.decimal(data["robust_share"], "robust_share", lo=Decimal("0.1"), hi=Decimal("1"))
        if v is None:
            cv.fail("robust_share", "Enter a share between 0.1 and 1.")
        st.robust_share = v.quantize(Decimal("0.01"))
    st.save()
    AuditLog.record(user, "qual_settings", st, {})
    return st
