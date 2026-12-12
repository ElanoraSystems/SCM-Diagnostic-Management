"""Renders a builder Doc to DOCX (editable) and PDF (print-ready). Both walk the same blocks."""

import io
import re
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings

LOGO = Path(__file__).parent / "assets" / "scm-logo.png"  # shipped inside the backend image, which has no frontend folder
NAVY = "102038"
FOOT = "Confidential · SCM Management Consulting (Pty) Ltd · SCM Enterprise Diagnostic System"


def _status(doc):
    return "DRAFT — not approved for release" if doc.draft else ""


def to_docx(doc):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    d = Document()
    sec = d.sections[0]
    sec.left_margin = sec.right_margin = Cm(2)
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(10)
    if LOGO.exists():
        sec.header.paragraphs[0].add_run().add_picture(str(LOGO), height=Cm(1.2))
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls

    sec._sectPr.append(parse_xml(  # light, thick page border on all four sides (24 eighths of a point = 3 pt)
        f'<w:pgBorders {nsdecls("w")} w:offsetFrom="page">' + "".join(
            f'<w:{s} w:val="single" w:sz="24" w:space="24" w:color="C9D3E3"/>' for s in ("top", "left", "bottom", "right"))
        + "</w:pgBorders>"))
    hp = sec.header.add_paragraph(_status(doc))
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for r in hp.runs:
        r.font.color.rgb, r.bold = RGBColor(0xB3, 0x26, 0x1E), True
    sec.footer.paragraphs[0].text = f"{FOOT} · {doc.reference}"
    t = d.add_heading(doc.title, 0)
    for r in t.runs:
        r.font.color.rgb = RGBColor.from_string(NAVY)
    d.add_paragraph(f"{doc.subtitle} · {doc.reference}")
    for b in doc.blocks:
        k = b["t"]
        if k == "h1":
            d.add_heading(b["text"], 1)
        elif k == "h2":
            d.add_heading(b["text"], 2)
        elif k == "p":
            d.add_paragraph(b["text"])
        elif k == "bullets":
            for i in b["items"]:
                d.add_paragraph(str(i), style="List Bullet")
        elif k == "note":
            p = d.add_paragraph()
            r = p.add_run(b["text"])
            r.italic, r.font.size = True, Pt(8)
        elif k == "exhibit":
            p = d.add_paragraph()
            r = p.add_run(b["text"])
            r.bold = True
            d.add_paragraph(b["sub"])
        elif k == "table":
            tb = d.add_table(rows=1, cols=len(b["head"]))
            tb.style = "Light Grid Accent 1"
            for i, h in enumerate(b["head"]):
                tb.rows[0].cells[i].text = h
            for row in b["rows"]:
                cells = tb.add_row().cells
                for i, v in enumerate(row):
                    cells[i].text = v
        elif k == "kpis":
            tb = d.add_table(rows=2, cols=len(b["cards"]))
            tb.style = "Light Grid Accent 1"
            for i, it in enumerate(b["cards"]):
                tb.rows[0].cells[i].text = str(it["label"])
                tb.rows[1].cells[i].text = f"{it['value']}" + (f"\n{it['sub']}" if it.get("sub") else "")
        elif k == "callout":
            p = d.add_paragraph()
            r = p.add_run((b["title"] + ": " if b.get("title") else "") + b["text"])
            r.bold = True
        elif k == "progress":
            d.add_paragraph(f"{b['label']}: {b['text']}")
        elif k == "img":
            d.add_picture(io.BytesIO(b["png"]), width=Cm(16))
        elif k == "plate":
            d.add_picture(io.BytesIO(b["jpg"]), width=Cm(12))
            d.add_paragraph(b["caption"] + (f" ({b['sub']})" if b.get("sub") else ""))
        elif k == "break":
            d.add_page_break()
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ PDF
PRIMARY, SECOND, INK, MUTED = "#102038", "#305890", "#1f2937", "#5b6472"
RULE, ZEBRA, PANEL = "#cfd6e0", "#f5f7fa", "#f7f9fc"
TONES = {  # ink, tint: restrained signal colours
    "good": ("#1d6b45", "#e7f3ec"), "warn": ("#8a5a00", "#fdf1d8"), "bad": ("#a1231b", "#fbe6e4"),
    "info": (SECOND, "#e8eff8"), "neutral": (PRIMARY, "#eef1f6"),
}
STATUS_TONE = {"critical": "bad", "fail": "bad", "high": "warn", "conditional": "warn", "vulnerable": "warn",
               "medium": "warn", "pending": "neutral", "low": "good", "pass": "good"}
NUMERIC = re.compile(r"^[−\-+]?\d[\d\s.,]*\s*(%|t|d)?$")


def _fonts():
    """DejaVu Sans ships with matplotlib (already a dependency). It carries the symbols the reports use
    (▲ · – ≥) that the built-in Helvetica cannot print, and matches the charts."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    try:
        import matplotlib

        d = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        for name, f in (("DV", "DejaVuSans.ttf"), ("DV-B", "DejaVuSans-Bold.ttf"), ("DV-I", "DejaVuSans-Oblique.ttf"),
                        ("DV-BI", "DejaVuSans-BoldOblique.ttf")):
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, str(d / f)))
        pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV-I", boldItalic="DV-BI")
        return "DV", "DV-B", "DV-I"
    except Exception:  # pragma: no cover - falls back to the built-in font
        return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"


def _esc(t):
    return escape(str(t)).replace("\n", "<br/>")


def to_pdf(doc):
    from datetime import date

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import (
        CondPageBreak, Flowable, Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
    )

    R, B, I = _fonts()
    C = colors.HexColor
    M = 1.9 * cm
    W = A4[0] - 2 * M
    today = date.today()
    stamp = f"{today.day} {today.strftime('%b %Y')}"

    def ps(name, **kw):
        base = dict(fontName=R, fontSize=9, leading=13.2, textColor=C(INK))
        base.update(kw)
        return ParagraphStyle(name, **base)

    st = {
        "p": ps("p", spaceAfter=5),
        "bullet": ps("bullet", leftIndent=13, bulletIndent=3, spaceAfter=3),
        "h1": ps("h1", fontName=B, fontSize=15, leading=19, textColor=C(PRIMARY)),
        "h2": ps("h2", fontName=B, fontSize=10.5, leading=14, textColor=C(SECOND)),
        "note": ps("note", fontName=I, fontSize=7.5, leading=10, textColor=C(MUTED), spaceAfter=6),
        "exh": ps("exh", fontName=B, fontSize=9.5, leading=12.5, textColor=C(PRIMARY)),
        "exhsub": ps("exhsub", fontSize=8, leading=11, textColor=C(MUTED), spaceAfter=3),
        "kv": ps("kv", fontName=B, fontSize=17, leading=20, textColor=C(PRIMARY)),
        "kl": ps("kl", fontName=B, fontSize=7, leading=9, textColor=C(MUTED)),
        "ks": ps("ks", fontSize=7, leading=9, textColor=C(MUTED)),
        "cell": ps("cell", fontSize=8, leading=10.6),
        "head": ps("head", fontName=B, fontSize=8, leading=10.6, textColor=colors.white),
        "ctitle": ps("ctitle", fontName=B, fontSize=9, leading=12),
    }

    class Progress(Flowable):
        """A labelled bar: the filled share is real data, an optional tick marks a stated threshold."""

        def __init__(self, label, frac, text, tone, mark=None):
            super().__init__()
            self.label, self.frac, self.text, self.tone, self.mark = label, max(0.0, min(1.0, frac)), text, tone, mark

        def wrap(self, aw, ah):
            self.width = aw
            return aw, 20

        def draw(self):
            c, ink = self.canv, C(TONES[self.tone][0])
            x0, x1, y = 5.8 * cm, self.width - 3.6 * cm, 5
            c.setFont(R, 8.5)
            c.setFillColor(C(INK))
            c.drawString(0, y + 1, self.label)
            c.setFillColor(C("#e3e8ef"))
            c.roundRect(x0, y - 1, x1 - x0, 9, 4, stroke=0, fill=1)
            c.setFillColor(ink)
            if self.frac > 0:
                c.roundRect(x0, y - 1, max(8, (x1 - x0) * self.frac), 9, 4, stroke=0, fill=1)
            if self.mark is not None:
                c.setStrokeColor(C(PRIMARY))
                c.setLineWidth(1.2)
                mx = x0 + (x1 - x0) * self.mark
                c.line(mx, y - 4, mx, y + 11)
            c.setFillColor(C(INK))
            c.setFont(B, 8.5)
            c.drawString(x1 + 8, y + 1, self.text)

    def h1(text):
        t = Table([[Paragraph(_esc(text), st["h1"])]], colWidths=[W], spaceBefore=14, spaceAfter=7)
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 1.3, C(SECOND)), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 0)]))
        return t

    def h2(text):
        t = Table([[Paragraph(_esc(text), st["h2"])]], colWidths=[W], spaceBefore=9, spaceAfter=4)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C("#eef2f8")), ("LINEBEFORE", (0, 0), (0, -1), 3, C(SECOND)),
                               ("LEFTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 3),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return t

    def callout(b):
        ink, tint = TONES.get(b.get("tone", "info"), TONES["info"])
        body = ([Paragraph(_esc(b["title"]), ps("ct", fontName=B, fontSize=9, textColor=C(ink), leading=12))] if b.get("title") else [])
        body.append(Paragraph(_esc(b["text"]), ps("cb", fontSize=9.5, leading=13.5)))
        t = Table([[body]], colWidths=[W], spaceBefore=3, spaceAfter=8)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C(tint)), ("LINEBEFORE", (0, 0), (0, -1), 4, C(ink)),
                               ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                               ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
        return t

    def kpis(b):
        items, gap = b["cards"], 0.25 * cm
        n = len(items)
        cw = (W - gap * (n - 1)) / n
        cells, widths, cmds = [], [], []
        for i, it in enumerate(items):
            ink, _ = TONES.get(it.get("tone", "neutral"), TONES["neutral"])
            col = i * 2
            cells.append([Paragraph(_esc(it["label"]).upper(), st["kl"]),
                          Paragraph(_esc(it["value"]), ParagraphStyle("kv" + str(i), parent=st["kv"], textColor=C(ink),
                                                                      fontSize=17 if n <= 4 else 15)),
                          Paragraph(_esc(it.get("sub", "")), st["ks"])])
            widths.append(cw)
            cmds += [("BACKGROUND", (col, 0), (col, 0), C(PANEL)), ("BOX", (col, 0), (col, 0), 0.5, C(RULE)),
                     ("LINEABOVE", (col, 0), (col, 0), 3, C(ink))]
            if i < n - 1:
                cells.append("")
                widths.append(gap)
        t = Table([cells], colWidths=widths, spaceBefore=3, spaceAfter=8)
        t.setStyle(TableStyle(cmds + [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 7),
                                      ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 6),
                                      ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        return t

    def table(b):
        head, rows = b["head"], b["rows"]
        n = len(head)
        fs = 8.4 if n <= 4 else 7.8 if n <= 6 else 7.3
        cell = ParagraphStyle("c", parent=st["cell"], fontSize=fs, leading=fs + 2.7)
        hcell = ParagraphStyle("hc", parent=st["head"], fontSize=fs, leading=fs + 2.7)
        numeric = [bool(rows) and i > 0 and all(NUMERIC.match(r[i].strip()) for r in rows if r[i].strip()) and any(r[i].strip() for r in rows)
                   for i in range(n)]
        weights = []
        for i in range(n):
            lens = [len(r[i]) for r in rows] or [0]
            longest, avg = max(lens), sum(lens) / len(lens)
            w = 0.55 * min(longest, 70) + 0.45 * min(avg, 70)
            weights.append(max(w, len(head[i]) * 0.6, 4))
        def minima(size):
            """No word may be broken mid-way: each column is at least as wide as its longest word."""
            out = []
            for i in range(n):
                body = max([min(len(w), 18) for r in rows[:2000] for w in r[i].split()] + [3])
                head_w = max((len(w) for w in head[i].split()), default=3)
                out.append(max(body * 0.62 * size, head_w * 0.76 * size) + 13)
            return out

        mins = minima(fs)
        if sum(mins) > W and fs > 7:
            fs = 7
            cell = ParagraphStyle("c", parent=st["cell"], fontSize=fs, leading=fs + 2.7)
            hcell = ParagraphStyle("hc", parent=st["head"], fontSize=fs, leading=fs + 2.7)
            mins = minima(fs)
        total = sum(weights)
        widths = [max(mn, W * w / total) for mn, w in zip(mins, weights)]
        over = sum(widths) - W
        if over > 0:  # take the excess from the columns that have room, never below their minimum
            room = [w - mn for w, mn in zip(widths, mins)]
            share = over / (sum(room) or 1)
            widths = [w - r * min(1, share) for w, r in zip(widths, room)]
        scale = W / sum(widths)
        widths = [w * scale for w in widths]
        data = [[Paragraph(_esc(h), ParagraphStyle("hh", parent=hcell, alignment=2 if numeric[i] else 0)) for i, h in enumerate(head)]]
        cmds = [("BACKGROUND", (0, 0), (-1, 0), C(PRIMARY)), ("LINEBELOW", (0, 0), (-1, 0), 0.8, C(PRIMARY)),
                ("BOX", (0, 0), (-1, -1), 0.6, C(RULE)), ("INNERGRID", (0, 1), (-1, -1), 0.3, C(RULE)),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, C(ZEBRA)]), ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
                ("VALIGN", (0, 1), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
        for ri, r in enumerate(rows, 1):
            line = []
            for ci, c in enumerate(r):
                tone = None
                word = c.strip().split(" ")[0].strip(":,(").lower() if c.strip() else ""
                if len(c) <= 40 and word in STATUS_TONE and ci > 0 or (len(c) <= 40 and ci == 0 and word in STATUS_TONE and n > 2):
                    tone = STATUS_TONE[word]
                    ink, tint = TONES[tone]
                    cmds.append(("BACKGROUND", (ci, ri), (ci, ri), C(tint)))
                    line.append(Paragraph(f"<b>{_esc(c)}</b>", ParagraphStyle("s", parent=cell, textColor=C(ink), alignment=2 if numeric[ci] else 0)))
                else:
                    line.append(Paragraph(_esc(c), ParagraphStyle("n", parent=cell, alignment=2 if numeric[ci] else 0)))
            data.append(line)
        t = Table(data, colWidths=widths, repeatRows=1, spaceBefore=2, spaceAfter=8)
        t.setStyle(TableStyle(cmds))
        t.small = len(rows) <= 9
        return t

    def picture(png, maxh=15 * cm, maxw=None):
        img = Image(io.BytesIO(png))
        maxw = maxw or (W - 0.8 * cm)
        # charts are drawn at 160 dpi: print them at their designed physical size so chart text stays 8-9 pt
        pw, ph = img.imageWidth * 72 / 160, img.imageHeight * 72 / 160
        ratio = min(1, maxw / pw, maxh / ph)
        img.drawWidth, img.drawHeight = pw * ratio, ph * ratio
        img.hAlign = "CENTER"
        return img

    def card(parts):
        t = Table([[parts]], colWidths=[W], spaceBefore=4, spaceAfter=8)
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, C(RULE)), ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                               ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                               ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        return t

    # ---- title band
    band = [Paragraph("SCM ENTERPRISE DIAGNOSTIC SYSTEM", ps("bk", fontName=B, fontSize=7.5, textColor=C("#9db6d9"), leading=10)),
            Spacer(1, 4),
            Paragraph(_esc(doc.title), ps("bt", fontName=B, fontSize=21, leading=26, textColor=colors.white)),
            Spacer(1, 3),
            Paragraph(_esc(doc.subtitle), ps("bs", fontSize=11, leading=14, textColor=C("#dbe5f3"))),
            Spacer(1, 8),
            Paragraph(f"Reference {_esc(doc.reference)}  ·  Generated {stamp}" + ("  ·  <b>DRAFT, not approved for release</b>" if doc.draft else ""),
                      ps("bm", fontSize=8, textColor=C("#f5d78a") if doc.draft else C("#c5d3e8"), leading=11))]
    bt = Table([[band]], colWidths=[W])
    bt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C(PRIMARY)), ("LEFTPADDING", (0, 0), (-1, -1), 16),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 16), ("TOPPADDING", (0, 0), (-1, -1), 14),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 14), ("LINEBELOW", (0, 0), (-1, -1), 4, C("#5b94cf"))]))
    flow = [bt, Spacer(1, 6)]

    # ---- body
    blocks, i = doc.blocks, 0
    while i < len(blocks):
        b = blocks[i]
        k = b["t"]
        i += 1
        if k in ("h1", "h2"):
            nxt = blocks[i] if i < len(blocks) else {"t": ""}
            tight = nxt["t"] in ("exhibit", "img", "kpis", "callout", "progress") or (nxt["t"] == "table" and len(nxt["rows"]) <= 9)
            head = (h1 if k == "h1" else h2)(b["text"])
            if tight:  # the heading travels with the whole block that follows it
                head.keepWithNext = True
            else:  # a long table or text: keep the heading with at least its first lines
                flow.append(CondPageBreak((6 if k == "h1" else 5) * cm))
            flow.append(head)
        elif k == "p":
            flow.append(Paragraph(_esc(b["text"]), st["p"]))
        elif k == "bullets":
            flow += [Paragraph(_esc(x), st["bullet"], bulletText="•") for x in b["items"]]
            flow.append(Spacer(1, 3))
        elif k == "note":
            flow.append(Paragraph(_esc(b["text"]), st["note"]))
        elif k == "callout":
            flow.append(callout(b))
        elif k == "kpis":
            flow.append(kpis(b))
        elif k == "progress":
            flow += [Progress(b["label"], b["frac"], b["text"], b.get("tone", "info"), b.get("mark")), Spacer(1, 4)]
        elif k == "exhibit":
            parts = [Paragraph(_esc(b["text"]), st["exh"]), Paragraph(_esc(b["sub"]), st["exhsub"])]
            if i < len(blocks) and blocks[i]["t"] == "img":
                parts.append(picture(blocks[i]["png"]))
                i += 1
                if i < len(blocks) and blocks[i]["t"] == "note" and blocks[i]["text"].startswith("Source"):
                    parts.append(Paragraph(_esc(blocks[i]["text"]), st["note"]))
                    i += 1
            flow.append(card(parts))
        elif k == "table":
            t = table(b)
            if t.small:  # short tables are never split across pages
                if flow and getattr(flow[-1], "keepWithNext", False):
                    flow.append(KeepTogether([flow.pop(), t]))
                else:
                    flow.append(KeepTogether([t]))
            else:
                flow.append(t)
        elif k == "img":
            flow.append(picture(b["png"]))
        elif k == "plate":
            cap = [Paragraph(_esc(b["caption"]), st["exh"])] + ([Paragraph(_esc(b["sub"]), st["note"])] if b.get("sub") else [])
            flow.append(KeepTogether([picture(b["jpg"], maxh=10 * cm, maxw=12 * cm)] + cap + [Spacer(1, 8)]))
        elif k == "break":
            flow.append(PageBreak())

    def watermark(c, d):
        if doc.draft:  # drawn before the content so it never hides text (RP-04)
            c.saveState()
            c.setFont(B, 90)
            c.setFillColor(colors.Color(0.7, 0.15, 0.12, alpha=0.07))
            c.translate(A4[0] / 2, A4[1] / 2)
            c.rotate(45)
            c.drawCentredString(0, 0, "DRAFT")
            c.restoreState()

    class Numbered(rl_canvas.Canvas):
        """Two passes so every footer can say 'Page x of y'."""

        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for n, state in enumerate(self._pages, 1):
                self.__dict__.update(state)
                self.chrome(n, total)
                super().showPage()
            super().save()

        def chrome(self, n, total):
            self.saveState()
            # light, thick frame on all four sides of every page
            self.setStrokeColor(C("#c9d3e3"))
            self.setLineWidth(3)
            inset = 0.75 * cm
            self.rect(inset, inset, A4[0] - 2 * inset, A4[1] - 2 * inset, stroke=1, fill=0)
            top = A4[1] - 1.45 * cm
            if LOGO.exists():
                self.drawImage(str(LOGO), M, top - 0.55 * cm, height=1.05 * cm, width=3.3 * cm, preserveAspectRatio=True, mask="auto", anchor="sw")
            self.setFont(R, 7.5)
            self.setFillColor(C(MUTED))
            if n > 1:
                self.drawRightString(A4[0] - M, top - 0.05 * cm, doc.title)
                self.drawRightString(A4[0] - M, top - 0.42 * cm, doc.subtitle)
            self.setStrokeColor(C(RULE))
            self.setLineWidth(0.6)
            self.line(M, top - 0.72 * cm, A4[0] - M, top - 0.72 * cm)
            self.line(M, 1.55 * cm, A4[0] - M, 1.55 * cm)
            self.setFont(R, 7)
            self.drawString(M, 1.05 * cm, f"Confidential · SCM Management Consulting (Pty) Ltd · {doc.reference}")
            self.drawRightString(A4[0] - M, 1.05 * cm, f"Generated {stamp} · Page {n} of {total}")
            self.restoreState()

    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=M, rightMargin=M, topMargin=2.5 * cm, bottomMargin=2.0 * cm,
                            title=f"{doc.title}: {doc.subtitle}", author="SCM Management Consulting (Pty) Ltd",
                            subject=doc.reference)
    pdf.build(flow, onFirstPage=watermark, onLaterPages=watermark, canvasmaker=Numbered)
    return buf.getvalue()
