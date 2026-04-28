#!/usr/bin/env python3
"""
create-test-doc.py — Generate a formatted .docx test case document from a JSON definition.

Usage:
    python3 create-test-doc.py <input.json> [output.docx]

If output path is omitted, the file is saved to:
    workspace/generated-tests/<test_id>-<slug>-<date>.docx

JSON schema (all fields optional except 'title'):
{
  "test_id":       "TC-ORD-...",
  "title":         "Find Maintenance Orders — Supplier Part Number",
  "description":   "Verify supplier part number field is visible and editable",
  "focus":         "Software Lifecycle Test – Cloud",
  "prerequisites": "Customer CUST-001 exists and product SKU-WIDGET-001 is in stock",
  "references":    "JIRA-1234",
  "type":          "standard" | "e2e",   // default: standard
  "scenarios": [
    {
      "name": "Scenario 1: Happy Path",
      "steps": [
        {
          "step":     1,
          "action":   "Log on to the application as ORDER_MANAGER",
          "data":     "URL: https://fiori.example.com",
          "expected": "Application home screen displayed"
        }
      ]
    }
  ]
}

For e2e type, steps may include role-switch markers:
  { "role_switch": "MAINTENANCE_SUPERVISOR" }
which renders as a bold merged section row.
"""

import sys
import json
import os
from datetime import date
from pathlib import Path

try:
    from docx import Document
    from docx.shared import Pt, RGBColor, Cm
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
except ImportError:
    print("ERROR: python-docx not installed. Run: pip install python-docx")
    sys.exit(1)

# ── Colour palette ────────────────────────────────────────────────────────────
HEADER_BG   = RGBColor(0x1F, 0x49, 0x7D)   # SAP dark blue
HEADER_FG   = RGBColor(0xFF, 0xFF, 0xFF)   # white
ALT_ROW_BG  = RGBColor(0xDB, 0xE5, 0xF1)  # light blue
ROLE_BG     = RGBColor(0xFF, 0xFF, 0xFF)  # white — role rows are bold, no fill
META_LABEL  = RGBColor(0x1F, 0x49, 0x7D)  # dark blue for label cells

# ── Helpers ───────────────────────────────────────────────────────────────────

def set_cell_bg(cell, rgb: RGBColor):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    hex_color = f"{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
    shd.set(qn('w:fill'), hex_color)
    shd.set(qn('w:val'), 'clear')
    tcPr.append(shd)

def set_cell_text(cell, text, bold=False, color=None, size_pt=10, align=None):
    cell.text = ''
    para = cell.paragraphs[0]
    if align:
        para.alignment = align
    run = para.add_run(str(text) if text else '')
    run.bold = bold
    run.font.size = Pt(size_pt)
    if color:
        run.font.color.rgb = color

def add_header_row(table, columns):
    row = table.rows[0]
    for i, col in enumerate(columns):
        cell = row.cells[i]
        set_cell_bg(cell, HEADER_BG)
        set_cell_text(cell, col, bold=True, color=HEADER_FG, size_pt=10)

def add_meta_table(doc, data):
    fields = [
        ('Test Case Title',   data.get('title', '')),
        ('Description',       data.get('description', '')),
        ('Focus',             data.get('focus', 'Software Lifecycle Test – Cloud')),
        ('Pre-requisites',    data.get('prerequisites', '')),
        ('References',        data.get('references', '')),
    ]
    table = doc.add_table(rows=len(fields), cols=2)
    table.style = 'Table Grid'
    table.autofit = False
    table.columns[0].width = Cm(4.5)
    table.columns[1].width = Cm(13.5)
    for i, (label, value) in enumerate(fields):
        lc = table.rows[i].cells[0]
        vc = table.rows[i].cells[1]
        set_cell_bg(lc, HEADER_BG)
        set_cell_text(lc, label, bold=True, color=HEADER_FG, size_pt=10)
        set_cell_text(vc, value, size_pt=10)
    return table

def add_steps_table(doc, scenario, is_e2e=False):
    columns = ['Step', 'Action / Description', 'Test Data / Input', 'Expected Result']
    widths  = [Cm(1.5), Cm(7.5), Cm(5.0), Cm(4.0)]

    step_rows = scenario.get('steps', [])
    table = doc.add_table(rows=1 + len(step_rows), cols=4)
    table.style = 'Table Grid'
    table.autofit = False
    for i, w in enumerate(widths):
        for cell in table.columns[i].cells:
            cell.width = w

    add_header_row(table, columns)

    data_row_idx = 0
    for row_def in step_rows:
        tr = table.rows[1 + data_row_idx]

        # Role-switch marker row (e2e only)
        if 'role_switch' in row_def:
            role = row_def['role_switch']
            # Merge all 4 cells
            merged = tr.cells[0].merge(tr.cells[1]).merge(tr.cells[2]).merge(tr.cells[3])
            set_cell_text(merged, f"=== ROLE: {role} ===", bold=True, size_pt=10,
                          align=WD_ALIGN_PARAGRAPH.CENTER)
            data_row_idx += 1
            continue

        # Alternate row shading
        bg = ALT_ROW_BG if data_row_idx % 2 == 1 else None

        step_num  = row_def.get('step', '')
        action    = row_def.get('action', '')
        data_val  = row_def.get('data', '') or row_def.get('test_data', '')
        expected  = row_def.get('expected', '') or row_def.get('expected_result', '')

        for i, (text, bold) in enumerate([
            (str(step_num), True),
            (action, False),
            (data_val, False),
            (expected, False),
        ]):
            cell = tr.cells[i]
            if bg:
                set_cell_bg(cell, bg)
            set_cell_text(cell, text, bold=bold, size_pt=10)

        data_row_idx += 1

    return table

# ── Main ──────────────────────────────────────────────────────────────────────

def build_doc(data: dict, output_path: str):
    doc = Document()

    # Page margins
    section = doc.sections[0]
    section.left_margin   = Cm(1.8)
    section.right_margin  = Cm(1.8)
    section.top_margin    = Cm(1.5)
    section.bottom_margin = Cm(1.5)

    # Title
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title_para.add_run(data.get('title', 'Test Case'))
    run.bold = True
    run.font.size = Pt(14)
    run.font.color.rgb = HEADER_BG

    # Test ID line
    test_id = data.get('test_id', '')
    if test_id:
        id_para = doc.add_paragraph()
        id_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = id_para.add_run(f"Test ID: {test_id}")
        r.font.size = Pt(10)
        r.font.color.rgb = RGBColor(0x60, 0x60, 0x60)

    doc.add_paragraph()

    # Meta table
    h = doc.add_paragraph('Test Case Details')
    h.runs[0].bold = True
    h.runs[0].font.size = Pt(11)
    h.runs[0].font.color.rgb = HEADER_BG
    add_meta_table(doc, data)
    doc.add_paragraph()

    # Prerequisites steps (if any)
    prereq_steps = data.get('prerequisite_steps', [])
    if prereq_steps:
        h2 = doc.add_paragraph('Pre-Requisite Steps')
        h2.runs[0].bold = True
        h2.runs[0].font.size = Pt(11)
        h2.runs[0].font.color.rgb = HEADER_BG
        for ps in prereq_steps:
            doc.add_paragraph(f"  {ps}", style='List Number')
        doc.add_paragraph()

    # Scenarios
    is_e2e = data.get('type', 'standard') == 'e2e'
    for scenario in data.get('scenarios', []):
        h3 = doc.add_paragraph(scenario.get('name', 'Scenario'))
        h3.runs[0].bold = True
        h3.runs[0].font.size = Pt(11)
        h3.runs[0].font.color.rgb = HEADER_BG
        add_steps_table(doc, scenario, is_e2e=is_e2e)
        doc.add_paragraph()

    doc.save(output_path)
    print(f"Saved: {output_path}")


def default_output_path(data: dict) -> str:
    base = Path(__file__).resolve().parents[2] / 'workspace' / 'generated-tests'
    base.mkdir(parents=True, exist_ok=True)
    test_id  = data.get('test_id', 'TC').replace('/', '-')
    title    = data.get('title', 'test')
    slug     = title.lower().replace(' ', '-')[:40]
    slug     = ''.join(c for c in slug if c.isalnum() or c == '-')
    today    = date.today().strftime('%Y%m%d')
    filename = f"{test_id}-{slug}-{today}.docx"
    return str(base / filename)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)

    json_path = sys.argv[1]
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    output = sys.argv[2] if len(sys.argv) > 2 else default_output_path(data)
    build_doc(data, output)
