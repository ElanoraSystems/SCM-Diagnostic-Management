"""Turns an approved snapshot into a format-neutral document (a list of blocks). DOCX and PDF render the
same blocks, so the two formats cannot drift (risk noted in the plan). Narrative is deterministic: approved
text templates with conditional rules. Nothing here calculates a score; every number comes from the snapshot.
Storyline (RP-04): finding -> evidence -> implication -> action -> expected outcome."""

from decimal import ROUND_HALF_UP, Decimal

from apps.core.codes import indicator_sort_key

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

    def kpis(self, items):
        """Summary cards: label, value and a short sub-line; tone is good / warn / bad / neutral."""
        self.blocks.append({"t": "kpis", "cards": [{"label": str(i["label"]), "value": str(i["value"]), "sub": i.get("sub", ""),
                                                    "tone": i.get("tone", "neutral")} for i in items]})

    def callout(self, text, tone="info", title=""):
        self.blocks.append({"t": "callout", "text": str(text), "tone": tone, "title": title})

    def progress(self, label, frac, text, tone="info", mark=None):
        self.blocks.append({"t": "progress", "label": label, "frac": float(frac), "text": text, "tone": tone, "mark": mark})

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


# ------------------------------------------------------------------ shared visual blocks (all from the snapshot)
def glance(doc, data):
    """KPI cards and progress bars for the headline measures. Every value is the snapshot's own; the only
    judgement is the stated 80% coverage rule and 'any open critical gap'."""
    c = data["calc"]
    gaps = c.get("open_critical_gaps", [])
    cov = float(c["coverage"]) if c.get("coverage") not in (None, "") else None
    cards = [{"label": "EHI", "value": "n/a" if c.get("ehi") is None else f(c["ehi"]), "sub": headline(data)},
             {"label": "Coverage", "value": "n/a" if cov is None else f"{f(cov * 100)}%", "sub": "of weighted indicators scored",
              "tone": "neutral" if cov is None else ("good" if cov >= 0.8 else "warn")},
             *([] if _risk_only(data) else [{"label": "Funding readiness", "value": "n/a" if c.get("fri") is None else f(c["fri"]), "sub": str(c.get("fri_status") or "")}]),
             {"label": "Open critical gaps", "value": len(gaps), "sub": "must be contained first" if gaps else "none open",
              "tone": "bad" if gaps else "good"}]
    tr = data.get("trading")
    if tr:
        cards.append({"label": "Trading", "value": tr["status_label"] or "Not recorded",
                      "sub": ("confirmed by inspection" if tr["confirmed"] else "reported by the owner" if tr["basis"] else "")
                             + (f" · latest month R{float(tr['latest_revenue']):,.0f}" if tr["latest_revenue"] else "")})
    doc.kpis(cards)
    if cov is not None:
        doc.progress("Assessment coverage", cov, f"{f(cov * 100)}% (80% needed)", "good" if cov >= 0.8 else "warn", mark=0.8)
    if c.get("ehi") is not None:
        doc.progress("Enterprise Health Index", float(c["ehi"]) / 100, f"{f(c['ehi'])} of 100", "info")
    if c.get("fri") is not None and not _risk_only(data):
        doc.progress("Funding Readiness Index", float(c["fri"]) / 100, f"{f(c['fri'])} of 100", "info")


def _risk_only(data):
    """A risk and maturity audit has no funding decision, so gates and funding readiness are left out. Snapshots approved
    before this setting existed carry no purpose and read as funding."""
    return (data.get("engagement") or {}).get("purpose") == "risk"


def gates_chart(doc, data):
    from collections import Counter

    n = Counter(g["status"] for g in data.get("gates", []))
    if not n:
        return
    doc.exhibit(f"{n.get('pass', 0)} of {sum(n.values())} eligibility gates pass",
                "Share of gates by status; the table below gives each gate's condition and due date.")
    doc.figure(charts.donut([("Pass", n.get("pass", 0), "#3a8a5c"), ("Conditional", n.get("conditional", 0), "#e0b84a"),
                             ("Fail", n.get("fail", 0), "#b3261e"), ("Pending", n.get("pending", 0), "#b8c0cc")], "gates"))


def distribution_charts(doc, data):
    from collections import Counter

    inds = [i for i in data["indicators"] if not i["na"]]
    if not inds:
        return
    scored = [i for i in inds if i["score"] is not None]
    doc.h2("The assessment at a glance")
    sc = Counter(i["score"] for i in scored)
    doc.exhibit(f"{len(scored)} of {len(inds)} indicators are scored",
                "Number of indicators at each maturity score (0 = no practice, 5 = best practice); unscored indicators are counted separately.")
    doc.figure(charts.score_distribution([(str(n), sc.get(n, 0)) for n in range(6)] + [("Not scored", len(inds) - len(scored))]))
    gr = Counter(i["grade"] or "Not graded" for i in scored)
    doc.exhibit("How well the scores are evidenced",
                "Evidence grade of each scored indicator: A and B are firm; C is interview-only and provisional; D cannot support a score.")
    doc.figure(charts.donut([("Grade A", gr.get("A", 0), "#1f6b4a"), ("Grade B", gr.get("B", 0), "#6aa56e"), ("Grade C", gr.get("C", 0), "#e0b84a"),
                             ("Grade D", gr.get("D", 0), "#b3261e"), ("Not graded", gr.get("Not graded", 0), "#b8c0cc")], "scored"))


# ------------------------------------------------------------------ reports
def owner_brief(data, draft):
    doc = Doc("Your Business Feedback", data["engagement"]["client"], data, draft)
    c = data["calc"]
    doc.h1(conclusion(data) if c.get("status") == "ok" else "Your results")
    cls = c.get("arithmetic_class") if c.get("status") == "ok" else None
    if cls and not c.get("suppressed"):
        doc.callout(f"Overall, your business is {PLAIN[c.get('headline') or cls]}.", "info", "In short")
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
    doc.callout(conclusion(data), "bad" if c.get("open_critical_gaps") else "info", "Conclusion")
    glance(doc, data)
    doc.h1("Results")
    doc.table(["Measure", "Result"], [
        ["EHI and classification", f"{headline(data)}" + (f" (EHI {f(c.get('ehi'))})" if c.get("ehi") and not c.get("capped") else "")],
        ["Coverage", f"{f(float(c['coverage']) * 100) if c.get('coverage') else 'n/a'}%"],
        ["Funding Readiness Index", f"{f(c.get('fri')) if c.get('fri') else 'Not shown: all 14 indicators must be scored'}"],
        ["Readiness status", c.get("fri_status", "n/a")],
        ["Rating status", (c.get("rating_status") or "suppressed").replace("_", " ")],
        ["Methodology", f"{data['methodology']['code']} ({data['methodology']['status']})"]])
    doc.h2("Eligibility gates")
    gates_chart(doc, data)
    doc.table(["Gate", "Status", "Condition / due"], [[g["code"] + " " + g["name"], g["status"].title(),
                                                    (g["condition"] + (f" (by {g['due']})" if g["due"] else "")).strip()] for g in data["gates"]])
    doc.h2("Key risks")
    gaps = c.get("open_critical_gaps", [])
    doc.bullets([f"Critical gap open: {g}" for g in gaps] or ["No critical gaps are open."])
    doc.h2("Top findings")
    doc.bullets([f"{x['title']}: {x['implication'] or x['symptom']}" for x in data.get("findings", [])[:4]] or ["No findings recorded."])
    envelope_section(doc, data)
    if (data.get("market") or {}).get("scope") == "hub":
        hub_market_section(doc, data)
    doc.h2("Conditions precedent")
    cond = [g for g in data["gates"] if g["status"] == "conditional"]
    doc.bullets([f"{g['code']}: {g['condition']}" for g in cond] or ["None recorded."])
    limitations(doc, data)
    return doc



def robustness(doc, data):
    """Could the indicators not yet scored change the verdict? Reads the sensitivity test stored in the snapshot."""
    c = data["calc"]
    sv = c.get("sensitivity")
    pcg = c.get("provisional_critical_gaps") or []
    if not sv and not pcg:
        return
    doc.h1("How firm is this rating?")
    if sv and not sv.get("meaningful", True):
        doc.p(f"{len(sv['unscored'])} indicators (about {f(float(sv['weight_share'] or 0) * 100)}% of the weight) are not yet scored, too many for a what-if test to mean anything. "
              "The classification is suppressed until at least 80% of the weight is scored.")
    elif sv:
        share = float(sv["weight_share"] or 0) * 100
        lo, hi = float(sv["range"][0]), float(sv["range"][1])
        n = len(sv["unscored"])
        verdict = (f"The classification ({sv['baseline_class']}) does not change however the remaining evidence turns out."
                   if sv["holds"] else "The classification could change depending on how the remaining indicators score, so treat it as provisional.")
        doc.callout(f"{n} indicator{'s' if n != 1 else ''} (about {f(share)}% of the weight) are not yet scored. If they all scored between level 0 "
                    f"and level 5, the index would sit between {f(lo)} and {f(hi)}. {verdict}", "good" if sv["holds"] else "warn", "Sensitivity test")
        doc.table(["If every unscored indicator scored", "Index would be", "Classification"],
                  [[f"Level {x['level']}", f(x["ehi"]), x["class"]] for x in sv["scenarios"]])
        doc.note("Not yet scored: " + ", ".join(sv["unscored"][:12]) + (f" and {len(sv['unscored']) - 12} more" if len(sv["unscored"]) > 12 else "") + ". Arithmetic only: caps for open critical gaps are a separate rule.")
    if pcg:
        doc.callout("Critical indicators scored 0 or 1 on Grade C (self-declared) evidence: " + ", ".join(pcg) +
                    ". They do not yet trigger the cap, which needs Grade A or B evidence, but they should be confirmed first.", "warn", "Provisional critical gaps")


def movement_section(doc, data):
    m = data.get("movement")
    if not m:
        return
    b = m["baseline"]
    doc.h1("What has changed since the previous assessment")
    d = m.get("delta")
    word = "unchanged" if d == 0 else (f"up {f(abs(d))} points" if d and d > 0 else f"down {f(abs(d))} points" if d else "not comparable")
    doc.callout(f"The Enterprise Health Index moved from {f(m['ehi_before'])} to {f(m['ehi_now'])}: {word}. Compared with {b['label'].lower()} ({b['reference']}).",
                "good" if d and d > 0 else "bad" if d and d < 0 else "info", "Movement")
    sm = m["summary"]
    doc.p(f"{sm['up']} indicator{'s' if sm['up'] != 1 else ''} improved, {sm['down']} fell, {sm['newly_scored']} were scored for the first time"
          + (f", and {sm['grade_changed']} changed evidence grade" if sm["grade_changed"] else "") + ".")
    doc.table(["Business area", "Before", "Now", "Change"],
              [[dname(x["code"], data), f(x["before"]) if x["before"] is not None else "—", f(x["now"]) if x["now"] is not None else "—",
                ("—" if x["delta"] is None else f"{x['delta']:+.1f}")] for x in m["domains"]])
    if m["changes"]:
        doc.h2("Indicators that moved")
        doc.table(["Indicator", "Before", "Now", "Movement", "Evidence grade"],
                  [[x["code"] + (" ▲" if x["critical"] else ""), "—" if x["before"] is None else x["before"], "—" if x["now"] is None else x["now"],
                    x["direction"], f"{x['grade_before'] or '—'} > {x['grade_now'] or '—'}"] for x in m["changes"]])


def qualitative_section(doc, data):
    """Qualitative diagnostic: the evidence base, which sources carry each theme, how the themes test the numbers, contradictions."""
    ql = data.get("qualitative")
    if not ql or not (ql["themes"] or ql["triangulation"] or ql["contradictions"]):
        return
    doc.h1("Qualitative diagnostic")
    src, th = ql["sources"], ql["themes"]
    doc.p("The numbers say what is happening; the narrative evidence says why. Each theme emerged from the material and is counted as robust when at least "
          f"{ql['robust_needed']} of the {len(src)} sources carry it ({round(ql['robust_share'] * 100)}%). Quotations are short and attributed by role only."
          + (f" {ql['robust']} of {len(th)} themes are robust." if th else ""))
    if src:
        doc.h2("Evidence base")
        doc.table(["Source", "Kind", "Date", "Entries"], [[x["name"], x["kind_label"], x["dated"] or "—", str(x["entries"]) if x["entries"] is not None else "—"] for x in src])
    if th and src:
        doc.exhibit("Which sources carry each theme", "✓ means the theme appears in that source. A theme carried by too few sources is not yet robust.")
        doc.table(["Theme"] + [x["name"] for x in src] + ["Sources", "Robust"],
                  [[f"{t['code']} {t['title']}"] + ["✓" if x["id"] in t["sources"] else "" for x in src] +
                   [f"{t['carried_by']}/{len(src)}", "Yes" if t["robust"] else "No"] for t in th])
    quoted = [t for t in th if t["quotes"]]
    if quoted:
        doc.h2("In their words")
        for t in quoted:
            doc.p(f"{t['code']} {t['title']}")
            for q in t["quotes"][:3]:
                doc.p("“" + q["text"] + "”" + (f" — {q['attributed_to']}" if q["attributed_to"] else ""))
    tri = ql["triangulation"]
    if tri:
        v = ql["verdicts"]
        doc.h2("How the narrative tests the numbers")
        doc.p(f"The narrative evidence confirms {v['confirms']}, explains {v['explains']} and qualifies {v['qualifies']} findings"
              + (f"; it contradicts {v['contradicts']}." if v["contradicts"] else "; it contradicts none."))
        doc.table(["Finding", "Themes", "Verdict", "What the narrative adds"],
                  [[x["finding"] + (f" ({', '.join(x['indicator_codes'])})" if x["indicator_codes"] else ""), ", ".join(x["theme_codes"]) or "—",
                    x["verdict_label"], x["adds"] or "—"] for x in tri])
    cn = ql["contradictions"]
    if cn:
        doc.h2("Contradictions and blind spots")
        doc.p(f"{len(cn)} places where what was said and what the record shows diverge; {ql['unresolved']} still to resolve.")
        doc.table(["Topic", "What was said", "What the record shows", "Reading", "Status"],
                  [[c["topic"], c["said"] + (f" ({c['said_source']})" if c["said_source"] else ""),
                    c["record"] + (f" ({c['record_source']})" if c["record_source"] else ""), c["reading"] or "—",
                    "Resolved" if c["resolved"] else "To resolve"] for c in cn])


def _plate_image(p):
    """The stored photo, scaled down and re-encoded as JPEG. Re-encoding drops EXIF data, which can carry the GPS position and
    the camera owner. None when the file is gone, is not an image, has changed since the snapshot, or is no longer fit to print
    (access tightened or scan status changed after approval): a report rebuilt from an old snapshot must not print it."""
    import hashlib
    import io

    from django.core.files.storage import default_storage
    from PIL import Image, ImageOps

    try:
        if p.get("id") is not None:
            from apps.assessments.models import Evidence
            from apps.assessments.services import plate_problem

            ev = Evidence.objects.filter(pk=p["id"]).first()
            if ev is None or not ev.plate or plate_problem(ev):
                return None
        with default_storage.open(p["file_path"]) as fh:
            raw = fh.read()
        if p.get("sha256") and hashlib.sha256(raw).hexdigest() != p["sha256"]:
            return None
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
        im.thumbnail((1000, 1000))
        out = io.BytesIO()
        im.convert("RGB").save(out, format="JPEG", quality=82)
        return out.getvalue()
    except Exception:
        return None


def photo_plates_section(doc, data):
    """Photographs the assessment team chose to show. Only open images with a caption reach the snapshot."""
    rows = data.get("plates") or []
    if not rows:
        return
    doc.h1("Photographic plates")
    doc.p("Photographs taken or collected during the assessment. Only images marked open are shown, and the assessment team chose "
          "each one as showing no identifiable person. No position data is printed.")
    missing = []
    for n, p in enumerate(rows, 1):
        jpg = _plate_image(p)
        if jpg is None:
            missing.append(p["title"])
            continue
        meta = " · ".join(x for x in (p["location"], p["date"], ("Source: " + p["source"]) if p["source"] else "") if x)
        doc.blocks.append({"t": "plate", "jpg": jpg, "caption": f"Plate {n}. {p['caption']}", "sub": meta})
    if missing:
        doc.p("The image file could not be read for: " + ", ".join(missing) + ".")


def _context_line(doc, c):
    if not c:
        return
    bits = []
    if c["population"] is not None:
        bits.append(f"{c['population']:,} people")
    if c["households"] is not None:
        bits.append(f"{c['households']:,} households" + (f" ({c['persons_per_household']:g} people each)" if c["persons_per_household"] else ""))
    if c["poverty_pct"] is not None:
        bits.append(f"{c['poverty_pct']:g}% of people living in poverty")
    line = f"{c['area']}: " + ", ".join(bits) + "."
    if c["kg_per_person_year"] is not None:
        line += f" The generation estimate works out at {c['kg_per_person_year']:g} kg per person a year."
    doc.p(line + (f" Source: {c['source']}." if c["source"] else " The source of these figures was not recorded."))


def hub_market_section(doc, data):
    """Market and economics for an enterprise's own site: distance to a buyer, what the area generates, what a trip costs
    and what monthly load covers the costs. Every figure is the entered assumption worked through; nothing is a forecast."""
    m = data["market"]
    mo = m["model"]
    doc.h1("Market and economics")
    for r in m["rows"]:
        doc.h2(r["name"] + (f" ({r['municipality']})" if r["municipality"] else ""))
        e = r["economics"]
        if not r["located"]:
            doc.p("This site has no recorded position, so its distance to a buyer could not be measured.")
        elif r["km"] is not None:
            doc.p(f"The nearest specialist buyer on the register is {r['nearest']}, an estimated {r['km']} km by road "
                  f"({'near' if r['band'] == 'near' else 'a middle distance' if r['band'] == 'mid' else 'far'}; the limits are {m['near_km']} and {m['far_km']} km).")
        else:
            doc.p("No specialist buyer with a recorded position is on the register, so no distance could be measured." +
                  (f" The nearest buyer of any kind is {r['nearest_any']}, about {r['km_any']} km away." if r["nearest_any"] else ""))
        if e["supply"]:
            doc.p(f"The area generates an estimated {e['generation_t_year']:,.0f} tonnes a year" + (f" ({e['generation_basis']})" if e["generation_basis"] else "") +
                  ". Generated material is not contracted supply: the rows below show what a site would handle at each capture rate.")
            _context_line(doc, r.get("context"))
            prices = [g["price"] for g in e["supply"][0]["gross"]]
            doc.table(["Capture", "Tonnes a year", "Tonnes a month"] + [f"Sales a month at R{p:g}/kg" for p in prices],
                      [[f"{x['pct']:g}%", f"{x['tonnes_year']:,.2f}", f"{x['tonnes_month']:,.2f}"] + [_rand(g["amount"]) for g in x["gross"]] for x in e["supply"]])
        elif r["municipality"]:
            doc.p("No supply estimate matches this site's municipality, so capture scenarios are not shown.")
        if e["trip_cost"] is not None:
            doc.p(f"A round trip of {r['km'] * 2} km at R{float(mo['cost_per_km']):,.2f} a km costs about {_rand(e['trip_cost'])}. The cost per kilogram falls as the load grows:")
            doc.table(["Load (kg)", "Transport cost per kg"], [[f"{x['kg']:,}", f"R{x['per_kg']:,.2f}"] for x in e["loads"]])
        elif mo["cost_per_km"] and r["km"] is None:
            doc.p("Transport is not costed because no distance to a specialist buyer could be measured.")
        if e["break_even"]:
            doc.p("Monthly load that covers the target income and running costs entered" +
                  (f", plus {float(mo['trips_per_month'] or 1):g} trip(s) a month" if e["includes_transport"] else ", before any transport") +
                  (f", with material bought at R{float(mo['purchase_price_per_kg']):,.2f}/kg" if mo.get("purchase_price_per_kg") else ", with material obtained free") + ":")
            doc.table(["Selling price (R/kg)", "Break-even load (kg a month)"],
                      [[f"{b['price']:,.2f}", f"{b['kg']:,.0f}" if b["kg"] else "Never: the price does not exceed the cost of the material"] for b in e["break_even"]])
            if e["ratio"] is not None:
                doc.p(f"At a {float(mo['capture_pct']):g}% capture rate the area supplies {e['ratio']:g} times the break-even load" +
                      (" (a ratio below 1 means the area cannot supply enough)." if e["ratio"] < 1 else "."))
        a = e["ambition"]
        if a and a["times_reference"] is not None:
            doc.p(f"The ambition entered, {_rand(mo['target_income_monthly'])} a month from {float(mo['target_volume_kg_monthly']):,.0f} kg, implies R{a['implied_price']:,.2f} for every kilogram, "
                  f"{a['times_reference']:g} times the reference price of R{a['reference_price']:,.2f}. At the reference price, {a['kg_needed']:,.0f} kg a month would be needed.")
    if mo.get("price_source"):
        doc.note("Price source: " + mo["price_source"])
    doc.h2("Limits")
    for lim in m["limits"] + ["Capture rates, prices and costs are assumptions entered for this assessment; they are scenarios, not forecasts."]:
        doc.p(lim)


def market_section(doc, data):
    """Market mapping: distance to buyers, supply, break-even. Absent when no sites are registered."""
    m = data.get("market")
    if not m:
        return
    if m.get("scope") == "hub":
        return hub_market_section(doc, data)
    c, rows = m["counts"], m["rows"]
    located = [r for r in rows if r["located"]]
    doc.h1("Market mapping")
    near, far = m["near_km"], m["far_km"]
    doc.p(f"{len(located)} of {len(rows)} sites have a recorded position and {m['buyers']['specialist']} specialist buyers are on the register "
          f"({m['buyers']['total']} buyers of all kinds). {c['near']} sites are within {near} km of a specialist buyer, {c['mid']} are {near} to {far} km away "
          f"and {c['far']} are further than {far} km." + (f" {c['no_buyer']} sites cannot be measured because no specialist buyer has a recorded position." if c["no_buyer"] else "")
          + (f" {c['not_located']} sites have no recorded position." if c["not_located"] else ""))
    meas = sorted([r for r in located if r["km"] is not None], key=lambda r: r["km"])
    if meas:
        doc.exhibit("Distance to the nearest specialist buyer", "Estimated road distance; bars are coloured by how near the buyer is.")
        doc.figure(charts.distance_bars([(r["name"], r["km"]) for r in meas], near, far))
    if located:
        doc.figure(charts.site_map([(r["name"], r["lat"], r["lon"]) for r in located],
                                   [(b["name"], b["lat"], b["lon"]) for b in data.get("market_buyers", []) if b.get("lat") is not None]),
                   "Schematic positions without boundaries; sites are circles and buyers are triangles.")
    bd = m["buyers"]["by_district"]
    if bd:
        kinds = [k for k in m["buyers"]["kinds"] if any(r[k["code"]] for r in bd)]
        doc.h2("Buyers by district")
        doc.table(["District"] + [k["label"] for k in kinds], [[r["district"]] + [str(r[k["code"]]) for k in kinds] for r in bd])
    if m["need_t_month"] is not None:
        doc.h2("Supply and break-even")
        mo = m["model"]
        doc.p(f"At a price of R{float(mo['price_per_kg']):,.2f} a kilogram, a site must handle about {m['need_t_month']:g} tonnes a month to cover the target income "
              f"and running costs entered. " + (f"At a capture rate of {float(mo['capture_pct']):g}% of what its area generates, {m['enough_supply']} of {m['supply_tested']} "
              "sites with a supply estimate have enough material within reach." if m["supply_tested"] else "No site could be tested for supply because no area estimate matches a site's municipality."))
        seen = set()
        for r in rows:
            c = r.get("context")
            if c and c["area"] not in seen:
                seen.add(c["area"])
                _context_line(doc, c)
        t = [r for r in rows if r["supply_t_month"] is not None]
        if t:
            doc.table(["Site", "Municipality", "Collectable a month (t)", "Needed a month (t)", "Enough"],
                      [[r["name"], r["municipality"] or "—", f"{r['supply_t_month']:g}", f"{r['need_t_month']:g}", "Yes" if r["enough_supply"] else "No"] for r in t])
        if mo.get("price_source"):
            doc.note("Price source: " + mo["price_source"])
    doc.h2("Limits")
    for lim in m["limits"]:
        doc.p(lim)
    g = m["geocode"]["grades"]
    if any(g.values()):
        doc.p(f"Site positions: {g['A']} at a street address (A), {g['B']} at a village or suburb (B), {g['C']} at the nearest town, about 10 km (C).")
    if m["buyers"]["unsourced"]:
        doc.p(f"{m['buyers']['unsourced']} buyers name no source.")


def _rand(v):
    v = float(v)
    if abs(v) >= 1_000_000:
        return f"R{v / 1_000_000:,.2f}m"
    if abs(v) >= 10_000:
        return f"R{v / 1000:,.0f}k"
    return f"R{v:,.0f}"


def envelope_section(doc, data):
    """The proposed support envelope; absent when no action carries a budget."""
    e = data.get("envelope")
    if not e or not e["priced"]:
        return
    doc.h1("Proposed support envelope")
    doc.p(f"Total {_rand(e['total'])} across {e['priced']} approved actions. This is a proposed service and resource envelope for the funder to "
          "approve, not a cash grant. Amounts are planning budgets until quotations are obtained and eligibility is verified.")
    doc.table(["Funding line", "Actions", "Amount", "Released against evidence"],
              [[r["line"], r["actions"], _rand(r["amount"]), _rand(r["conditional"]) if float(r["conditional"]) else "No condition"]
               for r in e["lines"]] + [["Total", e["priced"], _rand(e["total"]), _rand(e["conditional"])]])
    if e.get("requested") is not None:
        diff = float(e["against_request"])
        doc.p(f"The client asked for {_rand(e['requested'])}. The envelope is {_rand(abs(diff))} "
              f"{'above' if diff > 0 else 'below' if diff < 0 else 'equal to'} the request." if diff else
              f"The client asked for {_rand(e['requested'])}; the envelope equals the request.")
    held = [i for i in e["items"] if i["release_condition"]]
    if held:
        doc.h2("Release conditions")
        doc.table(["Action", "Amount", "Released only when"], [[i["action"][:90], _rand(i["amount"]), i["release_condition"]] for i in held])
    if e["unpriced"]:
        doc.p(f"{e['unpriced']} approved actions carry no budget and are not included in the total.")


def spend_section(doc, data):
    """Where the money went and what it cost per unit of result; absent when no spend was recorded."""
    sp = data.get("spend")
    if not sp:
        return
    ph, q = sp["phase"], sp["quality"]
    doc.h1("Spend and unit costs")
    bits = [f"{label} {_rand(ph[k])}" for k, label in (("budget", "approved budget"), ("spent", "spent"), ("committed", "committed"), ("uncommitted", "uncommitted"))
            if float(ph[k])]
    doc.p("Recorded money: " + "; ".join(bits) + "." + (f" Spent so far is {sp['burn_rate']:g}% of the approved budget." if sp.get("burn_rate") is not None else ""))
    if sp["shares"] and float(ph["spent"]):
        pal = [charts.NAVY, charts.BLUE, charts.SKY, charts.GREY, "#6aa56e", "#e0b84a", "#d9822b"]
        doc.exhibit("Where the spend went", "Share of money spent by category; the amounts are in the table.")
        doc.figure(charts.donut([(x["category"], float(x["amount"]), pal[i % len(pal)]) for i, x in enumerate(sp["shares"])], _rand(ph["spent"])))
        doc.table(["Category", "Spent", "Share"], [[x["category"], _rand(x["amount"]), f"{x['share']:g}%" if x["share"] is not None else "—"] for x in sp["shares"]])
    rows = [u for u in sp["unit_costs"] if u["costs"]]
    if rows:
        doc.h2("Unit costs")
        names = sp["numerators"]
        doc.table(["Per ..."] + names + ["Count", "Count from"],
                  [[u["basis"] + (" (small base)" if u["small"] else "")] + [(_rand(u["costs"][n]) if n in u["costs"] else "—") for n in names] +
                   [str(u["count"]), u["source"] or "Not stated"] for u in rows])
        doc.note("A cost per unit divides the money by the count shown. Where the money also paid for system-level work, cost per unit is an upper bound on direct support, not a like-for-like benchmark.")
    notes = []
    if float(q["unverified_spent"]):
        notes.append(f"{_rand(q['unverified_spent'])} of the spend is not yet backed by disbursement or bank records seen by the assessors.")
    if float(q["assumed_spent"]):
        notes.append(f"{_rand(q['assumed_spent'])} of the spend rests on an assumed split rather than a recorded amount.")
    if q["without_source"]:
        notes.append(f"{q['without_source']} of {q['lines']} lines name no source document.")
    if q["foreign"]:
        notes.append("Amounts in " + ", ".join(q["foreign"]) + " are converted to rand at the rate recorded on each line.")
    if notes:
        doc.h2("Limits on these figures")
        for n in notes:
            doc.p(n)


def compliance_section(doc, data):
    """Per-site compliance tracker: each site's authorisations, what gates it, how it has moved, and what is stuck."""
    t = data.get("compliance")
    if not t or not t.get("rows"):
        return
    short = {"granted": "Granted", "not_required": "Not required", "applied": "Applied", "not_started": "Not started",
             "unknown": "Not documented", "refused": "Refused", "expired": "Expired"}
    traj = {"progressed": "Progressed", "no_movement": "No movement", "regressed": "Regressed", "unknown": "First reading"}
    acts = {"planned": "Planned", "equipped": "Equipped", "trading": "Trading", "paused": "Paused", "closed": "Closed"}
    doc.h1("Site compliance tracker")
    c = t["trajectory"]
    doc.p("Each site follows its own sequence of authorisations, so the tracker records where each one stands, what is holding up the next step, "
          f"and how the position has moved between readings. Of {len(t['rows'])} sites: {c['progressed']} progressed, {c['no_movement']} did not move, "
          f"{c['regressed']} went backwards and {c['unknown']} have only one reading so far.")
    if t["operating_unauthorised"]:
        doc.callout("Trading without every authorisation: " + ", ".join(t["operating_unauthorised"]) + ".", "bad", "Operating without authorisation")
    if t["stuck"]:
        doc.callout(f"Blocked for {t['stuck_days']} days or more with the same primary blocker: " + ", ".join(t["stuck"]) + ".", "bad", "Stuck cases")
    if t["expiring"]:
        doc.p("Authorisations expired or expiring within 90 days: " + "; ".join(
            f"{e['site']} ({e['label']}, {e['expires']}{', expired' if e['days'] < 0 else ''})" for e in t["expiring"]) + ".")
    heads = ["Site"] + [a["label"] for a in t["authorisations"]] + ["Gating issue", "Primary blocker", "Movement", "Status"]
    doc.table(heads, [[r["name"] + (f" ({r['district']})" if r["district"] else "")] +
                      [short.get(r["authorisations"][a["code"]]["status"], "—") for a in t["authorisations"]] +
                      [r["gating_issue"] or "—", r["primary_blocker_label"] or "—", traj[r["trajectory"]], acts.get(r["activity"], r["activity"])]
                      for r in t["rows"]])
    if t["blockers"]:
        doc.h2("What is blocking sites")
        doc.table(["Primary blocker", "Sites"], [[b["label"], str(b["sites"])] for b in t["blockers"]])
    nxt = [r for r in t["rows"] if r["next_step"]]
    if nxt:
        doc.h2("Next step at each site")
        doc.table(["Site", "Next authorisation", "Held up by"], [[r["name"], r["next_step"], r["gating_issue"] or r["primary_blocker_label"] or "—"] for r in nxt])


def roadmap_section(doc, data):
    """Recovery trajectory (what-if index after each tranche of work) and the dated roadmap. Absent when there is nothing to show."""
    import datetime as dt

    rm = data.get("roadmap")
    if not rm or (not rm.get("windows") and len(rm.get("scenarios") or []) < 2):
        return
    doc.h1("Recovery trajectory and roadmap")
    steps = [x for x in rm.get("scenarios", []) if x.get("available")]
    if len(steps) >= 2:
        nb = rm.get("next_band")
        doc.exhibit("The projected index after each tranche of interventions",
                    "Each bar assumes the interventions in that tranche reach their stated success measure and move their indicator to the target level.")
        doc.figure(charts.trajectory([(x["label"], x["ehi"]) for x in steps], nb["lower"] if nb else None,
                                     f"{nb['name']} starts at {nb['lower']:g}" if nb else ""))
        doc.table(["Scenario", "Index", "Classification", "Change", "Indicators moved"],
                  [[x["label"], f"{x['ehi']:g}", x["class"], f"{x['delta']:+g}" if x["delta"] else "—", str(x["moves"]) if x["moves"] else "—"] for x in steps])
        if nb:
            lv = nb.get("levels_needed")
            doc.p(f"The next band, {nb['name']}, starts at {nb['lower']:g}. " +
                  (f"Reaching it needs roughly {lv} further maturity levels across the indicators, taken where each adds most to the index." if lv
                   else "It cannot be reached by raising scored indicators alone."))
        doc.note("Scenario scores are what-ifs on the same basis as the index. They are approximate and are not forecasts.")
    wins = rm.get("windows") or []
    if wins:
        doc.h2("Roadmap")
        def d(s):
            return dt.date.fromisoformat(s) if s else None
        cps = [(c["title"], d(c["date"])) for c in rm.get("checkpoints", [])]
        doc.figure(charts.roadmap_gantt([((w["indicator"] + " " + w["action"])[:60], d(w["start"]), d(w["due"]), w["containment"]) for w in wins], cps),
                   "Proposed dates; red bars are containment actions; a diamond marks each due date.")
        doc.table(["Indicator", "Action", "Priority", "Start", "Due", "Owner"],
                  [[w["indicator"] or "—", w["action"], w["priority"] or "—", w["start"] or "—", w["due"] or "To be agreed", w["owner"] or "To be agreed"] for w in wins])
    cps = rm.get("checkpoints") or []
    if cps:
        doc.h2("Checkpoints")
        doc.table(["Checkpoint", "Date", "Interventions due by then", "Projected index"],
                  [[c["title"] + (f" ({c['note']})" if c["note"] else ""), c["date"], str(c["interventions"]),
                    f"{c['projected']['ehi']:g} ({c['projected']['class']})" if c.get("projected") else "—"] for c in cps])
        ms = [m for m in rm.get("measures") or [] if m.get("kind", "measure") == "measure"]
        if ms:
            doc.h2("Proposed targets by checkpoint")
            doc.table(["Measure", "Today"] + [c["title"] for c in cps],
                      [[m["name"], m["baseline"] or "—"] + [m["targets"].get(str(c["id"]), "—") for c in cps] for m in ms])


def milestones_section(doc, data):
    """Graduation criteria and activation stages, recorded as roadmap measures. Absent when none were entered."""
    ms = (data.get("roadmap") or {}).get("measures") or []
    grad = [m for m in ms if m.get("kind") == "graduation"]
    stages = [m for m in ms if m.get("kind") == "funnel"]
    if not grad and not stages:
        return
    doc.h1("Graduation and activation")
    if grad:
        done = sum(1 for m in grad if m["met"])
        doc.h2("Graduation criteria")
        doc.p(f"{done} of {len(grad)} criteria are met. Graduation is earned: support is withdrawn only when every criterion is met and evidenced.")
        doc.table(["Criterion", "Position today", "Status"],
                  [[(m["name"] + ": " if m["name"] else "") + m["criterion"], m["baseline"] or "Not recorded",
                    "Met" + (f" on {m['met_on']}" if m["met_on"] else "") if m["met"] else "Not yet met"] for m in grad])
    if stages:
        doc.h2("Activation stages")
        rows, top = [], stages[0]["count"]
        for i, m in enumerate(stages):
            share = ""
            if m["nested"] and i and stages[i - 1]["count"]:
                share = f"{m['count'] / stages[i - 1]['count'] * 100:.0f}% of the stage before"
            rows.append([m["name"], str(m["count"]), "—" if m["goal"] is None else str(m["goal"]), share or "—"])
        doc.table(["Stage", "Now", "Goal", "Conversion"], rows)
        if not any(m["nested"] for m in stages):
            doc.note("These are separate measures and are not assumed to be steps of one funnel: a site counted at one stage need not be counted at another.")


def governance_section(doc, data):
    """The governance pack: design versus evidence, planned deliverables, cadence, and the decision sheet to sign."""
    g = data.get("governance")
    if not g or not any(g.get(k) for k in ("deliverable", "design_risk", "decision", "cadence", "stakeholder")):
        return
    doc.h1("Governance pack")
    sm = g["summary"]
    doc.p("What the design promised against what the evidence shows, the rhythm of oversight, and the decisions the client is asked to take. "
          f"{sm['design_risk']['settled']} of {sm['design_risk']['total']} design risks have their mitigation in place; "
          f"{sm['deliverable']['settled']} of {sm['deliverable']['total']} planned deliverables are evidenced as delivered; "
          f"{sm['decision']['settled']} of {sm['decision']['total']} decisions are taken.")
    if g["design_risk"]:
        doc.h2("Design risks against the evidence")
        doc.table(["Risk", "Planned rating", "Mitigation promised", "What the evidence shows", "Status"],
                  [[x["title"], x["reference"] or "—", x["detail"] or "—", x["evidence_note"] or "—", x["status_label"]] for x in g["design_risk"]])
    if g["deliverable"]:
        doc.h2("Planned deliverables")
        doc.table(["#", "Deliverable", "Evidence supplied", "Status"],
                  [[str(i), x["title"], x["evidence_note"] or "None supplied", x["status_label"]] for i, x in enumerate(g["deliverable"], 1)])
    if g["cadence"]:
        doc.h2("Governance cadence")
        doc.table(["How often", "Forum", "What happens", "Status"],
                  [[x["reference"] or "—", x["owner"] or "—", x["title"] + (": " + x["detail"] if x["detail"] else ""), x["status_label"]] for x in g["cadence"]])
    sts = g.get("stakeholder") or []
    if sts:
        doc.h2("Stakeholders and responsibilities")
        sm2 = g["summary"].get("stakeholder", {"settled": 0, "total": len(sts)})
        doc.p(f"{sm2['settled']} of {sm2['total']} stakeholders have committed in writing. R = does the work, A = accountable, C = consulted, I = informed.")
        doc.table(["Stakeholder", "Type", "What they are responsible for", "Position", "Status"],
                  [[x["title"], x["reference"] or "—",
                    "; ".join(f"{r['action']} ({r['role']})" for r in x["responsibilities"]) or (x["detail"] or "—"),
                    x["evidence_note"] or "—", x["status_label"]] for x in sts])
        active = [x for x in sts if x["status"] != "withdrawn" and x["responsibilities"]]
        actions = sorted({r["action"] for x in active for r in x["responsibilities"]})
        if actions and len(active) <= 6:
            doc.table(["Action"] + [x["title"] for x in active],
                      [[a] + [next((r["role"] for r in x["responsibilities"] if r["action"] == a), "—") for x in active] for a in actions])
        for gp in g.get("responsibility_gaps") or []:
            doc.p(f"{gp['action']}: {gp['problem'].lower()}" + (f" ({', '.join(gp['accountable'])})." if gp["accountable"] else "."))
    if g["decision"]:
        doc.h2("Decision sheet")
        doc.p("For completion at the review meeting. Each decision links to the indicators or gates it affects, so its effect on the rating can be traced.")
        doc.table(["#", "Decision", "Links to", "Outcome", "Decided"],
                  [[str(i), x["title"] + (": " + x["detail"] if x["detail"] else ""), x["reference"] or "—",
                    x["status_label"] if x["status"] != "pending" else "☐ Approve  ☐ Amend  ☐ Defer", x["decided_on"] or "—"]
                   for i, x in enumerate(g["decision"], 1)])
        doc.p("Name and designation: ____________________    Signature: ____________________    Date: ____________")


def programme_score_section(doc, data):
    ps = data.get("programme_score")
    if not ps:
        return
    doc.h1("Programme index")
    if not ps.get("available"):
        doc.p("The programme index is not yet available. " + ps.get("reason", ""))
        return
    mix = ps["mix"]
    doc.callout(f"Programme index {ps['index']} out of 100: {ps['class']}.", "bad" if ps["capped"] else "info", "Programme index")
    doc.p(f"The index blends the maturity index ({mix['maturity']}%) with the site index ({mix['sites']}%). The maturity index itself is unchanged.")
    sp = ps["site_parts"]
    doc.table(["Part", "Value out of 100"],
              [["Maturity index", str(ps["maturity"])], ["Site index", str(ps["site_index"])],
               ["Sites holding every authorisation", str(sp["authorised"])], ["Sites trading", str(sp["trading"])],
               ["Sites with no outstanding barrier", str(sp["barrier_free"])]])
    for n in ps["notes"]:
        doc.p(n)


def site_register_section(doc, data):
    """Programme Edition: where the programme actually stands site by site. Absent for enterprise assessments."""
    r, rows = data.get("site_rollup"), data.get("programme_sites") or []
    if not r:
        return
    programme_score_section(doc, data)
    doc.h1("Programme sites")
    doc.p(f"{r['total']} host sites are registered: {r['equipped']} equipped, {r['trading']} trading, {r['authorised']} holding every "
          f"authorisation they need, and {r['inspected']} inspected by the assessment team.")
    if r["trading_without_authorisation"]:
        doc.callout("Trading without every authorisation: " + ", ".join(r["trading_without_authorisation"]) +
                    ". Operators should regularise these sites before the programme extends them further.", "bad", "Sites to regularise")
    a = r["auth_granted"]
    doc.table(["Authorisation", "Sites holding it or not requiring it"],
              [[x["label"], f"{x['sites']} of {r['total']}"] for x in a])
    if r["barriers"]:
        doc.h2("What is holding sites back")
        doc.table(["Barrier", "Sites affected"], [[b["label"], str(b["sites"])] for b in r["barriers"]])
    doc.h2("By district")
    doc.table(["District", "Sites", "Fully authorised", "Trading"],
              [[d["district"], str(d["sites"]), str(d["authorised"]), str(d["trading"])] for d in r["districts"]])
    names = {"planned": "Planned", "equipped": "Equipped", "trading": "Trading", "paused": "Paused", "closed": "Closed"}
    doc.h2("Site register")
    doc.table(["Site", "District", "Status", "Authorisations", "Inspected"],
              [[x["name"], x["district"] or "—", names.get(x["activity"], x["activity"]),
                "Complete" if x["authorised"] else "Incomplete", "Yes" if x["inspected"] else "No"] for x in rows])
    linked = [x for x in rows if x.get("enterprise")]
    if linked:
        doc.h2("Enterprise assessments of the hubs")
        doc.p(f"{len(linked)} of {r['total']} sites have been assessed as enterprises in their own right. Each result below is that "
              "enterprise's own maturity classification, shown beside the site it runs, and is not part of the programme index.")
        doc.table(["Site", "Enterprise assessment", "Classification", "EHI", "Open critical gaps"],
                  [[x["name"], x["enterprise"]["name"] + (" (name differs from the site: confirm the link)" if x["enterprise"]["name_mismatch"] else ""),
                    x["enterprise"]["headline"] or ("Not yet shown" if x["enterprise"].get("approved", True) else "Not yet approved"), f(x["enterprise"]["ehi"]) if x["enterprise"]["ehi"] is not None else "n/a",
                    ", ".join(x["enterprise"]["open_critical_gaps"]) or "None"] for x in linked])
        unlinked = [x["name"] for x in rows if not x.get("enterprise")]
        if unlinked:
            doc.p("No enterprise assessment is linked for: " + ", ".join(unlinked) + ".")


def programme_context_section(doc, data):
    """Enterprise assessments: how the programme or programmes this business's site belongs to see it. Absent when none is linked."""
    rows = data.get("programme_context") or []
    if not rows:
        return
    doc.h1("Programme context")
    doc.p("This business runs a host site of a wider programme. The programme's own register shows where that site stands; "
          "it is reported here so the enterprise findings can be read against it.")
    doc.table(["Programme", "Site", "Status", "Authorisations"],
              [[x["programme"], x["site"], x["activity"].title(),
                "Complete" if x["authorised"] else "Missing: " + (", ".join(x["missing_authorisations"]) or "see register")] for x in rows])


def authored_risks_section(doc, data):
    rows = data.get("authored_risks") or []
    if not rows:
        return
    doc.h1("Risks added by the assessment team")
    doc.p("These risks were recorded by the assessors from findings that a maturity score alone does not show. They are rated the same way: likelihood x impact, each 1 to 5.")
    doc.table(["Risk", "Rating", "What to do now", "Owner", "Due", "Status"],
              [[r["title"] + (f" ({r['indicator_code']})" if r["indicator_code"] else ""), f"{r['level']} ({r['likelihood']} x {r['impact']} = {r['score']})",
                r["containment"] or r["mitigation"] or "To be agreed", r["owner"] or "Client to confirm",
                (r["due_date"] + (" (overdue)" if r.get("overdue") else "")) if r["due_date"] else "To be agreed", r["status"].replace("mitigating", "being mitigated")]
               for r in rows])


def evidence_requests_section(doc, data, heading="Evidence still required"):
    rows = [r for r in (data.get("evidence_requests") or [])]
    if not rows:
        return
    doc.h2(heading)
    doc.p("What is still needed to firm up the rating, who should supply it, and which indicators it would settle.")
    doc.table(["Needed", "From", "Due", "Would settle", "Status"],
              [[r["description"], r["requested_from"] or "To be agreed", r["due_date"] or "To be agreed",
                ", ".join(r["indicator_codes"]) or "—", {"open": "Outstanding", "received": "Received", "waived": "Not needed"}[r["status"]]] for r in rows])


def assumptions_section(doc, data):
    c = data["calc"]
    doc.h2("Assumptions and limitations")
    items = ["Scores are maturity levels 0 to 5 against written anchors. Evidence is graded A to D; Grade D means no usable evidence and is never scored as zero.",
             "An area's score covers only the indicators actually scored; the share of the area assessed is its coverage. Coverage under 80%, or an unassessed critical indicator, suppresses the headline classification.",
             "Critical indicators scored 0 or 1 on Grade A or B evidence cap the classification at Vulnerable; the index itself is never altered by the cap.",
             "Likelihood and impact in the risk register come from the maturity score and the indicator's weight; risks added by assessors are the assessors' judgement.",
             "Priorities use the Intervention Priority Score from seven weighted criteria; owners and dates are suggestions until the client confirms them."]
    if c.get("rating_status") == "provisional":
        items.append("This rating is provisional: some indicators lack Grade A or B evidence or a score.")
    for lim in data.get("limitations") or []:
        items.append(lim)
    doc.bullets(items)


def full_report(data, draft):
    doc = Doc("Full Diagnostic Report", data["engagement"]["client"], data, draft)
    c, e = data["calc"], data["engagement"]
    doc.h1("Executive summary")
    doc.callout(conclusion(data), "bad" if c.get("open_critical_gaps") else "info", "Conclusion")
    glance(doc, data)
    doc.table(["Measure", "Result"], [["Classification", headline(data)], ["EHI", f(c.get("ehi"))],
                                      ["Coverage", f"{f(float(c['coverage']) * 100)}%" if c.get("coverage") else "n/a"],
                                      *([] if _risk_only(data) else [["FRI / status", f"{f(c.get('fri'))} / {c.get('fri_status')}"]]),
                                      ["Operational readiness", data.get("readiness", "n/a")]])
    doc.h2("Decisions required")
    doc.bullets([f"Approve containment for {g}" for g in c.get("open_critical_gaps", [])] or ["No urgent decisions."])
    distribution_charts(doc, data)
    doc.h1("Enterprise context and method")
    doc.table(["Item", "Detail"], [["Client", e["client"]], ["Reference", e["reference"]], ["Tier", e["tier"]],
                                   ["Segments", ", ".join(e["segments"]) or "n/a"], ["Size class", e["size_class"] or "n/a"],
                                   ["Period", f"{e['period_start']} to {e['period_end']}"],
                                   ["Methodology", data["methodology"]["code"]],
                                   ["Legal register", f"{sum(1 for x in data['legal_register'] if x['review_status'] == 'reviewed')} of "
                                                      f"{len(data['legal_register'])} entries reviewed"]])
    tr = data.get("trading")
    if tr:
        rows = [["Trading status", (tr["status_label"] or "Not recorded") + (f", {'confirmed by inspection' if tr['confirmed'] else 'reported by the owner'}" if tr["basis"] else "")
                 + (f" (as at {tr['as_at']})" if tr["as_at"] else "")]]
        if tr["months_recorded"]:
            rows.append(["Recorded sales", f"R{float(tr['revenue_total']):,.0f} over {tr['months_recorded']} month{'s' if tr['months_recorded'] != 1 else ''} with figures; "
                                           f"average R{float(tr['average_monthly']):,.0f} a month over the latest {tr['average_over']} with figures"])
        if tr["declared_turnover"]:
            rows.append(["Declared annual turnover", f"R{float(tr['declared_turnover']):,.0f}"])
        doc.table(["Trading", "Detail"], rows)
        for n in tr["notes"]:
            doc.p(n)
    doc.note("Scoring: 0–5 maturity per indicator with evidence grades A–D; missing is never zero; N/A needs approved rationale.")
    doc.h1("Licence-to-operate and safety")
    if not _risk_only(data):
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
    domain_rationale_section(doc, data)
    robustness(doc, data)
    movement_section(doc, data)
    site_register_section(doc, data)
    programme_context_section(doc, data)
    compliance_section(doc, data)
    spend_section(doc, data)
    market_section(doc, data)
    qualitative_section(doc, data)
    governance_section(doc, data)
    roadmap_section(doc, data)
    milestones_section(doc, data)
    photo_plates_section(doc, data)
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
    doc.table(["Priority", "Recommended action", "Rationale", "Suggested owner", "Suggested timing", "Stage", "How you will know it worked"],
              [[i["priority"] or "P1", i["action"], i["rationale"], i["owner"], i["due"], i["stage"], i["kpi"]] for i in ivs])
    doc.exhibit("Priorities cluster in the highest-risk items", "P1 items are containment actions and run first.")
    from collections import Counter

    doc.figure(charts.priority_bars(dict(Counter(i["priority"] or "P1" for i in ivs))))
    doc.h1("Transformation roadmap")
    doc.exhibit("Containment first, then capability, planning, resources and performance", "Longer-term items follow the approved sequencing rules.")
    doc.figure(charts.gantt([(i["action"], "30" if i["containment"] else ("60" if i["priority"] == "P2" else "90" if i["priority"] == "P3" else "long"), i["stage"])
                             for i in ivs][:14]))
    envelope_section(doc, data)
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


# ------------------------------------------------------------------ risk assessment report
LEVEL_ORDER = ["Critical", "High", "Medium", "Low"]


def _action_text(a):
    tag = {"intervention": "", "suggested": "Draft suggestion, not yet approved: ", "system": ""}.get(a["source"], "")
    if a["source"] == "intervention" and a["status"] == "proposed":
        tag = "Draft recommendation, not yet approved: "
    return tag + a["text"]


NO_ACTION = "Recommendation to be confirmed with your consultant"


def _actions(row, draft):
    """A final report carries only actions a consultant approved (plus evidence jobs); a draft also shows suggestions,
    each labelled as such. Anything else would hand a client unreviewed advice."""
    acts = row["actions"] if draft else [a for a in row["actions"] if a["source"] == "system" or
                                         (a["source"] == "intervention" and a["status"] == "approved")]
    return acts or [{"text": NO_ACTION, "owner": "", "due": "", "status": "", "source": "system", "kpi": ""}]


def risk_report(data, draft):
    """Problem -> risk -> gap -> corrective action, by business area. Every figure comes from the snapshot's risk register."""
    doc = Doc("Risk Assessment & Corrective Action Report", data["engagement"]["client"], data, draft)
    rk = data.get("risk")
    if not rk:
        doc.h1("Risk register not available")
        doc.p("This assessment was approved before the risk register existed. Re-open it and approve it again to include one.")
        return doc
    rows, summ = rk["rows"], rk["summary"]
    t = summ["total"]["counts"]
    dims = list(rk["dimension_names"].values())
    dim_codes = list(rk["dimension_names"])

    doc.h1("Executive summary")
    doc.callout(rk["headline"], "bad" if t["Critical"] else "warn" if t["High"] else "good", "Overall")
    tone = {"Critical": "bad", "High": "warn", "Medium": "warn", "Low": "good", "Not assessed": "neutral"}
    doc.kpis([{"label": lv, "value": t[lv], "sub": rk["timeframe"][lv], "tone": tone[lv]} for lv in LEVEL_ORDER + ["Not assessed"]])
    doc.table(["Risk level", "Indicators", "What it means", "Act within"],
              [[lv, t[lv], rk["meaning"][lv], rk["timeframe"][lv]] for lv in LEVEL_ORDER] +
              [["Not assessed", t["Not assessed"], rk["meaning"]["Not assessed"], rk["timeframe"]["Not assessed"]]])
    rated = sum(t[lv] for lv in LEVEL_ORDER)
    doc.exhibit(f"{t['Critical'] + t['High']} of {rated} rated indicators are critical or high risk",
                "Share of indicators at each risk level; indicators not yet assessed are shown separately and are not counted as low.")
    doc.figure(charts.donut([(lv, t[lv], charts.LEVEL_COLOURS[lv]) for lv in LEVEL_ORDER + ["Not assessed"]], "indicators"))
    crit = [r for r in rows if r["level"] == "Critical"]
    if crit:
        doc.h2("Decisions needed now")
        doc.bullets([f"{r['domain_name']} - {r['title']}: {_action_text(_actions(r, draft)[0])}" for r in crit[:6]])

    doc.h1("Where the risk sits")
    worst = sorted(summ["domains"].items(), key=lambda kv: (-(len(LEVEL_ORDER) - LEVEL_ORDER.index(kv[1]["level"])) if kv[1]["level"] in LEVEL_ORDER else 0,
                                                              -(kv[1]["counts"]["Critical"] * 10 + kv[1]["counts"]["High"])))
    doc.exhibit(f"{worst[0][1]['name']} carries the most risk" if worst else "Risk by business area",
                "Each cell is one indicator: the level, then its risk score (likelihood x impact). * marks critical indicators; ? means not assessed.")
    heat = {}
    for r in rows:
        heat.setdefault(r["domain"], {})[r["dimension"]] = r
    doc.figure(charts.risk_heatmap(
        [(summ["domains"][d]["name"], [((heat[d].get(c) or {}).get("level", "N/A"), (heat[d].get(c) or {}).get("risk"), bool((heat[d].get(c) or {}).get("critical")))
                                       for c in dim_codes]) for d in sorted(heat)], dims))
    doc.exhibit("How the risks are spread across business areas",
                "Number of indicators at each risk level, by business area; the longest red and orange bars mark where to start.")
    doc.figure(charts.risk_stack([(b["name"], b["counts"]) for _, b in sorted(summ["domains"].items())]))
    doc.table(["Business area", "Overall", "Critical", "High", "Medium", "Low", "Not assessed", "Average risk"],
              [[b["name"], b["level"], b["counts"]["Critical"], b["counts"]["High"], b["counts"]["Medium"], b["counts"]["Low"],
                b["counts"]["Not assessed"], "n/a" if b["average_risk"] is None else b["average_risk"]]
               for _, b in sorted(summ["domains"].items())])
    doc.note("An area takes the level of its worst indicator; the counts show how widespread the problem is.")

    by_code = {r["code"]: r for r in rows}
    doc.h1("The biggest risks")
    top = [by_code[c] for c in rk["top"] if c in by_code][:10]
    doc.table(["#", "Business area and practice", "Risk", "The problem today", "Gap (now > needed)"],
              [[n, f"{r['domain_name']}: {r['title']}", f"{r['level']} ({r['likelihood']} x {r['impact']} = {r['risk']})" + (" - low-confidence evidence" if r["confidence"] == "low" else ""),
                r["today"] or "No description", f"{r['score']} > {r['required']} ({r['gap']} level{'s' if r['gap'] != 1 else ''})"]
               for n, r in enumerate(top, 1)] or [["", "No rated risks", "", "", ""]])

    authored_risks_section(doc, data)
    doc.h1("Corrective action plan")
    doc.p("These are recommendations from SCM for your business to carry out. They are grouped by how soon they should start; "
          "the owner and timeframe are suggestions for you to confirm." +
          (" This is a draft: suggestions from our knowledge base are shown and labelled until a consultant approves them." if draft else ""))
    for lv in ["Critical", "High", "Medium"]:
        grp = [r for r in rows if r["level"] == lv]
        if not grp:
            continue
        doc.h2(f"{lv} risks: {rk['timeframe'][lv]}")
        trs = []
        for r in sorted(grp, key=lambda r: (-r["risk"], indicator_sort_key(r["code"]))):
            for n, a in enumerate(_actions(r, draft)):
                trs.append([f"{r['domain_name']}: {r['title']}" if n == 0 else "", r["today"] if n == 0 else "", _action_text(a),
                            a["owner"] or "Client to confirm", a["due"] or r["timeframe"], a["kpi"]])
        doc.table(["Practice", "Problem today", "Recommended corrective action", "Suggested owner", "Suggested timeframe",
                   "How you will know it worked"], trs)
    low = [r for r in rows if r["level"] == "Low" and (r["gap"] or 0) > 0]
    if low:
        doc.h2("Low risks that still fall short of the required level")
        doc.bullets([f"{r['domain_name']}: {r['title']} ({r['score']} against {r['required']})" for r in low])

    unk = [r for r in rows if r["level"] == "Not assessed"]
    weak = [r for r in rows if r["confidence"] == "low"]
    old = [r for r in rows if r.get("stale_evidence")]
    if unk or weak or old:
        doc.h1("Evidence gaps")
        if unk:
            doc.h2("Not yet assessed (risk unknown)")
            doc.bullets([f"{r['domain_name']}: {r['title']}" for r in unk])
        if weak:
            doc.h2("Rated on weak evidence (Grade C)")
            doc.bullets([f"{r['domain_name']}: {r['title']} ({r['level']})" for r in weak])
        if old:
            doc.h2("Rated on evidence more than a year old")
            doc.bullets([f"{r['domain_name']}: {r['title']} ({r['level']}); please send current records" for r in old])

    doc.h1("How the risk rating works")
    doc.bullets([rk["method"][k] for k in ("likelihood", "impact", "risk", "area", "gap", "unknown")])
    limitations(doc, data)
    return doc


def trace_lines(data):
    """The calculation trace in words: domain codes become plain names, and an empty trace is said, not left blank."""
    out = []
    for line in data["calc"].get("trace") or []:
        code, sep, rest = line.partition(":")
        out.append(f"{dname(code, data)}:{rest}" if sep and code in (data.get("domain_names") or {}) else line)
    return out or ["No calculation steps were recorded for this snapshot (approved before the trace was extended). Re-approve to include them."]


def domain_rationale_section(doc, data):
    """Each domain in turn: its score and coverage, then every indicator's score against target with the assessor's reasoning.
    Unscored indicators are listed as not yet scored, so a gap in the evidence is visible and never read as a zero."""
    inds = data.get("indicators") or []
    if not inds:
        return
    doc.h1("Domain by domain")
    doc.p("For each domain, the score given to every indicator, the target set for it, the grade of the evidence behind it and the reasoning. "
          "▲ marks a critical indicator.")
    calc_domains = data["calc"].get("domains", {})
    for code in sorted({i["domain"] for i in inds}, key=indicator_sort_key):
        rows = sorted([i for i in inds if i["domain"] == code], key=lambda i: indicator_sort_key(i["code"]))
        d = calc_domains.get(code) or {}
        score = d.get("score")
        scored = sum(1 for i in rows if i["score"] is not None and not i["na"])
        doc.h2(f"{code} {dname(code, data)}")
        doc.p((f"Domain score {f(score)} out of 100" if score is not None else "No domain score yet") +
              f"; {scored} of {len(rows)} indicators scored" + (f" ({f(float(d['coverage']) * 100)}% of the weight)." if d.get("coverage") not in (None, "") else "."))
        body = []
        for i in rows:
            if i["na"]:
                shown, why = "N/A", i.get("na_rationale") or "Not applicable; reason not recorded."
            elif i["score"] is None:
                shown, why = "Not scored", i.get("rationale") or "Evidence is not yet sufficient to score this indicator."
            else:
                shown, why = str(i["score"]), i.get("rationale") or "No reasoning recorded."
            body.append([i["code"] + (" ▲" if i["critical"] else ""), i["title"], shown, "—" if i["target"] is None else str(i["target"]),
                         i["grade"] or "—", why])
        doc.table(["Indicator", "What is judged", "Score", "Target", "Evidence", "Reasoning"], body, widths=[1.6, 3.4, 1.2, 1.1, 1.2, 8.0])


def annexure_into(doc, data, short=False):
    doc.h1("Annexures")
    doc.h2("Indicator scores")
    doc.table(["Indicator", "Score", "Grade", "Target", "Critical", "Evidence"],
              [[i["code"], "N/A" if i["na"] else ("—" if i["score"] is None else i["score"]), i["grade"] or "—",
                i["target"] if i["target"] is not None else "—", "▲" if i["critical"] else "", len(i["evidence"])] for i in data["indicators"]])
    doc.h2("Evidence register")
    doc.table(["ID", "Title", "Kind", "Grade", "Verified", "SHA-256 (start)"],
              [[x["id"], x["title"], x["kind"], x["grade"], "yes" if x["verified"] else "no", x["sha256"][:12]] for x in data["evidence"]])
    evidence_requests_section(doc, data)
    doc.h2("Approval history")
    doc.table(["When", "From", "To", "By", "Comment"], [[h["at"][:16], h["from"], h["to"], h["by"], h["comment"]] for h in data["history"]])
    doc.h2("How the result was calculated")
    doc.bullets(trace_lines(data))
    assumptions_section(doc, data)
    if not short:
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


def investment_case(data, draft):
    """The enterprise put to a funder: what it is, whether it can lawfully take support, what is proposed, what the market
    can carry, how support is released and when it ends. Assembled from the sections the other reports already use."""
    doc = Doc("Investment Case", data["engagement"]["client"], data, draft)
    c = data["calc"]
    doc.callout(conclusion(data), "bad" if c.get("open_critical_gaps") else "info", "Where the enterprise stands")
    glance(doc, data)
    e = data.get("envelope")
    doc.h1("The proposal")
    if e and e["priced"]:
        doc.p(f"SCM proposes {_rand(e['total'])} of service and resource support across {e['priced']} approved actions, released against "
              "evidence and not paid out as cash.")
    else:
        doc.p("No budget has yet been placed against the approved actions, so no support amount is proposed.")
    top = ordered_interventions(data)[:5]
    if top:
        doc.table(["Priority", "Action", "Owner", "Due"], [[i["priority"] or "—", i["action"], i["owner"] or "To be agreed", i["due"] or "To be agreed"] for i in top])
    envelope_section(doc, data)
    doc.h1("Can support lawfully be given?")
    gates_chart(doc, data)
    doc.table(["Gate", "Status", "Condition / due"], [[g["code"] + " " + g["name"], g["status"].title(),
                                                    (g["condition"] + (f" (by {g['due']})" if g["due"] else "")).strip()] for g in data["gates"]])
    gaps = c.get("open_critical_gaps", [])
    doc.bullets([f"Critical gap open: {g}. Containment comes before any other support." for g in gaps] or ["No critical gaps are open."])
    market_section(doc, data)
    doc.h1("What could go wrong")
    doc.bullets([f"{x['title']}: {x['implication'] or x['symptom']}" for x in data.get("findings", [])[:4]] or ["No findings recorded."])
    robustness(doc, data)
    roadmap_section(doc, data)
    milestones_section(doc, data)
    programme_context_section(doc, data)
    cond = [g for g in data["gates"] if g["status"] == "conditional"]
    if cond:
        doc.h2("Conditions precedent")
        doc.bullets([f"{g['code']}: {g['condition']}" for g in cond])
    photo_plates_section(doc, data)
    limitations(doc, data)
    return doc


BUILDERS = {"owner": owner_brief, "investment": investment_case, "funder": funder_brief, "full": full_report, "risk": risk_report, "annexure": technical_annexure}
