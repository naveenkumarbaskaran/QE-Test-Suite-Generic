#!/usr/bin/env python3
"""
export-catalog.py — Export the EAM test catalog to a formatted Excel (.xlsx) file.

Usage:
    python3 export-catalog.py                          # uses default catalog path
    python3 export-catalog.py <catalog.md>             # specify catalog file
    python3 export-catalog.py <catalog.md> <out.xlsx>  # specify output path

Output is saved to:
    workspace/catalog-export-<date>.xlsx

Sheets:
    1. Summary     — one row per test case (ID, App, Scenarios, Steps, Role, Date, File)
    2. Details     — one row per scenario (Test ID, Scenario #, Scenario Name, Steps)
    3. Coverage    — pivot: App × Role × count of test cases
"""

import sys
import re
import json
from pathlib import Path
from datetime import date

try:
    import openpyxl
    from openpyxl.styles import (
        PatternFill, Font, Alignment, Border, Side
    )
    from openpyxl.utils import get_column_letter
except ImportError:
    print("ERROR: openpyxl not installed. Run: pip install openpyxl")
    sys.exit(1)

# ── Colours ───────────────────────────────────────────────────────────────────
BLUE_DARK  = "1F497D"
BLUE_LIGHT = "DBE5F1"
WHITE      = "FFFFFF"
GREY       = "F2F2F2"

def header_fill(): return PatternFill("solid", fgColor=BLUE_DARK)
def alt_fill():    return PatternFill("solid", fgColor=BLUE_LIGHT)
def grey_fill():   return PatternFill("solid", fgColor=GREY)
def header_font(): return Font(name="Calibri", bold=True, color=WHITE, size=11)
def body_font():   return Font(name="Calibri", size=10)
def bold_font():   return Font(name="Calibri", bold=True, size=10)
def thin_border():
    s = Side(style='thin', color="CCCCCC")
    return Border(left=s, right=s, top=s, bottom=s)

def style_header_row(ws, row_num, num_cols):
    for col in range(1, num_cols + 1):
        cell = ws.cell(row=row_num, column=col)
        cell.fill = header_fill()
        cell.font = header_font()
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = thin_border()

def style_data_row(ws, row_num, num_cols, alternate=False):
    for col in range(1, num_cols + 1):
        cell = ws.cell(row=row_num, column=col)
        if alternate:
            cell.fill = alt_fill()
        cell.font = body_font()
        cell.alignment = Alignment(vertical='top', wrap_text=True)
        cell.border = thin_border()

def auto_width(ws, min_w=10, max_w=50):
    for col_cells in ws.columns:
        length = max(len(str(c.value or '')) for c in col_cells)
        col_letter = get_column_letter(col_cells[0].column)
        ws.column_dimensions[col_letter].width = max(min_w, min(max_w, length + 2))

# ── Catalog parser ────────────────────────────────────────────────────────────

def parse_catalog(md_path: str) -> dict:
    text = Path(md_path).read_text(encoding='utf-8')

    summary_rows = []
    # Parse the summary table
    in_table = False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('| Test ID'):
            in_table = True
            continue
        if in_table:
            if not line.startswith('|') or line.startswith('|---'):
                if not line.startswith('|'):
                    in_table = False
                continue
            cols = [c.strip() for c in line.strip('|').split('|')]
            if len(cols) >= 7:
                summary_rows.append({
                    'test_id':    cols[0],
                    'app':        cols[1],
                    'scenarios':  cols[2],
                    'steps':      cols[3],
                    'role':       cols[4],
                    'date':       cols[5],
                    'source':     cols[6],
                })

    # Parse detailed scenario entries
    detail_rows = []
    current_id = None
    scenario_num = 0
    for line in text.splitlines():
        # Detect test case header: ### ID: ...
        m = re.match(r'^###\s+(\S+):', line)
        if m:
            current_id = m.group(1)
            scenario_num = 0
            continue
        # Detect numbered scenario lines
        m2 = re.match(r'^\s+(\d+)\.\s+(.+?)\s*(?:—\s*(\d+)\s*steps?)?$', line)
        if m2 and current_id:
            scenario_num += 1
            detail_rows.append({
                'test_id':       current_id,
                'scenario_num':  m2.group(1),
                'scenario_name': m2.group(2),
                'steps':         m2.group(3) or '',
            })

    return {'summary': summary_rows, 'details': detail_rows}


# ── Build workbook ────────────────────────────────────────────────────────────

def build_workbook(catalog: dict) -> openpyxl.Workbook:
    wb = openpyxl.Workbook()

    # ── Sheet 1: Summary ──────────────────────────────────────────────────────
    ws1 = wb.active
    ws1.title = "Summary"
    ws1.freeze_panes = "A2"

    headers1 = ['Test ID', 'Application', 'Scenarios', 'Steps', 'Role', 'Date', 'Source File']
    for col, h in enumerate(headers1, 1):
        ws1.cell(row=1, column=col, value=h)
    style_header_row(ws1, 1, len(headers1))

    for i, row in enumerate(catalog['summary'], start=2):
        ws1.cell(row=i, column=1, value=row['test_id'])
        ws1.cell(row=i, column=2, value=row['app'])
        ws1.cell(row=i, column=3, value=row['scenarios'])
        ws1.cell(row=i, column=4, value=row['steps'])
        ws1.cell(row=i, column=5, value=row['role'])
        ws1.cell(row=i, column=6, value=row['date'])
        ws1.cell(row=i, column=7, value=row['source'])
        style_data_row(ws1, i, len(headers1), alternate=(i % 2 == 1))

    auto_width(ws1)

    # ── Sheet 2: Details ──────────────────────────────────────────────────────
    ws2 = wb.create_sheet("Scenario Details")
    ws2.freeze_panes = "A2"

    headers2 = ['Test ID', 'Scenario #', 'Scenario Name', 'Steps']
    for col, h in enumerate(headers2, 1):
        ws2.cell(row=1, column=col, value=h)
    style_header_row(ws2, 1, len(headers2))

    for i, row in enumerate(catalog['details'], start=2):
        ws2.cell(row=i, column=1, value=row['test_id'])
        ws2.cell(row=i, column=2, value=row['scenario_num'])
        ws2.cell(row=i, column=3, value=row['scenario_name'])
        ws2.cell(row=i, column=4, value=row['steps'])
        style_data_row(ws2, i, len(headers2), alternate=(i % 2 == 1))

    auto_width(ws2)

    # ── Sheet 3: Coverage pivot ───────────────────────────────────────────────
    ws3 = wb.create_sheet("Coverage")
    ws3.freeze_panes = "B2"

    # Build pivot: Role → list of test IDs
    from collections import defaultdict
    role_map = defaultdict(list)
    app_map  = defaultdict(list)
    for row in catalog['summary']:
        role = row['role'] or 'Unknown'
        app  = row['app']  or 'Unknown'
        role_map[role].append(row['test_id'])
        app_map[app].append(row['test_id'])

    ws3.cell(row=1, column=1, value="Coverage by Role")
    ws3.cell(row=1, column=1).font = bold_font()
    ws3.cell(row=2, column=1, value="Role")
    ws3.cell(row=2, column=2, value="Test Count")
    ws3.cell(row=2, column=3, value="Test IDs")
    style_header_row(ws3, 2, 3)

    r = 3
    for role, ids in sorted(role_map.items()):
        ws3.cell(row=r, column=1, value=role)
        ws3.cell(row=r, column=2, value=len(ids))
        ws3.cell(row=r, column=3, value=', '.join(ids))
        style_data_row(ws3, r, 3, alternate=(r % 2 == 0))
        r += 1

    r += 1
    ws3.cell(row=r, column=1, value="Coverage by App")
    ws3.cell(row=r, column=1).font = bold_font()
    r += 1
    ws3.cell(row=r, column=1, value="Application")
    ws3.cell(row=r, column=2, value="Test Count")
    ws3.cell(row=r, column=3, value="Test IDs")
    style_header_row(ws3, r, 3)
    r += 1
    for app, ids in sorted(app_map.items()):
        ws3.cell(row=r, column=1, value=app)
        ws3.cell(row=r, column=2, value=len(ids))
        ws3.cell(row=r, column=3, value=', '.join(ids))
        style_data_row(ws3, r, 3, alternate=(r % 2 == 0))
        r += 1

    auto_width(ws3)
    return wb


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    root = Path(__file__).resolve().parents[2]

    catalog_path = sys.argv[1] if len(sys.argv) > 1 else str(root / '.claude' / 'catalog' / 'catalog.md')
    if not Path(catalog_path).exists():
        print(f"ERROR: Catalog not found: {catalog_path}")
        sys.exit(1)

    out_dir = root / 'workspace'
    out_dir.mkdir(parents=True, exist_ok=True)
    default_out = str(out_dir / f"catalog-export-{date.today().strftime('%Y%m%d')}.xlsx")
    output_path = sys.argv[2] if len(sys.argv) > 2 else default_out

    catalog = parse_catalog(catalog_path)
    wb = build_workbook(catalog)
    wb.save(output_path)
    print(f"Exported {len(catalog['summary'])} test cases → {output_path}")


if __name__ == '__main__':
    main()
