"""Pure calculation engine (spec section 6). No Django, no I/O: it takes indicator inputs and
configuration and returns results plus a trace. All maths uses Decimal so a score exactly on a
band boundary always lands in the higher band (6.2).

Missing is None, never zero. N/A indicators leave the domain and re-normalise it (6.1)."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

D = Decimal
BOUNDARY = D("0.000000001")  # nine decimal places before comparing with a band edge
OK_GRADES = {"A", "B"}
COVERAGE_MIN = D("0.8")
IPS_WEIGHTS = {  # 6.6
    "strategic": D("0.15"), "stakeholder": D("0.10"), "urgency": D("0.20"), "feasibility": D("0.10"),
    "dependency": D("0.10"), "risk": D("0.20"), "value": D("0.15"),
}
DEFAULT_BANDS = [  # (lower bound, name); half-open, lower inclusive
    (D(0), "Critical"), (D(20), "Vulnerable"), (D(40), "Developing"),
    (D(60), "Established"), (D(80), "Advanced"), (D(90), "Transformational"),
]
FRI_CODES = ["D01-SA", "D01-E", "D02-G", "D03-SA", "D03-G", "D03-E", "D03-I", "D03-V", "D05-E",
             "D05-I", "D07-SA", "D07-V", "D10-G", "D11-G"]


@dataclass(frozen=True)
class Ind:
    code: str
    domain: str
    dimension: str
    weight: Decimal
    critical: bool = False
    score: int | None = None
    grade: str | None = None
    na: bool = False
    target: int | None = None
    red_flag: bool = False

    @property
    def scored(self):
        # Grade D = insufficient usable evidence: no score (5.3).
        return not self.na and self.score is not None and self.grade != "D"


def r1(x):
    """Display rounding: one decimal place, half up. Never used for classification."""
    return None if x is None else D(x).quantize(D("0.1"), rounding=ROUND_HALF_UP)


def classify(value, bands=DEFAULT_BANDS):
    v = D(value).quantize(BOUNDARY, rounding=ROUND_HALF_UP)
    name = bands[0][1]
    for lower, n in sorted(bands):
        if v >= lower:
            name = n
    return name


def band_rank(name, bands=DEFAULT_BANDS):
    return [n for _, n in sorted(bands)].index(name)


def domain_result(inds):
    """6.1: returns None for a domain with no applicable indicators."""
    app = [i for i in inds if not i.na]
    if not app:
        return None
    total = sum(i.weight for i in app)
    sc = [i for i in app if i.scored]
    cov = sum(i.weight for i in sc) / total
    score = None
    if sc:
        score = D(100) * sum(i.weight * i.score for i in sc) / D(5) / sum(i.weight for i in sc)
    return {"score": score, "coverage": cov, "applicable": len(app), "scored": len(sc)}


def calculate(inds, domain_weights=None, bands=DEFAULT_BANDS, fri_codes=FRI_CODES, gate_status=None, _sensitivity=True):
    """Full enterprise calculation. `gate_status` maps gate code -> pass|conditional|fail|pending."""
    trace = []
    by_domain = {}
    for i in inds:
        by_domain.setdefault(i.domain, []).append(i)
    domains = {}
    for d, items in sorted(by_domain.items()):
        res = domain_result(items)
        if res is not None:
            domains[d] = res
            trace.append(f"{d}: score {'not assessed' if res['score'] is None else r1(res['score'])}, coverage {r1(res['coverage'] * 100)}% "
                     f"({res['scored']} of {res['applicable']} indicators scored)")
    if not domains:
        return {"status": "not_assessed", "message": "No applicable indicators: no rating can be produced.",
                "trace": trace}

    W = {d: D((domain_weights or {}).get(d, 1)) for d in domains}
    num = sum(W[d] * r["coverage"] * r["score"] for d, r in domains.items() if r["score"] is not None)
    den = sum(W[d] * r["coverage"] for d, r in domains.items() if r["score"] is not None)
    coverage = sum(W[d] * r["coverage"] for d, r in domains.items()) / sum(W.values())
    ehi = num / den if den else None
    trace.append(f"EHI = sum(domain weight x coverage x score) / sum(domain weight x coverage) = {r1(ehi)}; overall coverage {r1(coverage * 100)}%")

    critical = [i for i in inds if i.critical and not i.na]
    unassessed_critical = [i.code for i in critical if not i.scored]
    open_gaps = sorted(
        i.code for i in critical
        if i.red_flag or (i.scored and i.score <= 1 and i.grade in OK_GRADES)
    )
    applicable = [i for i in inds if not i.na]
    final_eligible = all(i.scored and i.grade in OK_GRADES for i in applicable)

    arithmetic = classify(ehi, bands) if ehi is not None else None
    suppressed = ehi is None or coverage < COVERAGE_MIN or bool(unassessed_critical)
    headline = display = None
    capped = False
    if not suppressed:
        headline = arithmetic
        if open_gaps and band_rank(arithmetic, bands) > band_rank("Vulnerable", bands):
            headline, capped = "Vulnerable", True  # 6.3: cap, EHI itself stays unaltered
        display = headline
        if capped:
            display = f"Vulnerable (capped — {len(open_gaps)} critical gap{'s' if len(open_gaps) != 1 else ''} open; EHI {r1(ehi)})"

    trace.append(f"Arithmetic class: {arithmetic or 'none'} (bands are half-open: a score on a boundary takes the higher band)")
    if suppressed:
        why = [m for ok, m in ((ehi is None, "no EHI"), (coverage < COVERAGE_MIN, f"coverage {r1(coverage * 100)}% is below 80%"),
                               (bool(unassessed_critical), f"unassessed critical: {', '.join(unassessed_critical)}")) if ok]
        trace.append("Headline suppressed: " + "; ".join(why))
    elif capped:
        trace.append(f"Headline capped at Vulnerable by {len(open_gaps)} open critical gap(s): {', '.join(open_gaps)}; EHI stays {r1(ehi)}")
    else:
        trace.append(f"Headline: {headline}; no open critical gaps")
    trace.append(f"Rating status: {'final-eligible' if final_eligible else 'provisional (some indicators lack Grade A/B evidence or a score)'}")

    gaps = {i.code: max(0, i.target - i.score) for i in inds if i.scored and i.target is not None}
    gap_by_domain = {}
    for i in inds:
        if i.code in gaps:
            gap_by_domain[i.domain] = gap_by_domain.get(i.domain, 0) + gaps[i.code]

    fri = None
    fri_pool = {i.code: i for i in inds}
    if fri_codes and all(c in fri_pool and fri_pool[c].scored for c in fri_codes):
        fri = D(100) * sum(fri_pool[c].score for c in fri_codes) / (D(5) * len(fri_codes))
    fri_status = fri_readiness(fri, gate_status or {}, bool(open_gaps))
    trace.append(f"Maturity gap to targets: {sum(gaps.values())} level(s) across {len(gaps)} indicator(s) with a target")
    trace.append(f"FRI = {r1(fri) if fri is not None else 'not shown (all %d FRI indicators must be scored)' % len(fri_codes)}; readiness: {fri_status}")

    return {
        "status": "ok", "domains": domains, "ehi": ehi, "coverage": coverage,
        "arithmetic_class": arithmetic, "headline": headline, "headline_display": display,
        "suppressed": suppressed, "capped": capped, "open_critical_gaps": open_gaps,
        "unassessed_critical": unassessed_critical,
        "rating_status": None if suppressed else ("final_eligible" if final_eligible else "provisional"),
        "gaps": gaps, "gap_by_domain": gap_by_domain, "total_gap": sum(gaps.values()),
        "fri": fri, "fri_status": fri_status, "trace": trace,
        "provisional_critical_gaps": provisional_critical_gaps(inds),
        "profile": maturity_profile(inds),
        "sensitivity": sensitivity(inds, domain_weights, bands) if _sensitivity else None,
    }


def provisional_critical_gaps(inds):
    """Critical indicators scored 0 or 1 on Grade C evidence. They do not trigger the cap (that needs Grade A or B), but
    a reader must still see them: self-declared evidence of a critical weakness is a warning, not good news."""
    return sorted(i.code for i in inds if i.critical and not i.na and i.scored and i.score <= 1 and i.grade not in OK_GRADES)


def maturity_profile(inds):
    """How many scored indicators sit at each maturity level, and the mean level per dimension."""
    sc = [i for i in inds if i.scored]
    counts = {n: sum(1 for i in sc if i.score == n) for n in range(6)}
    means = {}
    for dim in sorted({i.dimension for i in sc}):
        xs = [i.score for i in sc if i.dimension == dim]
        means[dim] = D(sum(xs)) / D(len(xs))
    return {"scored": len(sc), "levels": counts, "dimension_means": means}


def sensitivity(inds, domain_weights=None, bands=DEFAULT_BANDS):
    """Could the indicators that are not yet scored change the verdict? Re-calculate with every applicable unscored
    indicator set to each level 0-5 (as Grade B, so the test is not blunted by grade rules). The classification is
    arithmetic only: caps and suppression are separate rules and are not part of this test."""
    open_ = [i for i in inds if not i.na and not i.scored]
    if not open_:
        return None
    scenarios = []
    for level in range(6):
        trial = [Ind(code=i.code, domain=i.domain, dimension=i.dimension, weight=i.weight, critical=i.critical,
                     score=level if (not i.na and not i.scored) else i.score, grade="B" if (not i.na and not i.scored) else i.grade,
                     na=i.na, target=i.target, red_flag=i.red_flag) for i in inds]
        res = calculate(trial, domain_weights, bands, fri_codes=[], _sensitivity=False)
        if res["status"] != "ok" or res["ehi"] is None:
            return None
        scenarios.append({"level": level, "ehi": res["ehi"], "class": res["arithmetic_class"]})
    base = calculate(inds, domain_weights, bands, fri_codes=[], _sensitivity=False)
    classes = {x["class"] for x in scenarios}
    weight_total = sum(i.weight for i in inds if not i.na)
    return {"unscored": sorted(i.code for i in open_), "weight_share": sum(i.weight for i in open_) / weight_total if weight_total else None,
            "baseline": base["ehi"], "baseline_class": base["arithmetic_class"], "scenarios": scenarios,
            # Below 80% coverage the headline is suppressed anyway; a what-if over most of the weight says nothing useful.
            "meaningful": bool(weight_total) and (sum(i.weight for i in open_) / weight_total) <= D("0.2"),
            "holds": len(classes) == 1 and base["arithmetic_class"] in classes,
            "range": [min(x["ehi"] for x in scenarios), max(x["ehi"] for x in scenarios)]}


def project(inds, moves, domain_weights=None, bands=DEFAULT_BANDS):
    """What the index would be if the indicators in `moves` ({code: level}) reached those levels, assuming each
    intervention achieves its success measure. Only ever raises a score; an indicator not yet scored is treated as
    scored at that level on Grade B; not-applicable indicators are left alone. Arithmetic only: caps and the
    coverage rule are separate and are not applied, so this is a what-if on the same basis as the index."""
    trial = []
    for i in inds:
        lvl = moves.get(i.code)
        if lvl is not None and not i.na and (not i.scored or lvl > i.score):
            trial.append(Ind(code=i.code, domain=i.domain, dimension=i.dimension, weight=i.weight, critical=i.critical,
                             score=lvl, grade="B" if not i.scored else i.grade, na=i.na, target=i.target, red_flag=i.red_flag))
        else:
            trial.append(i)
    res = calculate(trial, domain_weights, bands, fri_codes=[], _sensitivity=False)
    if res["status"] != "ok" or res["ehi"] is None:
        return None
    return {"ehi": res["ehi"], "class": res["arithmetic_class"]}


def levels_to_reach(inds, goal, domain_weights=None, bands=DEFAULT_BANDS, limit=400):
    """About how many single maturity levels, added where each adds most to the index, are needed to reach `goal`.
    Greedy on each scored indicator's marginal gain; returns None if the goal is out of reach."""
    base = project(inds, {}, domain_weights, bands)
    if base is None:
        return None
    cur = {i.code: i.score for i in inds if i.scored and not i.na}
    gains = {}
    for code, sc in cur.items():
        if sc < 5:
            up = project(inds, {code: sc + 1}, domain_weights, bands)
            if up is not None:
                gains[code] = float(up["ehi"]) - float(base["ehi"])
    value, levels, goal = float(base["ehi"]), 0, float(goal)
    order = sorted(gains.items(), key=lambda t: -t[1])
    for code, g in order:
        for _ in range(5 - cur[code]):
            if value >= goal or levels >= limit:
                break
            value, levels = value + g, levels + 1
    return levels if value >= goal else None


def fri_readiness(fri, gate_status, critical_gap_open):
    """6.5."""
    if fri is None:
        return "Not assessed"
    states = list(gate_status.values())
    if fri < 40 or "fail" in states or critical_gap_open:
        return "Not yet ready"
    if fri >= 60 and states and all(s == "pass" for s in states):
        return "Ready"
    return "Conditionally ready"


def rapid_screen(inds, bands=DEFAULT_BANDS):
    """Tier 1 (4.1): an indicative 0-100 screen score only; never an EHI or classification."""
    res = calculate(inds, bands=bands)
    if res["status"] != "ok":
        return res
    return {"status": "ok", "indicative_score": res["ehi"], "coverage": res["coverage"],
            "red_flags": res["open_critical_gaps"], "label": "indicative", "classification": None,
            "trace": res["trace"][:-5] + ["Tier 1 Rapid Screen: Governance and Execution indicators only; the score is indicative, "
                                          "and no classification, cap or FRI is produced."]}


def ips(ratings, override=False):
    """6.6: IPS = 100 x sum(weight x rating / 5). Any missing rating blocks the score."""
    if set(ratings) != set(IPS_WEIGHTS) or any(ratings[k] is None for k in IPS_WEIGHTS):
        return {"score": None, "priority": "P1" if override else None, "blocked": True}
    for k in IPS_WEIGHTS:
        if not 1 <= ratings[k] <= 5:
            raise ValueError(f"{k} rating must be 1-5")
    score = D(100) * sum(IPS_WEIGHTS[k] * ratings[k] for k in IPS_WEIGHTS) / D(5)
    p = "P1" if score >= 80 else "P2" if score >= 60 else "P3" if score >= 40 else "P4"
    return {"score": score, "priority": "P1" if override else p, "blocked": False}


def operational_readiness(scores, critical_gap_open):
    """4.2: Ready (all >= 2, no critical gap), Ready with conditions (any at 1, none critical),
    Not ready (any critical gap). `scores` maps the six readiness indicators to ints or None."""
    if critical_gap_open:
        return "Not ready"
    vals = list(scores.values())
    if any(v is None for v in vals):
        return "Not assessed"
    return "Ready" if all(v >= 2 for v in vals) else "Ready with conditions"
