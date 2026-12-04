"""Turns an approved snapshot into a format-neutral document (a list of blocks). DOCX and PDF render the
same blocks, so the two formats cannot drift (risk noted in the plan). Narrative is deterministic: approved
text templates with conditional rules. Nothing here calculates a score; every number comes from the snapshot.
Storyline (RP-04): finding -> evidence -> implication -> action -> expected outcome."""

from decimal import ROUND_HALF_UP, Decimal

from . import charts

PLAIN = {  # owner-facing wording: no jargon, no index arithmetic
    "Critical": "in serious difficulty and needs urgent help to stay safe and legal",
    "Vulnerable": "working, but some important controls or papers are missing",
    "Developing": "running its core work, but systems, records and compliance need strengthening",
    "Established": "reliable and compliant, and ready to grow",
    "Advanced": "well run, using data to improve, and able to help other enterprises",
    "Transformational": "a sector leader that keeps improving",
}
DIM_NAMES = {"SA": "Strategic alignment", "G": "Governance", "C": "Capability", "E": "Execution",
             "I": "Intelligence", "V": "Value"}
SOURCE = "Source: SCM Enterprise Diagnostic System, approved snapshot"


def f(x, nd=1):
    """Display rounding: half up on the exact Decimal, so a headline of 40.3 never shows as 40.2 elsewhere."""
    if x in (None, "None", ""):
        return None
    return Decimal(str(x)).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)


def disp(v):
    """Any displayed number goes through the same half-up rounding."""
    if v in (None, ""):
        return "Not available"
    try:
        return f(v)
    except ArithmeticError:
        return v


def dname(code, data):
    """Plain-language domain name from the approved snapshot (set in Settings), never from code."""
    return (data.get("domain_names") or {}).get(code, code)


class Doc:
    def __init__(self, title, subtitle, data, draft):
        self.title, self.subtitle, self.draft, self.blocks, self.n = title, subtitle, draft, [], 0
        self.reference = data["engagement"]["reference"]

    def h1(self, t): self.blocks.append({"t": "h1", "text": t})
    def h2(self, t): self.blocks.append({"t": "h2", "text": t})
    def p(self, t): self.blocks.append({"t": "p", "text": t})
    def bullets(self, items): self.blocks.append({"t": "bullets", "items": [i for i in items if i]})
    def note(self, t): self.blocks.append({"t": "note", "text": t})
    def brk(self): self.blocks.append({"t": "break"})

    def exhibit(self, so_what, implication):
        self.n += 1
        self.blocks.append({"t": "exhibit", "text": f"Exhibit {self.n}  {so_what}", "sub": implication})

    def table(self, head, rows, widths=None):
        self.blocks.append({"t": "table", "head": head, "rows": [[("" if c is None else str(c)) for c in r] for r in rows],
                            "widths": widths})

    def figure(self, png, source=SOURCE):
        self.blocks.append({"t": "img", "png": png})
        self.note(source)


# ------------------------------------------------------------------ helpers over the snapshot
def domain_rows(data):
    calc = data["calc"]
    out = []
    for code, d in sorted(calc.get("domains", {}).items()):
        out.append((code, None if d["score"] is None else float(f(d["score"])), float(d["coverage"])))
    return out


def weakest(data, n=3):
    rows = [r for r in domain_rows(data) if r[1] is not None]
    return sorted(rows, key=lambda r: r[1])[:n]


def strongest(data, n=3):
    rows = [r for r in domain_rows(data) if r[1] is not None]
    return sorted(rows, key=lambda r: -r[1])[:n]


def headline(data):
    c = data["calc"]
    if c.get("tier") == 1:
        return "Indicative screen only: no classification is given at Tier 1."
    return c.get("headline_display") or "Classification suppressed: coverage is below 80% or a critical indicator is unassessed."


def conclusion(data):
    w = weakest(data, 2)
    if not w:
        return "There is not yet enough scored evidence for a conclusion."
    gaps = data["calc"].get("open_critical_gaps", [])
    lead = (f"“{dname(w[0][0], data)}” and “{dname(w[1][0], data)}” are holding the enterprise back" if len(w) > 1
            else f"“{dname(w[0][0], data)}” is holding the enterprise back")
    return lead + (f"; {len(gaps)} critical gap{'s' if len(gaps) != 1 else ''} must be contained first." if gaps else ".")


def ordered_interventions(data):
    rank = {"P1": 0, "P2": 1, "P3": 2, "P4": 3, "": 4}
    return sorted(data.get("interventions", []), key=lambda i: (rank.get(i["priority"], 4), i["stage"]))


def plain_action(data, i):
    """Owner-facing wording: domain names instead of indicator codes."""
    ind = next((x for x in data["indicators"] if x["code"] == i["indicator"]), None)
    if i["kind"] == "investigate" and ind:
        return f"We will check the records and proof for “{ind['title']}” ({dname(ind['domain'], data)}) before suggesting changes."
    return i["containment"] or i["action"]


def limitations(doc, data, short=False):
    lim = data.get("limitations", [])
    if lim and short:
        doc.note("This is a provisional report: some proof is still being checked, so the results may change. "
                 "Your consultant has the full list.")
    elif lim:
        doc.h2("Limitations of this provisional report")
        doc.bullets(lim)
    if data["engagement"].get("size_provisional"):
        doc.note("Size class is provisional until turnover and employee numbers are confirmed.")


def heat_rows(heat, data):
    out = []
    for d in sorted(heat):
        cells = []
        for dim in DIM_NAMES:
            c = heat[d].get(dim)
            cells.append((None, False, False) if c is None else (c["score"], bool(c["critical"]), bool(c["na"])))
        out.append((f"{d} {dname(d, data)}", cells))
    return out


# ------------------------------------------------------------------ reports
def owner_brief(data, draft):
    doc = Doc("Your Business Feedback", data["engagement"]["client"], data, draft)
    c = data["calc"]
    doc.h1(conclusion(data) if c.get("status") == "ok" else "Your results")
    cls = c.get("arithmetic_class") if c.get("status") == "ok" else None
    if cls and not c.get("suppressed"):
        doc.p(f"Overall, your business is {PLAIN[c.get('headline') or cls]}.")
    doc.h2("What is working")
    doc.bullets([f"{dname(code, data)}: this is one of your stronger areas." for code, _, _ in strongest(data)] or
                ["We will list strengths once more of the assessment is complete."])
    doc.h2("The three most important things to fix")
    top = ordered_interventions(data)[:3]
    doc.bullets([plain_action(data, i) + (f" We suggest finishing by {i['due']}." if i['due'] else "") for i in top] or
                ["Your fixes will be listed here once your consultant has approved them."])
    doc.h2("What to do in the next 30 days")
    now = [i for i in ordered_interventions(data) if i["containment"] or i["priority"] == "P1"][:5]
    doc.bullets([plain_action(data, i) for i in now] or ["Keep going with your current plan and keep records of what you do."])
    doc.h2("Who can help")
    stage_help = {2: "Training and skills support", 3: "Help with planning and targets", 4: "Support with tools and equipment",
                  5: "Coaching and help finding buyers"}
    doc.bullets(sorted({stage_help[i["stage"]] for i in data.get("interventions", [])}) or ["Your SCM consultant"])
    ops = [g for g in data["gates"] if g["status"] in ("fail", "conditional")]
    if ops:
        doc.h2("Papers you still need")
        doc.bullets([f"{g['name']}" + (f": {g['condition']}" if g["condition"] else "") for g in ops])
    limitations(doc, data, short=True)
    return doc


def funder_brief(data, draft):
    doc = Doc("Funder / Executive Brief", data["engagement"]["client"], data, draft)
    c = data["calc"]
    doc.h1(conclusion(data))
    doc.table(["Measure", "Result"], [
        ["EHI and classification", f"{headline(data)}" + (f" (EHI {f(c.get('ehi'))})" if c.get("ehi") and not c.get("capped") else "")],
        ["Coverage", f"{f(float(c['coverage']) * 100) if c.get('coverage') else 'n/a'}%"],
        ["Funding Readiness Index", f"{f(c.get('fri')) if c.get('fri') else 'Not shown: all 14 indicators must be scored'}"],
        ["Readiness status", c.get("fri_status", "n/a")],
        ["Rating status", (c.get("rating_status") or "suppressed").replace("_", " ")],
        ["Methodology", f"{data['methodology']['code']} ({data['methodology']['status']})"]])
    doc.h2("Eligibility gates")
    doc.table(["Gate", "Status", "Condition / due"], [[g["code"] + " " + g["name"], g["status"].title(),
                                                    (g["condition"] + (f" (by {g['due']})" if g["due"] else "")).strip()] for g in data["gates"]])
    doc.h2("Key risks")
    gaps = c.get("open_critical_gaps", [])
    doc.bullets([f"Critical gap open: {g}" for g in gaps] or ["No critical gaps are open."])
    doc.h2("Top findings")
    doc.bullets([f"{x['title']}: {x['implication'] or x['symptom']}" for x in data.get("findings", [])[:4]] or ["No findings recorded."])
    doc.h2("Conditions precedent")
    cond = [g for g in data["gates"] if g["status"] == "conditional"]
    doc.bullets([f"{g['code']}: {g['condition']}" for g in cond] or ["None recorded."])
    limitations(doc, data)
    return doc


def full_report(data, draft):
    doc = Doc("Full Diagnostic Report", data["engagement"]["client"], data, draft)
    c, e = data["calc"], data["engagement"]
    doc.h1("Executive summary")
    doc.p(conclusion(data))
    doc.table(["Measure", "Result"], [["Classification", headline(data)], ["EHI", f(c.get("ehi"))],
                                      ["Coverage", f"{f(float(c['coverage']) * 100)}%" if c.get("coverage") else "n/a"],
                                      ["FRI / status", f"{f(c.get('fri'))} / {c.get('fri_status')}"],
                                      ["Operational readiness", data.get("readiness", "n/a")]])
    doc.h2("Decisions required")
    doc.bullets([f"Approve containment for {g}" for g in c.get("open_critical_gaps", [])] or ["No urgent decisions."])
    doc.h1("Enterprise context and method")
    doc.table(["Item", "Detail"], [["Client", e["client"]], ["Reference", e["reference"]], ["Tier", e["tier"]],
                                   ["Segments", ", ".join(e["segments"]) or "n/a"], ["Size class", e["size_class"] or "n/a"],
                                   ["Period", f"{e['period_start']} to {e['period_end']}"],
                                   ["Methodology", data["methodology"]["code"]],
                                   ["Legal register", f"{sum(1 for x in data['legal_register'] if x['review_status'] == 'reviewed')} of "
                                                      f"{len(data['legal_register'])} entries reviewed"]])
    doc.note("Scoring: 0–5 maturity per indicator with evidence grades A–D; missing is never zero; N/A needs approved rationale.")
    doc.h1("Licence-to-operate and safety")
    doc.table(["Gate", "Test", "Status"], [[g["code"], g["name"], g["status"].title()] for g in data["gates"]])
    doc.bullets([f"Critical gap {g}: containment first (see Recommendations)." for g in c.get("open_critical_gaps", [])] or
                ["No critical gaps are open."])
    doc.h1("Enterprise health")
    rows = domain_rows(data)
    w = weakest(data, 2)
    doc.exhibit(f"{dname(w[0][0], data)} scores lowest" if w else "Domain scores", "Domain bars show score and how much of the domain was assessed.")
    doc.figure(charts.domain_bars([(f"{code} {dname(code, data)}", s, cov) for code, s, cov in rows]))
    heat = {}
    for i in data["indicators"]:
        heat.setdefault(i["domain"], {})[i["dimension"]] = i
    doc.exhibit("Scores by domain and dimension show where practice is weakest", "▲ marks critical indicators; the printed value does not rely on colour.")
    doc.figure(charts.heatmap(heat_rows(heat, data), list(DIM_NAMES)))
    doc.exhibit("The gap to approved targets is concentrated in a few domains", "Gap = target minus score, never below zero.")
    doc.figure(charts.gap_chart(c.get("gap_by_domain", {})))
    doc.h1("Material and cash flow")
    flow = data.get("flow", [])
    if flow:
        doc.exhibit("Material flow reconciles only partly: see the unexplained difference", "Recorded closing stock is compared with the calculated balance.")
        doc.figure(charts.waterfall(flow[-1]))
        doc.table(["Period", "In (t)", "Sold (t)", "Residue (t)", "Recovery %", "Residue %", "Variance %"],
                  [[r["period"], f(r["tonnes_in"], 2), f(r["tonnes_out"], 2), f(r["residue"], 2), f(r["recovery_rate"]),
                    f(r["residue_rate"]), f(r["mass_balance_variance"])] for r in flow])
    else:
        doc.p("No material-flow records were captured for this assessment; recovery and residue rates are not shown.")
    doc.h1("Performance and root causes")
    for k, ser in data.get("kpis", {}).items():
        label = (data.get("kpi_names") or {}).get(k) or k.replace("_", " ").title()
        doc.exhibit(f"{label} over time", "Missing periods are shown as missing, not estimated.")
        doc.figure(charts.kpi_trend(label, ser, ""))
    for fnd in data.get("findings", []):
        doc.h2(fnd["title"])
        doc.p(f"Symptom: {fnd['symptom']}")
        for cz in fnd["causes"]:
            doc.p(f"Cause ({cz['status']}): {cz['hypothesis']}  Test: {cz['test'] or 'not yet tested'}  Result: {cz['result'] or 'n/a'}")
        mr = fnd.get("management_response")
        if mr:
            doc.p(f"Management's view ({mr['stance']}): {mr['text']}" + (f" Committed action: {mr['action']} (owner {mr['owner']}, due {mr['due']})." if mr["action"] else ""))
    doc.h1("Recommendations")
    ivs = ordered_interventions(data)
    doc.table(["Priority", "Action", "Rationale", "Owner", "Timing", "Stage", "Success criteria"],
              [[i["priority"] or "P1", i["action"], i["rationale"], i["owner"], i["due"], i["stage"], i["kpi"]] for i in ivs])
    doc.exhibit("Priorities cluster in the highest-risk items", "P1 items are containment actions and run first.")
    from collections import Counter

    doc.figure(charts.priority_bars(dict(Counter(i["priority"] or "P1" for i in ivs))))
    doc.h1("Transformation roadmap")
    doc.exhibit("Containment first, then capability, planning, resources and performance", "Longer-term items follow the approved sequencing rules.")
    doc.figure(charts.gantt([(i["action"], "30" if i["containment"] else ("60" if i["priority"] == "P2" else "90" if i["priority"] == "P3" else "long"), i["stage"])
                             for i in ivs][:14]))
    doc.h1("Value case")
    doc.p("Benefit assumptions are shown only where supported by evidence. Liquidity and profit effects are reported separately.")
    doc.table(["Action", "Benefit assumption", "Cost range"], [[i["action"][:80], i["benefit"] or "Not quantified", i["cost"] or "Not quantified"] for i in ivs[:10]])
    doc.h1("Impact baseline")
    imp = data.get("impact", {})
    doc.table(["Area", "Measure", "Value"], [[a.title(), k.replace("_", " "), disp(v)]
                                             for a, vals in imp.items() for k, v in vals.items()])
    annexure_into(doc, data, short=True)
    limitations(doc, data)
    return doc


def annexure_into(doc, data, short=False):
    doc.h1("Annexures")
    doc.h2("Indicator scores")
    doc.table(["Indicator", "Score", "Grade", "Target", "Critical", "Evidence"],
              [[i["code"], "N/A" if i["na"] else ("—" if i["score"] is None else i["score"]), i["grade"] or "—",
                i["target"] if i["target"] is not None else "—", "▲" if i["critical"] else "", len(i["evidence"])] for i in data["indicators"]])
    doc.h2("Evidence register")
    doc.table(["ID", "Title", "Kind", "Grade", "Verified", "SHA-256 (start)"],
              [[x["id"], x["title"], x["kind"], x["grade"], "yes" if x["verified"] else "no", x["sha256"][:12]] for x in data["evidence"]])
    doc.h2("Approval history")
    doc.table(["When", "From", "To", "By", "Comment"], [[h["at"][:16], h["from"], h["to"], h["by"], h["comment"]] for h in data["history"]])
    if not short:
        doc.h2("Calculation trace")
        doc.bullets(data["calc"].get("trace", []))
        doc.h2("Rule and register versions")
        doc.table(["Item", "Version / status"], [["Methodology", f"{data['methodology']['code']} ({data['methodology']['status']})"]] +
                  [[x["instrument"][:80], x["review_status"]] for x in data["legal_register"]])
        doc.h2("Interventions and rules")
        doc.table(["#", "Kind", "Indicator", "Stage", "Priority", "IPS"], [[i["id"], i["kind"], i["indicator"], i["stage"], i["priority"], i["ips"] or "override"]
                                                                       for i in data.get("interventions", [])])


def technical_annexure(data, draft):
    doc = Doc("Technical Annexure", data["engagement"]["client"], data, draft)
    annexure_into(doc, data)
    limitations(doc, data)
    return doc


def vcam_pack(data, draft, plans=(), baseline=None):
    doc = Doc("VCAM Hand-over Pack", data["engagement"]["client"], data, draft)
    doc.h1("Operational readiness")
    doc.p(f"Operational Readiness Status: {data.get('readiness', 'Not assessed')}. Stage 4 resources are released only when the status allows it.")
    doc.h1("Locked Stage 1 baseline")
    if baseline:
        doc.table(["Measure", "Baseline"], [["EHI", f(baseline.get("ehi"))], ["FRI", f(baseline.get("fri"))], ["Classification", baseline.get("headline")]] +
                  [[k.replace("_", " "), v] for k, v in baseline.get("kpi_baselines", {}).items()])
    else:
        doc.p("The baseline is locked when the Enterprise Development Plan is approved; it has not been locked yet.")
    doc.h1("Enterprise Development Plan by VCAM stage")
    stages = {2: "Stage 2 Capability development", 3: "Stage 3 Strategy and tactical plan", 4: "Stage 4 Operational resource enablement",
              5: "Stage 5 Performance enhancement"}
    edp = [p for p in plans if p["kind"] == "EDP"]
    actions = edp[0]["actions"] if edp else []
    for st, label in stages.items():
        rows = [a for a in actions if a["vcam_stage"] == st]
        doc.h2(label)
        doc.table(["Action", "Horizon", "Owner", "Due", "Status"], [[a["title"], a["horizon"], a["owner"], a["target_date"], a["status"]] for a in rows]
                  if rows else [["No actions at this stage", "", "", "", ""]])
    doc.h1("Individual Development Plans")
    idps = [p for p in plans if p["kind"] == "IDP"]
    for p in idps:
        doc.h2(f"IDP {p['owner']}")
        doc.table(["Action", "Stage", "Status"], [[a["title"], a["vcam_stage"], a["status"]] for a in p["actions"]])
    if not idps:
        doc.p("No individual plans have been approved yet.")
    doc.h1("Sequencing gates")
    doc.bullets(["Injury-risk equipment follows evidenced Stage 2 operator competency.",
                 "Stage 4 resources need an approved Stage 3 plan.",
                 "Market-linkage support follows evidence of offtaker quality (D07-E of 2 or more).",
                 "Critical-gap containment overrides all sequencing."])
    limitations(doc, data)
    return doc


BUILDERS = {"owner": owner_brief, "funder": funder_brief, "full": full_report, "annexure": technical_annexure}
