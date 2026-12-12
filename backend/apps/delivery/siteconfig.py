"""Which authorisations a programme site can hold and which barriers it can face. Set per Programme Edition methodology
version (Settings), so a programme in another sector can use its own lists; these defaults apply when none are set."""
import re

from rest_framework.exceptions import ValidationError

DEFAULT_AUTHORISATIONS = [("saps", "SAPS second-hand goods"), ("municipal", "Municipal"), ("waste", "Waste")]
DEFAULT_BARRIERS = [("permits", "Authorisation or permit outstanding"), ("host_agreement", "No signed host-site agreement"),
                    ("equipment", "Equipment missing or broken"), ("power_water", "No reliable power or water"),
                    ("security", "Site security"), ("offtake", "No buyer or offtake route"),
                    ("transport", "Transport or distance to buyer"), ("skills", "Operator skills or supervision gap")]
CODE = re.compile(r"[a-z][a-z0-9_]{0,23}")
LIMIT = 20


def site_config(version):
    cfg = (version.programme_config or {}) if version is not None else {}
    return {
        "authorisations": cfg.get("authorisations") or [{"code": c, "label": n} for c, n in DEFAULT_AUTHORISATIONS],
        "barriers": cfg.get("barriers") or [{"code": c, "label": n} for c, n in DEFAULT_BARRIERS],
    }


def _items(raw, name):
    if not isinstance(raw, list) or not raw or len(raw) > LIMIT:
        raise ValidationError({name: f"Give between 1 and {LIMIT} items."})
    out, seen = [], set()
    for x in raw:
        code, label = (x.get("code"), x.get("label")) if isinstance(x, dict) else (None, None)
        if not isinstance(code, str) or not CODE.fullmatch(code):
            raise ValidationError({name: "Each code is lower-case letters, digits or underscores, starting with a letter."})
        if not isinstance(label, str) or not label.strip() or len(label) > 120:
            raise ValidationError({name: "Each item needs a label of up to 120 characters."})
        if code in seen:
            raise ValidationError({name: f"The code {code} is used twice."})
        seen.add(code)
        out.append({"code": code, "label": label.strip()})
    return out


def clean_config(version, data):
    """Validate an edit. A code that sites in existing assessments still use cannot be removed."""
    if not isinstance(data, dict):
        raise ValidationError({"programme_config": "Send an object with authorisations and barriers."})
    current = site_config(version)
    new = {k: _items(data[k], k) if k in data else current[k] for k in ("authorisations", "barriers")}
    from .models import ProgrammeSite

    sites = ProgrammeSite.objects.filter(engagement__methodology=version)
    gone_a = {x["code"] for x in current["authorisations"]} - {x["code"] for x in new["authorisations"]}
    gone_b = {x["code"] for x in current["barriers"]} - {x["code"] for x in new["barriers"]}
    for s in sites:
        used = {c for c in gone_a if (s.authorisations.get(c) or {}).get("status", "not_started") != "not_started"}
        used |= {c for c in gone_b if c in s.barriers}
        if used:
            raise ValidationError({"programme_config": f"Sites in existing assessments still use: {', '.join(sorted(used))}. Close or edit those first."})
    return new
