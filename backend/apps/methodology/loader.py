import json
from decimal import Decimal
from pathlib import Path

from django.db import transaction

from .models import (
    ClassificationBand,
    Dimension,
    Domain,
    Gate,
    Indicator,
    LegalRegisterEntry,
    MethodologyVersion,
    Segment,
    SizeThreshold,
)

SEED = Path(__file__).parent / "seed" / "methodology_v2_0.json"
PROGRAMME_SEED = Path(__file__).parent / "seed" / "methodology_programme_v1_0.json"
FTE_LIMITS = {"micro": 10, "small": 50, "medium": 250}  # spec Exhibit 2


@transaction.atomic
def load_methodology(path=SEED, replace=False):
    """Load a methodology version from a JSON file. Refuses to overwrite unless replace=True."""
    data = json.loads(Path(path).read_text())
    existing = MethodologyVersion.objects.filter(code=data["version"])
    if existing.exists():
        if not replace:
            raise ValueError(f"Methodology {data['version']} is already loaded (use replace=True)")
        existing.delete()

    v = MethodologyVersion.objects.create(
        code=data["version"], status=data["status"], notes=data.get("notes", ""),
        programme_config=data.get("programme_config", {})
    )
    dims = {
        d["code"]: Dimension.objects.create(version=v, code=d["code"], name=d["name"], weight=Decimal(d["weight"]))
        for d in data["dimensions"]
    }
    generic = data["generic_anchors"]
    fri = set(data["fri"])
    overrides = data.get("anchor_overrides", {})

    for d in data["domains"]:
        domain = Domain.objects.create(version=v, code=d["code"], name=d["name"])
        for dim_code, title in d["cells"].items():
            code = f"{d['code']}-{dim_code}"
            extra = overrides.get(code, {})
            anchors = generic
            if "anchors" in extra:
                anchors = [
                    {"score": g["score"], "label": g["label"], "description": text}
                    for g, text in zip(generic, extra["anchors"])
                ]
            Indicator.objects.create(
                version=v,
                domain=domain,
                dimension=dims[dim_code],
                code=code,
                title=title,
                question=extra.get("question", ""),
                weight=dims[dim_code].weight,  # spec 6.1: default indicator weight = dimension weight
                critical=dim_code in d.get("critical", []),
                rapid_screen=dim_code in ("G", "E"),  # spec 4.1: Governance and Execution per domain
                fri_member=code in fri,
                anchors=anchors,
                evidence_checklist=extra.get("evidence", []),
            )

    for b in data["bands"]:
        ClassificationBand.objects.create(version=v, lower=Decimal(b["lower"]), **{k: b[k] for k in ("name", "horizon", "meaning")})
    for g in data["gates"]:
        Gate.objects.create(version=v, **g)
    for s in data["segments"]:
        Segment.objects.create(version=v, **s)
    for row in data["size_thresholds"]:
        for size_class, fte in FTE_LIMITS.items():
            SizeThreshold.objects.create(
                version=v,
                sector=row["sector"],
                size_class=size_class,
                max_fte=fte,
                max_turnover_zar=Decimal(row[size_class]) * 1_000_000,
            )
    for e in data["legal_register"]:
        LegalRegisterEntry.objects.create(version=v, **e)
    from .seeding import ensure_all

    ensure_all(v)  # questionnaire, lookups, KPI dictionary and the default-version flag
    return v
