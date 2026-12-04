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
    for v in ([version] if version else MethodologyVersion.objects.all()):
        seed_questions(v)
        seed_domain_names(v)
    if not MethodologyVersion.objects.filter(is_default=True).exists():
        latest = MethodologyVersion.objects.order_by("-id").first()
        if latest:
            MethodologyVersion.objects.filter(pk=latest.pk).update(is_default=True)


def default_version():
    return MethodologyVersion.objects.filter(is_default=True).first() or MethodologyVersion.objects.order_by("-id").first()
