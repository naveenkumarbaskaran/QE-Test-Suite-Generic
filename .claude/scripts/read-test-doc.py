#!/usr/bin/env python3
"""
read-test-doc.py — Read a generated .docx test case and output structured JSON.

Usage:
    python3 read-test-doc.py <test-case.docx>
    python3 read-test-doc.py <test-case.docx> --summary     # header only, no steps
    python3 read-test-doc.py <test-case.docx> --steps-only  # steps only

Output JSON structure:
{
  "file": "TC-ORD-001-20260101.docx",
  "test_id": "TC-ORD-001",
  "title": "Find Maintenance Orders — Supplier Part Number",
  "description": "...",
  "focus": "...",
  "prerequisites": "...",
  "references": "...",
  "scenario_count": 4,
  "total_steps": 20,
  "scenarios": [
    {
      "name": "Scenario 1: Happy Path",
      "steps": [
        {
          "step": "1",
          "action": "Log on as MAINTENANCE_PLANNER",
          "data": "",
          "expected": "Application launched"
        }
      ]
    }
  ],
  "role_switches": ["MAINTENANCE_PLANNER", "MAINT_SUPERVISOR"],  // e2e only
  "raw_tables": 3
}

Used by /review-test and /coverage-gap to parse existing test docs without
reading the binary manually each time.
"""

import sys
import json
import re
from pathlib import Path

try:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
except ImportError:
    print(json.dumps({"error": "python-docx not installed. Run: pip install python-docx"}))
    sys.exit(1)


# ── Helpers ───────────────────────────────────────────────────────────────────

def cell_text(cell) -> str:
    return ' '.join(p.text.strip() for p in cell.paragraphs if p.text.strip())


def parse_meta_table(table) -> dict:
    """Parse the header/meta table (2-column: label | value)."""
    meta = {}
    label_map = {
        'test case title': 'title',
        'description':     'description',
        'focus':           'focus',
        'pre-requisites':  'prerequisites',
        'prerequisites':   'prerequisites',
        'references':      'references',
        'test id':         'test_id',
    }
    for row in table.rows:
        if len(row.cells) < 2:
            continue
        label = cell_text(row.cells[0]).lower().strip()
        value = cell_text(row.cells[1]).strip()
        mapped = label_map.get(label)
        if mapped:
            meta[mapped] = value
    return meta


def parse_steps_table(table) -> list:
    """Parse a 4-column steps table. Returns list of step dicts."""
    steps = []
    header_seen = False
    for row in table.rows:
        texts = [cell_text(c) for c in row.cells]

        # Skip header row
        if not header_seen:
            if any('step' in t.lower() or 'action' in t.lower() for t in texts):
                header_seen = True
                continue

        if not any(texts):
            continue

        # Role-switch rows: all text in first cell, others empty
        if len(set(texts)) <= 2 and texts[0].startswith('==='):
            steps.append({'role_switch': texts[0].strip('= ').replace('ROLE:', '').strip()})
            continue

        # Normal step row: Step | Action | Data | Expected
        if len(row.cells) >= 4:
            steps.append({
                'step':     texts[0],
                'action':   texts[1],
                'data':     texts[2],
                'expected': texts[3],
            })
        elif len(row.cells) == 3:
            steps.append({'step': texts[0], 'action': texts[1], 'expected': texts[2], 'data': ''})

    return steps


def infer_scenario_name(paragraphs_before_table: list) -> str:
    """Find the nearest heading paragraph before a steps table."""
    for para in reversed(paragraphs_before_table):
        t = para.text.strip()
        if t and len(t) < 120:
            return t
    return 'Scenario'


# ── Main parser ───────────────────────────────────────────────────────────────

def parse_docx(file_path: str, summary_only=False, steps_only=False) -> dict:
    doc = Document(file_path)
    result = {
        'file':           Path(file_path).name,
        'test_id':        '',
        'title':          '',
        'description':    '',
        'focus':          '',
        'prerequisites':  '',
        'references':     '',
        'scenario_count': 0,
        'total_steps':    0,
        'scenarios':      [],
        'role_switches':  [],
        'raw_tables':     len(doc.tables),
    }

    # Try to derive test_id from filename
    stem = Path(file_path).stem  # e.g. TC-ORD-001-20260101
    m = re.match(r'^(TC-[A-Za-z0-9\-]+?)(?:-\d{8})?$', stem)
    if m:
        result['test_id'] = m.group(1)

    # Walk document body in order (paragraphs and tables interleaved)
    body_elements = doc.element.body
    paragraphs_seen = []
    meta_parsed = False
    scenarios = []
    current_scenario_name = None

    for child in body_elements:
        tag = child.tag.split('}')[-1]

        if tag == 'p':
            para = Paragraph(child, doc)
            text = para.text.strip()
            if text:
                paragraphs_seen.append(para)
                # Detect scenario headings
                if re.match(r'^Scenario\s+\d+', text, re.IGNORECASE) or 'scenario' in text.lower():
                    current_scenario_name = text

        elif tag == 'tbl':
            table = Table(child, doc)
            if not table.rows:
                continue

            # First table: check if it's the meta table (2 cols, first col is label)
            if not meta_parsed and len(table.columns) == 2:
                meta = parse_meta_table(table)
                if meta:
                    result.update(meta)
                    meta_parsed = True
                    continue

            # Otherwise treat as a steps table
            if summary_only:
                continue

            steps = parse_steps_table(table)
            if not steps:
                continue

            # Get scenario name from preceding paragraph
            name = current_scenario_name or infer_scenario_name(paragraphs_seen)
            scenarios.append({'name': name, 'steps': steps})
            current_scenario_name = None

    # Derive test_id from title if not found in filename
    if not result['test_id'] and result.get('title'):
        slug = re.sub(r'[^a-z0-9]+', '-', result['title'].lower()).strip('-')[:40]
        result['test_id'] = f"TC-{slug}"

    # Collect role switches (e2e detection)
    role_switches = []
    for sc in scenarios:
        for step in sc.get('steps', []):
            if 'role_switch' in step:
                role = step['role_switch']
                if role not in role_switches:
                    role_switches.append(role)

    result['scenarios']      = scenarios if not summary_only else []
    result['scenario_count'] = len(scenarios)
    result['total_steps']    = sum(
        len([s for s in sc['steps'] if 'role_switch' not in s])
        for sc in scenarios
    )
    result['role_switches'] = role_switches

    if steps_only:
        return {'file': result['file'], 'scenarios': result['scenarios']}

    return result


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)

    file_path    = sys.argv[1]
    summary_only = '--summary'    in sys.argv
    steps_only   = '--steps-only' in sys.argv

    if not Path(file_path).exists():
        print(json.dumps({'error': f'File not found: {file_path}'}))
        sys.exit(1)

    result = parse_docx(file_path, summary_only=summary_only, steps_only=steps_only)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
