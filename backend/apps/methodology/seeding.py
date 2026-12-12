"""Seed the editable reference data from the shipped defaults: participant questionnaire (edition 1.1),
KPI dictionary and dropdown lists. Every function is idempotent and only fills what is missing, so edits made in
Settings are never overwritten. After seeding, the database is the source of truth."""

from django.db import transaction

from .models import Domain, KPIDefinition, Lookup, MethodologyVersion, Question


def seed_lookups():
    from apps.questionnaire import content

    lists = {
        "evidence_kind": [("document", "Document"), ("observation", "Observation"), ("interview", "Interview"),
                          ("photo", "Photo"), ("record", "System record"), ("import", "Imported")],
        "evidence_access": [("open", "Open"), ("confidential", "Confidential"), ("restricted", "Restricted (personal data)")],
        "beneficiary_role": [("owner", "Owner / manager"), ("prospective_owner", "Prospective owner"), ("worker", "Worker"),
                             ("member", "Co-op member"), ("waste_picker", "Waste picker")],
        "material": list(content.C_MATERIALS),
        "language": [("en", "English"), ("zu", "isiZulu"), ("xh", "isiXhosa"), ("st", "Sesotho"), ("tn", "Setswana"),
                     ("nso", "Sepedi"), ("af", "Afrikaans")],
    }
    for key, items in lists.items():
        if not Lookup.objects.filter(list_key=key).exists():
            Lookup.objects.bulk_create(Lookup(list_key=key, code=c, label=l, order=i) for i, (c, l) in enumerate(items))


def seed_kpis():
    from apps.delivery.rules import KPI_DICTIONARY

    if not KPIDefinition.objects.exists():
        KPIDefinition.objects.bulk_create(
            KPIDefinition(code=k, name=n, unit=u, direction=d, indicators=ind) for k, (n, u, d, ind) in KPI_DICTIONARY.items())


def seed_questions(version):
    from apps.questionnaire import content

    if Question.objects.filter(version=version).exists():
        return
    Question.objects.bulk_create(
        Question(version=version, code=q["id"], part=q["part"], section=q["section"], type=q["type"], text=q["text"],
                 options=[list(o) for o in q["options"]], unit=q.get("unit", ""), optional=bool(q.get("optional")),
                 special=bool(q.get("special")), personal=bool(q.get("personal")), estimate=bool(q.get("estimate")),
                 long=bool(q.get("long")), indicator_code=q.get("indicator", ""), rapid=bool(q.get("rapid")), order=i)
        for i, q in enumerate(content.QUESTIONS))


def seed_domain_names(version):
    from apps.questionnaire import content

    for d in Domain.objects.filter(version=version, participant_name=""):
        if d.code in content.B2:
            d.participant_name = content.B2[d.code][0]
            d.save(update_fields=["participant_name"])


@transaction.atomic
def ensure_all(version=None):
    seed_lookups()
    seed_kpis()
    for v in ([version] if version else MethodologyVersion.objects.exclude(code__startswith=PROGRAMME_PREFIX)):
        if is_programme_version(v):
            continue  # the programme edition has no participant questionnaire
        seed_questions(v)
        seed_domain_names(v)
    enterprise = MethodologyVersion.objects.exclude(code__startswith=PROGRAMME_PREFIX)
    if not enterprise.filter(is_default=True).exists():
        latest = enterprise.order_by("-id").first()
        if latest:
            MethodologyVersion.objects.filter(pk=latest.pk).update(is_default=True)


PROGRAMME_PREFIX = "P"


def is_programme_version(v):
    return bool(v) and v.code.startswith(PROGRAMME_PREFIX)


def programme_version():
    """The Programme Edition methodology; loaded from its seed the first time it is needed. Never the default."""
    from .loader import PROGRAMME_SEED, load_methodology

    v = MethodologyVersion.objects.filter(code__startswith=PROGRAMME_PREFIX).order_by("-id").first()
    if v is None:
        v = load_methodology(PROGRAMME_SEED)
        MethodologyVersion.objects.filter(pk=v.pk).update(is_default=False)
    return v


def default_version():
    qs = MethodologyVersion.objects.exclude(code__startswith=PROGRAMME_PREFIX)
    return qs.filter(is_default=True).first() or qs.order_by("-id").first()
