"""Risk register: turns an engagement's scores into problem, risk level, gap and corrective action per
indicator, rolled up by business area (domain) and by dimension for the heat map and the risk report.

Reads only. It never writes a score, a classification or an intervention (templates are seeded on first use,
exactly as the recommendation step does)."""

from apps.assessments.models import Status
from apps.assessments.services import evidence_is_stale
from apps.engine import risk as rk
from apps.methodology.models import Dimension, Domain

from .models import ActionTemplate, Intervention
from .rules import ensure_templates

METHOD = {
    "likelihood": "How likely the practice is to fail, from its maturity score: 0 = 5 (almost certain), 1 = 4, 2 = 3, 3 = 2, 4 or 5 = 1.",
    "impact": "How much failure would hurt: 5 for critical indicators (licence, safety, cash control) and red flags; at least 4 for "
              "funding-readiness indicators; otherwise 4, 3 or 2 following the indicator weight.",
    "risk": "Likelihood x Impact, 1-25. Low 1-6, Medium 7-11, High 12-16, Critical 17 or more. A red flag is always Critical.",
    "area": "A business area takes the level of its worst indicator, and shows how many indicators sit at each level.",
    "gap": "Gap = required maturity minus current maturity. Required is the engagement target; where none is set, "
           "3 for critical and funding-readiness indicators and 2 for the rest.",
    "target": "Target after actions: the same impact, with likelihood re-read at the required maturity. It shows how far the corrective actions should move the risk; it is a plan, not a result.",
    "unknown": "An indicator with no usable score is 'Not assessed', never Low.",
}


def _anchor(ind, level):
    try:
        a = ind.anchors[level]
        return a.get("label", ""), a.get("description", "")
    except (IndexError, TypeError, AttributeError):
        return "", ""


def _suggest(templates, ind, score, level):
    """Best-matching knowledge-base action for this indicator at this maturity: seed rule first, then generic."""
    cands = [t for t in templates.get(ind.code, []) if t.level_min <= score <= t.level_max]
    cands.sort(key=lambda t: (not t.code.startswith("SEED"), t.code))
    if not cands:
        return None
    t = cands[0]
    text = t.containment_action if (level == "Critical" and t.containment_action) else t.action
    return {"source": "suggested", "text": text, "owner": "", "due": "", "priority": "", "status": "suggested",
            "kpi": t.success_kpi, "stage": t.vcam_stage, "investigate": t.investigate}


def register(eng):
    ensure_templates(eng.methodology)
    domains = {d.code: d for d in Domain.objects.filter(version=eng.methodology)}
    dims = {d.code: d for d in Dimension.objects.filter(version=eng.methodology)}
    templates = {}
    for t in ActionTemplate.objects.filter(methodology=eng.methodology):
        templates.setdefault(t.indicator_code, []).append(t)
    ivs = {}
    for iv in Intervention.objects.filter(engagement=eng).exclude(status__in=["rejected"]):
        ivs.setdefault(iv.indicator_code, []).append(iv)

    resps = (eng.responses.filter(indicator__active=True)
             .select_related("indicator__domain", "indicator__dimension").prefetch_related("evidence"))
    rows = []
    for r in resps:
        i = r.indicator
        if eng.tier == 1 and not i.rapid_screen:
            continue
        rated = rk.rate(rk.RiskInput(code=i.code, domain=i.domain.code, dimension=i.dimension.code, weight=i.weight,
                                     critical=i.critical, fri=i.fri_member, score=r.score, grade=r.grade or None,
                                     target=r.target, na=r.na_effective, red_flag=r.red_flag,
                                     stale=evidence_is_stale(r)))
        dom = domains[i.domain.code]
        rated.update(title=i.title, domain_name=dom.participant_name or dom.name, dimension_name=dims[i.dimension.code].name,
                     rationale=r.rationale, red_flag_note=r.red_flag_note, timeframe=rk.TIMEFRAME.get(rated["level"], ""))
        lvl = rated["level"]
        today = needed = ""
        if rated["score"] is not None:
            lab, desc = _anchor(i, rated["score"])
            today = f"{lab}: {desc}" if lab else desc
            _, ndesc = _anchor(i, rated["required"])
            needed = ndesc
        rated["today"], rated["needed"] = today, needed
        actions = []
        if lvl == "Not assessed":
            actions.append({"source": "system", "status": "required", "owner": "", "due": "", "priority": "", "kpi": "",
                            "text": f"Score {i.code} with Grade A or B evidence so the risk can be rated."})
        elif lvl != "N/A":
            for iv in ivs.get(i.code, []):
                actions.append({"source": "intervention", "text": iv.containment_action or iv.action, "owner": iv.owner,
                                "due": str(iv.due_date or ""), "priority": iv.priority, "status": iv.status, "kpi": iv.kpi,
                                "stage": iv.vcam_stage})
            needs_action = lvl in ("Critical", "High") or (rated["gap"] or 0) > 0
            if not actions and needs_action and rated["score"] is not None:
                s = _suggest(templates, i, rated["score"], lvl)
                if s:
                    actions.append(s)
            if rated["stale_evidence"]:
                actions.append({"source": "system", "status": "required", "owner": "", "due": "", "priority": "", "kpi": "",
                                "text": f"Refresh the evidence for {i.code}: everything on file is more than a year old."})
            if rated["confidence"] == "low" and lvl in ("Critical", "High", "Medium"):
                actions.append({"source": "system", "status": "required", "owner": "", "due": "", "priority": "", "kpi": "",
                                "text": f"Obtain Grade A or B evidence for {i.code}; the rating rests on weak evidence."})
        rated["actions"] = actions
        rows.append(rated)

    rows.sort(key=lambda r: (r["domain"], r["dimension"]))
    summary = rk.summarise(rows)
    for code, b in summary["domains"].items():
        b["name"] = domains[code].participant_name or domains[code].name
    for code, b in summary["dimensions"].items():
        b["name"] = dims[code].name
    top = rk.rank(rows, 10)
    matrix = {f"{l}-{i}": rk.level_of(l * i) for l in range(1, 6) for i in range(1, 6)}
    summary["total"]["stale"] = sum(1 for r in rows if r["stale_evidence"])
    return {"matrix": matrix, "method": METHOD, "levels": rk.LEVELS, "timeframe": rk.TIMEFRAME, "meaning": rk.MEANING,
            "summary": summary, "rows": rows, "top": [r["code"] for r in top], "headline": headline(summary, rows),
            "dimension_names": {c: d.name for c, d in dims.items()}}


def headline(summary, rows):
    t = summary["total"]["counts"]
    hi = [r for r in summary["domains"].items() if r[1]["level"] in ("Critical", "High")]
    hi.sort(key=lambda kv: (-rk.LEVELS.index(kv[1]["level"]), -(kv[1]["counts"]["Critical"] * 10 + kv[1]["counts"]["High"])))
    parts = []
    if t["Critical"] or t["High"]:
        parts.append(f"{t['Critical']} critical and {t['High']} high risks")
    else:
        parts.append("No critical or high risks")
    n_rated = sum(t[k] for k in rk.LEVELS)
    parts[0] += f" among {n_rated} rated indicators"
    s = parts[0]
    if hi:
        s += "; most exposed: " + ", ".join(b["name"] for _, b in hi[:3])
    s += "."
    stale = summary["total"].get("stale", 0)
    if stale:
        s += f" {stale} rating{'s' if stale != 1 else ''} rest{'' if stale != 1 else 's'} on evidence over a year old."
    if t["Not assessed"]:
        s += f" {t['Not assessed']} indicator{'s' if t['Not assessed'] != 1 else ''} not yet assessed, so their risk is unknown."
    return s


def current(eng, live=False):
    """Approved and published engagements show the frozen snapshot's register (it is part of what was signed
    off); everything else is calculated from the current data."""
    if not live and eng.status in (Status.APPROVED, Status.PUBLISHED):
        snap = eng.snapshots.filter(revision=eng.revision, superseded=False).order_by("-id").first()
        if snap is not None and snap.data.get("risk"):
            return snap.data["risk"]
    return register(eng)
