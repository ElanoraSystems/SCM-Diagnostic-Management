"""Renders a builder Doc to DOCX (editable) and PDF (print-ready). Both walk the same blocks."""

import io
from pathlib import Path

from django.conf import settings

LOGO = Path(settings.BASE_DIR).parent / "frontend" / "public" / "scm-logo.png"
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
        elif k == "img":
            d.add_picture(io.BytesIO(b["png"]), width=Cm(16))
        elif k == "break":
            d.add_page_break()
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def to_pdf(doc):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
    )

    ss = getSampleStyleSheet()
    navy = colors.HexColor("#" + NAVY)
    st = {"h1": ParagraphStyle("h1", parent=ss["Heading1"], textColor=navy, fontSize=16),
          "h2": ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor("#305890"), fontSize=12),
          "p": ParagraphStyle("p", parent=ss["BodyText"], fontSize=9.5, leading=13),
          "note": ParagraphStyle("note", parent=ss["BodyText"], fontSize=7.5, textColor=colors.grey, fontName="Helvetica-Oblique"),
          "cell": ParagraphStyle("cell", parent=ss["BodyText"], fontSize=8, leading=10),
          "exh": ParagraphStyle("exh", parent=ss["BodyText"], fontName="Helvetica-Bold", fontSize=10, textColor=navy)}
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2.6 * cm, bottomMargin=2 * cm,
                            title=doc.title)
    flow = [Paragraph(doc.title, ParagraphStyle("t", parent=ss["Title"], textColor=navy, alignment=0)),
            Paragraph(f"{doc.subtitle} · {doc.reference}", st["p"]), Spacer(1, 10)]
    width = A4[0] - 4 * cm
    keep = []
    for b in doc.blocks:
        k = b["t"]
        if k in ("h1", "h2"):
            flow.append(Paragraph(b["text"], st[k]))
        elif k == "p":
            flow.append(Paragraph(b["text"], st["p"]))
        elif k == "bullets":
            for i in b["items"]:
                flow.append(Paragraph("• " + str(i), st["p"]))
        elif k == "note":
            flow.append(Paragraph(b["text"], st["note"]))
        elif k == "exhibit":
            flow += [Paragraph(b["text"], st["exh"]), Paragraph(b["sub"], st["p"])]
            keep.append(len(flow))  # the next image stays with this title
        elif k == "table":
            data = [[Paragraph(h, st["cell"]) for h in b["head"]]] + [[Paragraph(c, st["cell"]) for c in r] for r in b["rows"]]
            t = Table(data, repeatRows=1, colWidths=[width / len(b["head"])] * len(b["head"]))
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6ecf5")),
                                   ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c7d0dd")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            flow += [t, Spacer(1, 6)]
        elif k == "img":
            img = Image(io.BytesIO(b["png"]))
            ratio = min(1, width / img.imageWidth)
            img.drawWidth, img.drawHeight = img.imageWidth * ratio, img.imageHeight * ratio
            if keep and keep[-1] == len(flow):
                keep.pop()
                flow[-2:] = [KeepTogether(flow[-2:] + [img])]
            else:
                flow.append(img)
        elif k == "break":
            flow.append(PageBreak())

    def chrome(canvas, d):
        canvas.saveState()
        if LOGO.exists():
            canvas.drawImage(str(LOGO), 2 * cm, A4[1] - 2 * cm, height=1.1 * cm, preserveAspectRatio=True, mask="auto")
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.grey)
        canvas.drawString(2 * cm, 1.2 * cm, f"{FOOT} · {doc.reference}")
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {d.page}")
        if doc.draft:  # draft watermark on every page (RP-04)
            canvas.setFont("Helvetica-Bold", 60)
            canvas.setFillColor(colors.Color(0.7, 0.15, 0.12, alpha=0.12))
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(45)
            canvas.drawCentredString(0, 0, "DRAFT")
        canvas.restoreState()

    pdf.build(flow, onFirstPage=chrome, onLaterPages=chrome)
    return buf.getvalue()
