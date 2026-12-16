"""What has been filled in, section by section, and what still stands between this assessment and approval.
Read-only: it counts what is already stored and reuses the approval blockers, so it can never disagree with them."""
from apps.assessments import services as asvc

from . import services as s
from .models import Buyer, Checkpoint, GovernanceItem, ProgrammeSite, QualSource, QualTheme, RoadmapMeasure, SpendLine, SupplyArea


def _sec(tab, label, state, summary, optional=False):
    return {"tab": tab, "label": label, "state": state, "summary": summary, "optional": optional}


def _plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def readiness(eng):
    prog = s.is_programme(eng)
    out = []
    rows = asvc.progress(eng)
    total = sum(r["total"] for r in rows.values())
    scored = sum(r["scored"] for r in rows.values())
    na = sum(r["na"] for r in rows.values())
    open_ = total - scored - na
    # A low score needs a reason before approval. Say so here, so work scored before that rule was added is not a surprise at the end.
    bare = eng.responses.filter(indicator__active=True, not_applicable=False, score__lte=1, rationale="").count()
    lowbare = f"; {_plural(bare, 'score')} of 0 or 1 still {'needs' if bare == 1 else 'need'} a rationale" if bare else ""
    out.append(_sec("scoring", "Scoring", "empty" if scored == 0 else "done" if open_ <= 0 else "started",
                    f"{scored} of {total} indicators scored" + (f", {na} not applicable" if na else "") + lowbare))
    ev = eng.evidence.count()
    lacking = sum(r["missing_evidence"] for r in rows.values())
    out.append(_sec("evidence", "Evidence", "empty" if ev == 0 else "started" if lacking else "done",
                    "No evidence on file" if ev == 0 else f"{_plural(ev, 'item')}" + (f"; {_plural(lacking, 'scored indicator')} without evidence" if lacking else "")))
    if eng.purpose != "risk":
        gates = list(eng.gates.filter(gate__active=True))
        pending = sum(1 for g in gates if g.status == "pending")
        out.append(_sec("gates", "Gates and funding", "empty" if gates and pending == len(gates) else "done" if not pending else "started",
                        f"{len(gates) - pending} of {len(gates)} gates decided"))
    gov = list(eng.governance_items.all())
    settled = sum(1 for g in gov if g.status in s.GOV_GOOD[g.kind])
    out.append(_sec("governance", "Governance pack", "empty" if not gov else "done" if settled == len(gov) else "started",
                    "Nothing recorded" if not gov else f"{settled} of {len(gov)} items settled", optional=True))
    q = QualTheme.objects.filter(engagement=eng).count()
    qs = QualSource.objects.filter(engagement=eng).count()
    out.append(_sec("qualitative", "Qualitative themes", "empty" if not (q or qs) else "started" if not q else "done",
                    "Nothing recorded" if not (q or qs) else f"{_plural(qs, 'source')}, {_plural(q, 'theme')}", optional=True))
    cps, ms = Checkpoint.objects.filter(engagement=eng).count(), RoadmapMeasure.objects.filter(engagement=eng).count()
    approved = eng.interventions.filter(status__in=("approved", "done")).count()
    out.append(_sec("roadmap", "Roadmap", "empty" if not (approved or cps or ms) else "done" if approved and cps else "started",
                    f"{_plural(approved, 'approved action')}, {_plural(cps, 'checkpoint')}, {_plural(ms, 'measure')}", optional=True))
    sp = SpendLine.objects.filter(engagement=eng).count()
    out.append(_sec("spend", "Spend and unit costs", "empty" if not sp else "done", "Nothing recorded" if not sp else _plural(sp, "line"), optional=True))
    if prog:
        sites = list(ProgrammeSite.objects.filter(engagement=eng))
        out.append(_sec("sites", "Sites", "empty" if not sites else "done", "No sites registered" if not sites else _plural(len(sites), "site")))
        ev_n = sum(x.events.count() for x in sites)
        out.append(_sec("compliance", "Compliance tracker", "empty" if not sites else "started" if ev_n <= len(sites) else "done",
                        "Register sites first" if not sites else f"{_plural(ev_n, 'dated reading')}", optional=True))
    nsites = len(sites) if prog else eng.sites.count()
    nb, na_ = Buyer.objects.filter(engagement=eng).count(), SupplyArea.objects.filter(engagement=eng).count()
    parts = [bool(nsites), bool(nb), bool(na_)]
    out.append(_sec("market", "Market mapping" if prog else "Market and economics", "empty" if not any(parts) else "done" if all(parts) else "started",
                    f"{_plural(nsites, 'site')}, {_plural(nb, 'buyer')}, {_plural(na_, 'supply area')}", optional=True))
    return {"sections": out, "blockers": asvc.blockers(eng), "status": eng.status}
