"""Risk assessment layer. Pure Python, no Django, no I/O.

The maturity engine (calc.py) answers "how mature is each practice?". This module answers the questions an
owner or funder actually asks: what is the problem, how serious is it, how far is it from where it should be,
and what must be done about it. It never changes a score or a classification; it only reads them.

    Likelihood (1-5)  how likely the control or capability is to fail, from the maturity score
                      (lower maturity = higher likelihood). Score 0 -> 5 ... score 4-5 -> 1.
    Impact (1-5)      how much it would hurt if it failed, from the methodology: critical indicators
                      (licence, safety, cash control) are 5, funding-readiness members are at least 4,
                      otherwise it follows the indicator weight.
    Risk score        Likelihood x Impact (1-25), then banded Low / Medium / High / Critical.

A missing score is "Not assessed", never Low: unknown exposure is reported as unknown. Grade C/D evidence
lowers confidence in the rating and says so. All thresholds are provisional methodology values (like the
weights and bands) and are constants here so one place changes them."""

from dataclasses import dataclass
from decimal import Decimal

LIKELIHOOD = {0: 5, 1: 4, 2: 3, 3: 2, 4: 1, 5: 1}
LEVELS = ["Low", "Medium", "High", "Critical"]  # ascending; "Not assessed" sits outside the scale
LEVEL_FLOOR = [(17, "Critical"), (12, "High"), (7, "Medium"), (1, "Low")]
# Time to act, by risk level. Matches the horizons of the maturity bands so the two views read together.
TIMEFRAME = {"Critical": "Immediate - 30 days", "High": "30 - 90 days", "Medium": "3 - 6 months",
             "Low": "Monitor; review at re-assessment", "Not assessed": "Assess first"}
MEANING = {
    "Critical": "Could stop the business, break the law or hurt people; act now.",
    "High": "A serious weakness that is likely to cause losses or block funding; fix within a quarter.",
    "Medium": "A real weakness, not urgent; schedule it into the development plan.",
    "Low": "Under control; keep it that way and review at the next assessment.",
    "Not assessed": "No usable score yet, so the risk is unknown. This is not the same as low risk.",
}
DEFAULT_REQUIRED = 2        # minimum acceptable maturity when no target was set
DEFAULT_REQUIRED_KEY = 3    # ... for critical and funding-readiness indicators
OK_GRADES = {"A", "B"}
EVIDENCE_MAX_AGE_DAYS = 365  # evidence older than this no longer counts as current support for a score


@dataclass(frozen=True)
class RiskInput:
    code: str
    domain: str
    dimension: str
    weight: Decimal
    critical: bool = False
    fri: bool = False
    score: int | None = None
    grade: str | None = None
    target: int | None = None
    na: bool = False
    red_flag: bool = False
    stale: bool = False  # every piece of linked evidence is older than EVIDENCE_MAX_AGE_DAYS


def impact_of(weight, critical=False, fri=False, red_flag=False):
    if critical or red_flag:
        return 5
    base = 4 if Decimal(weight) >= 20 else 3 if Decimal(weight) >= 15 else 2
    return max(base, 4) if fri else base


def level_of(score):
    for floor, name in LEVEL_FLOOR:
        if score >= floor:
            return name
    return "Low"


def required_level(i):
    """The maturity the indicator should reach: the engagement's target, else a stated default."""
    if i.target is not None:
        return i.target, "target"
    return (DEFAULT_REQUIRED_KEY if (i.critical or i.fri) else DEFAULT_REQUIRED), "default"


def rate(i):
    """Risk rating for one indicator. Returns a plain dict (JSON-ready except Decimals handled by caller)."""
    req, req_source = required_level(i)
    out = {"code": i.code, "domain": i.domain, "dimension": i.dimension, "critical": i.critical,
           "required": req, "required_source": req_source, "score": i.score, "grade": i.grade or "",
           "target": i.target, "stale_evidence": bool(i.stale and not i.na)}
    if i.na:
        return {**out, "level": "N/A", "likelihood": None, "impact": None, "risk": None, "gap": None,
                "confidence": None, "override": None, "target_likelihood": None, "target_risk": None, "target_level": None}
    scored = i.score is not None and i.grade != "D"
    if not scored:
        return {**out, "level": "Not assessed", "likelihood": None, "impact": impact_of(i.weight, i.critical, i.fri, i.red_flag),
                "risk": None, "gap": None, "confidence": "none", "override": None,
                "target_likelihood": None, "target_risk": None, "target_level": None,
                "score": None if i.grade == "D" else i.score}
    lik = LIKELIHOOD[i.score]
    imp = impact_of(i.weight, i.critical, i.fri, i.red_flag)
    risk = lik * imp
    level = level_of(risk)
    override = None
    if i.red_flag and level != "Critical":
        level, override = "Critical", "Red flag raised by the assessor"
    confidence = "high" if i.grade in OK_GRADES else "low"
    # Where the risk lands once the corrective actions bring the practice up to the required maturity.
    # A red flag stays Critical until the assessor clears it, so it never improves on paper.
    t_lik = LIKELIHOOD[min(max(LIKELIHOOD), max(i.score, req))] if not i.red_flag else lik
    t_risk = t_lik * imp
    return {**out, "target_likelihood": t_lik, "target_risk": t_risk,
            "target_level": level_of(t_risk) if not i.red_flag else "Critical",
            "level": level, "likelihood": lik, "impact": imp, "risk": risk,
            "gap": max(0, req - i.score), "confidence": confidence, "override": override}


def summarise(rows):
    """Roll indicator ratings up by domain and dimension and across the enterprise.

    A domain takes the level of its worst indicator: a chain is as strong as its weakest link, which is the
    same philosophy as the critical-gap cap in the maturity engine. The count per level shows how widespread
    the problem is, so one bad cell does not hide behind a good average."""
    def blank():
        return {"counts": {n: 0 for n in LEVELS + ["Not assessed", "N/A"]}, "peak": None, "risk_sum": 0, "rated": 0}

    by_dom, by_dim, total = {}, {}, blank()
    for r in rows:
        for bucket in (by_dom.setdefault(r["domain"], blank()), by_dim.setdefault(r["dimension"], blank()), total):
            bucket["counts"][r["level"]] += 1
            if r["risk"] is not None:
                bucket["rated"] += 1
                bucket["risk_sum"] += r["risk"]
                if bucket["peak"] is None or LEVELS.index(r["level"]) > LEVELS.index(bucket["peak"]):
                    bucket["peak"] = r["level"]
    for b in list(by_dom.values()) + list(by_dim.values()) + [total]:
        b["average_risk"] = round(b["risk_sum"] / b["rated"], 1) if b["rated"] else None
        b["level"] = b["peak"] or ("Not assessed" if b["counts"]["Not assessed"] else "N/A")
        del b["peak"], b["risk_sum"]
    return {"domains": by_dom, "dimensions": by_dim, "total": total}


def rank(rows, n=10):
    """Highest risks first: risk score, then bigger gap, then critical indicators, then code for a stable order."""
    live = [r for r in rows if r["risk"] is not None]
    return sorted(live, key=lambda r: (-(r["risk"] + (100 if r["override"] else 0)), -(r["gap"] or 0), not r["critical"], r["code"]))[:n]
