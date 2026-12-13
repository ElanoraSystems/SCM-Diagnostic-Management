"""A short executive deck from the approved snapshot. It reuses the figures and wording helpers of the written reports,
so nothing on a slide can disagree with the report. A slide with nothing to say is left out, never padded."""
import io

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

from . import builder as b

NAVY, INK, MUTED, PANEL, RULE = (RGBColor.from_string(x) for x in ("102038", "1B2635", "5B687C", "F1F4F8", "D5DBE3"))
GOOD, WARN, BAD = RGBColor.from_string("1F6B4A"), RGBColor.from_string("A98419"), RGBColor.from_string("B3261E")
W, H = Inches(13.333), Inches(7.5)
MAX_ROWS = 8


class Deck:
    def __init__(self, data, draft):
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = W, H
        self.data, self.draft = data, draft
        self.n = 0

    def slide(self, title, kicker="", source="Source: SCM Enterprise Diagnostic System, approved snapshot"):
        s = self.p.slides.add_slide(self.p.slide_layouts[6])
        self.n += 1
        bar = s.shapes.add_shape(1, 0, 0, W, Inches(0.12))
        bar.fill.solid()
        bar.fill.fore_color.rgb = NAVY
        bar.line.fill.background()
        if kicker:
            self.text(s, kicker.upper(), 0.6, 0.35, 12, 0.3, 11, MUTED, bold=True)
        self.text(s, title, 0.6, 0.65, 12.1, 1.0, 28, NAVY, bold=True)
        e = self.data["engagement"]
        self.text(s, f"Confidential · {e['client']} · {e['reference']}" + ("  ·  DRAFT" if self.draft else ""), 0.6, 7.05, 9, 0.3, 10, MUTED)
        self.text(s, str(self.n), 12.2, 7.05, 0.6, 0.3, 10, MUTED, align=PP_ALIGN.RIGHT)
        if source:
            self.text(s, source, 0.6, 6.7, 12, 0.3, 10, MUTED, italic=True)
        return s

    def text(self, s, t, x, y, w, h, size=16, color=INK, bold=False, italic=False, align=None):
        box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = box.text_frame
        tf.word_wrap = True
        para = tf.paragraphs[0]
        run = para.add_run()
        run.text = str(t)
        run.font.size, run.font.bold, run.font.italic = Pt(size), bold, italic
        run.font.color.rgb = color
        if align is not None:
            para.alignment = align
        return box

    def bullets(self, s, items, x=0.6, y=1.8, w=12.1, size=18, gap=8):
        box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(4.6))
        tf = box.text_frame
        tf.word_wrap = True
        for i, t in enumerate(items):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.space_after = Pt(gap)
            r = para.add_run()
            r.text = "•  " + str(t)
            r.font.size, r.font.color.rgb = Pt(size), INK

    def tiles(self, s, items, y=1.9):
        n = len(items)
        gap, w = 0.25, (12.1 - 0.25 * (len(items) - 1)) / len(items)
        for i, (label, value, sub, tone) in enumerate(items):
            x = 0.6 + i * (w + gap)
            box = s.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(2.1))
            box.fill.solid()
            box.fill.fore_color.rgb = PANEL
            box.line.color.rgb = RULE
            self.text(s, label.upper(), x + 0.15, y + 0.12, w - 0.3, 0.3, 11, MUTED, bold=True)
            self.text(s, value, x + 0.15, y + 0.5, w - 0.3, 0.8, 30 if n <= 4 else 24, {"good": GOOD, "bad": BAD, "warn": WARN}.get(tone, NAVY), bold=True)
            self.text(s, sub, x + 0.15, y + 1.4, w - 0.3, 0.6, 12, MUTED)

    def table(self, s, head, rows, widths, y=1.8, size=13):
        rows = rows[:MAX_ROWS]
        shape = s.shapes.add_table(len(rows) + 1, len(head), Inches(0.6), Inches(y), Inches(12.1), Inches(0.4 * (len(rows) + 1)))
        t = shape.table
        total = sum(widths)
        for i, wd in enumerate(widths):
            t.columns[i].width = Emu(int(Inches(12.1) * wd / total))
        for r, row in enumerate([head] + [[str(c) for c in r] for r in rows]):
            for c, val in enumerate(row):
                cell = t.cell(r, c)
                cell.text = val
                for para in cell.text_frame.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(size)
                        run.font.bold = r == 0
                        run.font.color.rgb = RGBColor(255, 255, 255) if r == 0 else INK
                cell.fill.solid()
                cell.fill.fore_color.rgb = NAVY if r == 0 else (PANEL if r % 2 == 0 else RGBColor(255, 255, 255))
        return t

    def save(self):
        out = io.BytesIO()
        self.p.save(out)
        return out.getvalue()


def _short(t, n=110):
    t = str(t or "")
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def deck(data, draft):
    d = Deck(data, draft)
    c, e = data["calc"], data["engagement"]
    # 1 title
    s = d.p.slides.add_slide(d.p.slide_layouts[6])
    d.n += 1
    bg = s.shapes.add_shape(1, 0, 0, W, H)
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()
    d.text(s, "ENTERPRISE DIAGNOSTIC · EXECUTIVE SUMMARY" + ("  ·  DRAFT" if draft else ""), 0.8, 2.0, 11.5, 0.4, 14, RGBColor(0xB8, 0xC4, 0xD6), bold=True)
    d.text(s, e["client"], 0.8, 2.5, 11.5, 1.4, 44, RGBColor(255, 255, 255), bold=True)
    d.text(s, b.conclusion(data), 0.8, 4.2, 11.5, 1.4, 20, RGBColor(0xDD, 0xE5, 0xF0))
    d.text(s, f"SCM Management Consulting · {e['reference']}" + (f" · period {e['period_start']} to {e['period_end']}" if e["period_start"] and e["period_end"] else ""), 0.8, 6.6, 11.5, 0.4, 12, RGBColor(0xB8, 0xC4, 0xD6))

    # 2 headline
    gaps = c.get("open_critical_gaps", [])
    cov = float(c["coverage"]) * 100 if c.get("coverage") not in (None, "") else None
    s = d.slide(b.headline(data), "Where the enterprise stands")
    tiles = [("Health index", "n/a" if c.get("ehi") is None else b.f(c["ehi"]), "out of 100", "neutral"),
             ("Coverage", "n/a" if cov is None else f"{b.f(cov)}%", "of the weighted indicators scored; 80% needed", "good" if cov and cov >= 80 else "warn"),
             ("Funding readiness", "n/a" if c.get("fri") is None else b.f(c["fri"]), str(c.get("fri_status") or ""), "neutral"),
             ("Open critical gaps", str(len(gaps)), ", ".join(gaps) if gaps else "none open", "bad" if gaps else "good")]
    d.tiles(s, tiles)
    tr = data.get("trading")
    if tr:
        d.text(s, f"Trading: {tr['status_label'] or 'not recorded'}" + (", confirmed by inspection" if tr["confirmed"] else ", reported by the owner" if tr["basis"] else "") +
               (f". Latest recorded month R{float(tr['latest_revenue']):,.0f}." if tr["latest_revenue"] else "."), 0.6, 4.4, 12, 0.5, 16, INK)

    # 3 domain scores
    rows = [r for r in b.domain_rows(data) if r[1] is not None]
    if rows:
        s = d.slide("Domain scores: where the weakness sits", "Enterprise health")
        cd = CategoryChartData()
        cd.categories = [f"{code} {b.dname(code, data)}"[:34] for code, _, _ in rows]
        cd.add_series("Score out of 100", [v for _, v, _ in rows])
        gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.6), Inches(1.7), Inches(12.1), Inches(4.9), cd)
        ch = gf.chart
        ch.has_legend = False
        ch.has_title = False
        ch.plots[0].has_data_labels = True
        ch.plots[0].data_labels.font.size = Pt(11)
        ch.plots[0].data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
        ch.plots[0].series[0].format.fill.solid()
        ch.plots[0].series[0].format.fill.fore_color.rgb = NAVY
        ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = 100, 0
        ch.category_axis.tick_labels.font.size = Pt(11)
        ch.category_axis.reverse_order = True
        ch.value_axis.tick_labels.font.size = Pt(10)

    # 4 how firm
    sv = c.get("sensitivity")
    if sv and sv.get("meaningful", True):
        s = d.slide("How firm is the rating?", "Sensitivity of the result")
        verdict = ("The classification does not change however the remaining evidence turns out." if sv["holds"]
                   else "The classification could change depending on how the remaining indicators score: treat it as provisional.")
        d.text(s, f"{len(sv['unscored'])} indicators (about {b.f(float(sv['weight_share'] or 0) * 100)}% of the weight) are not yet scored. {verdict}", 0.6, 1.7, 12, 1.0, 18)
        d.table(s, ["If every unscored indicator scored", "Index would be", "Classification"],
                [[f"Level {x['level']}", b.f(x["ehi"]), x["class"]] for x in sv["scenarios"]], [4, 2, 3], y=3.0, size=16)

    # 5 gates
    if data.get("gates"):
        s = d.slide("Can the enterprise lawfully take support?", "Eligibility gates")
        d.table(s, ["Gate", "Status", "Condition"], [[f"{g['code']} {g['name']}", g["status"].title(), _short(g["condition"], 90) or "—"] for g in data["gates"]], [5, 2, 5])

    # 6 findings
    fs = data.get("findings") or []
    if fs:
        s = d.slide("What the assessment found", "Findings")
        d.bullets(s, [f"{x['title']}: {_short(x['implication'] or x['symptom'], 150)}" for x in fs[:5]], size=17)

    # 7 actions
    ivs = b.ordered_interventions(data)[:6]
    if ivs:
        s = d.slide("What to do first", "Priority actions")
        d.table(s, ["Priority", "Action", "Owner", "Due"], [[i["priority"] or "—", _short(i["action"], 100), i["owner"] or "To be agreed", i["due"] or "To be agreed"] for i in ivs], [1, 7, 2.5, 1.8])

    # 8 market
    m = data.get("market")
    if m and m.get("scope") == "hub" and m["rows"]:
        r = m["rows"][0]
        ec = r["economics"]
        items = []
        if r["km"] is not None:
            items.append(f"Nearest specialist buyer: {r['nearest']}, about {r['km']} km by road.")
        if ec.get("generation_t_year"):
            items.append(f"The area generates an estimated {ec['generation_t_year']:,.0f} tonnes a year; this is not contracted supply.")
        if ec.get("trip_cost") is not None:
            items.append(f"A round trip costs about R{ec['trip_cost']:,.0f}.")
        if ec.get("base_break_even_kg"):
            items.append(f"Break-even load: about {ec['base_break_even_kg']:,.0f} kg a month" + (f"; the area supplies {ec['ratio']}× that at the capture rate entered." if ec.get("ratio") else "."))
        if items:
            s = d.slide("What the market can carry", "Market and economics")
            d.bullets(s, items, size=19)
    elif m and m.get("rows"):
        ct = m["counts"]
        s = d.slide("Distance to buyers", "Market mapping")
        pl = lambda n, w: f"{n} {w}" + ("" if n == 1 else "s")
        d.bullets(s, [f"{pl(ct['near'], 'site')} near a specialist buyer, {ct['mid']} a middle distance, {ct['far']} far.",
                      f"{pl(m['buyers']['specialist'], 'specialist buyer')} with a recorded position on the register."] +
                  ([f"{m['enough_supply']} of {pl(m['supply_tested'], 'site')} with a supply estimate {'has' if m['supply_tested'] == 1 else 'have'} enough material within reach."] if m.get("supply_tested") else []), size=19)

    # 9 roadmap and graduation
    rm = data.get("roadmap") or {}
    steps = [x for x in rm.get("scenarios", []) if x.get("available")]
    grad = [x for x in rm.get("measures", []) if x.get("kind") == "graduation"]
    if len(steps) >= 2 or grad:
        s = d.slide("Where the actions lead", "Roadmap and graduation")
        y = 1.8
        if len(steps) >= 2:
            d.table(s, ["Scenario", "Index", "Classification"], [[x["label"], b.f(x["ehi"]), x["class"]] for x in steps], [6, 2, 3], y=y)
            y += 0.4 * (len(steps) + 1) + 0.3
        if grad:
            d.text(s, f"Graduation: {sum(1 for x in grad if x['met'])} of {len(grad)} criteria met", 0.6, y, 12, 0.4, 18, NAVY, bold=True)
            d.bullets(s, [f"{x['criterion']}: {'met' if x['met'] else 'not yet'}" for x in grad[:4]], y=y + 0.5, size=15, gap=4)

    # 10 decisions
    env, items = data.get("envelope"), []
    if env and env["priced"]:
        items.append(f"Approve a support envelope of R{float(env['total']):,.0f} across {env['priced']} actions: services and resources released against evidence, not a cash grant.")
    items += [f"Condition precedent {g['code']}: {_short(g['condition'], 120)}" for g in data["gates"] if g["status"] == "conditional"][:3]
    items += [f"Contain critical gap {g} before any other support." for g in gaps][:3]
    pend = [x for x in (data.get("governance") or {}).get("decision", []) if x["status"] == "pending"][:3]
    items += [f"Decide: {x['title']}" for x in pend]
    if items:
        s = d.slide("Decisions asked of you", "Next steps")
        d.bullets(s, items[:7], size=18)
    lim = data.get("limitations") or []
    if lim:
        s = d.slide("What this assessment cannot yet say", "Limitations")
        d.bullets(s, [_short(x, 170) for x in lim[:6]], size=16)
    return d.save()
