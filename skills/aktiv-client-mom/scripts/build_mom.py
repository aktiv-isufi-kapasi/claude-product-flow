# -*- coding: utf-8 -*-
"""Build a customer Minutes of Meeting .docx in the Aktiv template from a JSON spec.

Usage:
    python build_mom.py spec.json output.docx [--logo path/to/logo.png]

Needs python-docx. The logo is optional: pass --logo, or put logo.png in this skill's
assets/ folder. Without one the header is left empty.

Spec (all text already written for the customer; omit or leave empty what does not apply):
{
  "project": "Sale Approval Project",
  "client": "Example Trading Ltd (Anna)",
  "date": "Wednesday, 28 October 2026",
  "location": "Virtual (Online Meeting)",
  "attendees": ["Anna", "Ravi", "Meera"],
  "agenda": ["Approval demo", "Go-live plan"],
  "discussion": [{"topic": "Approval demo", "points": ["Anna approved the flow."]}],
  "decisions": ["Go live with the main warehouse first."],
  "open_points": ["Discount limit per team: [TBC]"],
  "actions": [{"task": "Share estimate", "owner": "Ravi", "due": "Fri 30 Oct 2026"}],
  "next_meeting": "Tuesday, 3 November 2026, 3:00 PM"
}
"""
import json
import os
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

NAVY = RGBColor(0x17, 0x36, 0x5D)
BLUE = RGBColor(0x2F, 0x54, 0x96)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LABEL_FILL = "D9E2F3"
HEADER_FILL = "17365D"
ALT_FILL = "EBF2F8"
FONT = "Arial"


def _shade(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def _run(p, text, size=11, color=None, bold=False):
    r = p.add_run(text)
    r.font.name = FONT
    r._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    r.font.size = Pt(size)
    r.bold = bold
    if color is not None:
        r.font.color.rgb = color
    return r


class Mom:
    def __init__(self, logo=None):
        self.doc = Document()
        st = self.doc.styles["Normal"]
        st.font.name = FONT
        st.font.size = Pt(11)
        sec = self.doc.sections[0]
        sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)  # A4
        sec.top_margin = sec.bottom_margin = Inches(0.5)
        sec.left_margin = sec.right_margin = Inches(0.625)
        if logo and os.path.exists(logo):
            hp = sec.header.paragraphs[0]
            hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            hp.add_run().add_picture(logo, height=Inches(0.55))

    def title(self, project):
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run(p, "MINUTES OF MEETING", 20, NAVY, True)
        if project:
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _run(p, project, 12, BLUE)

    def heading(self, text):
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        _run(p, text.upper(), 13, NAVY, True)

    def bullets(self, items):
        for it in items:
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.25)
            p.paragraph_format.space_after = Pt(2)
            _run(p, "•  " + it)

    def details(self, rows):
        t = self.doc.add_table(rows=0, cols=2)
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for label, value in rows:
            c = t.add_row().cells
            c[0].width, c[1].width = Inches(1.6), Inches(5.4)
            _shade(c[0], LABEL_FILL)
            _run(c[0].paragraphs[0], label, bold=True, color=NAVY)
            _run(c[1].paragraphs[0], value)

    def discussion(self, topics):
        for i, tp in enumerate(topics, 1):
            p = self.doc.add_paragraph()
            p.paragraph_format.space_before = Pt(6)
            _run(p, "%d. %s" % (i, tp.get("topic", "")), 11, NAVY, True)
            self.bullets(tp.get("points", []))

    def actions(self, items):
        with_due = any(a.get("due") for a in items)
        headers = ["Task", "Owner"] + (["Due Date"] if with_due else [])
        t = self.doc.add_table(rows=1, cols=len(headers))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, h in enumerate(headers):
            cell = t.rows[0].cells[i]
            _shade(cell, HEADER_FILL)
            _run(cell.paragraphs[0], h, bold=True, color=WHITE)
        for n, a in enumerate(items):
            cells = t.add_row().cells
            vals = [a.get("task", ""), a.get("owner", "[TBC]")]
            if with_due:
                vals.append(a.get("due", "[TBC]"))
            for i, v in enumerate(vals):
                if n % 2:
                    _shade(cells[i], ALT_FILL)
                _run(cells[i].paragraphs[0], v)

    def save(self, path):
        self.doc.save(path)


def build(spec, out, logo=None):
    m = Mom(logo)
    m.title(spec.get("project", ""))
    m.heading("Meeting Details")
    m.details([
        ("Client", spec.get("client", "[TBC]")),
        ("Date", spec.get("date", "[TBC]")),
        ("Location", spec.get("location", "Virtual (Online Meeting)")),
        ("Attendees", ", ".join(spec.get("attendees", [])) or "[TBC]"),
    ])
    if spec.get("agenda"):
        m.heading("Agenda")
        m.bullets(spec["agenda"])
    if spec.get("discussion"):
        m.heading("Discussion Summary")
        m.discussion(spec["discussion"])
    if spec.get("decisions"):
        m.heading("Decisions Made")
        m.bullets(spec["decisions"])
    if spec.get("open_points"):
        m.heading("Open Points")
        m.bullets(spec["open_points"])
    if spec.get("actions"):
        m.heading("Action Items")
        m.actions(spec["actions"])
    if spec.get("next_meeting"):
        m.heading("Next Meeting")
        m.bullets([spec["next_meeting"]])
    m.save(out)


if __name__ == "__main__":
    args = sys.argv[1:]
    logo = None
    if "--logo" in args:
        i = args.index("--logo")
        logo = args[i + 1]
        del args[i:i + 2]
    if len(args) != 2:
        sys.exit(__doc__)
    if logo is None:
        default = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "logo.png")
        logo = default if os.path.exists(default) else None
    with open(args[0], encoding="utf-8") as f:
        build(json.load(f), args[1], logo)
    print(args[1])
