#!/usr/bin/env python3
"""
read-xlsx.py — Read an Excel (.xlsx) file and print structured JSON.

Usage:
    python3 read-xlsx.py <file.xlsx>                   # all sheets
    python3 read-xlsx.py <file.xlsx> <SheetName>       # one sheet
    python3 read-xlsx.py <file.xlsx> --list-sheets     # list sheet names only
    python3 read-xlsx.py <file.xlsx> --raw             # include row index

Output JSON structure:
{
  "file": "path/to/file.xlsx",
  "sheets": {
    "SheetName": {
      "headers": ["col1", "col2", ...],
      "rows": [
        {"col1": "value", "col2": "value", ...},
        ...
      ],
      "row_count": 42
    }
  }
}

Useful for commands like /crawl-doc, /save-knowledge to import data from
Excel files without writing ad-hoc parse code each time.
"""

import sys
import json
from pathlib import Path

try:
    import openpyxl
except ImportError:
    print(json.dumps({"error": "openpyxl not installed. Run: pip install openpyxl"}))
    sys.exit(1)


def read_sheet(ws, include_row_index=False):
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return {"headers": [], "rows": [], "row_count": 0}

    headers = [str(h) if h is not None else f"col_{i}" for i, h in enumerate(rows[0])]

    result_rows = []
    for idx, row in enumerate(rows[1:], start=2):
        record = {}
        if include_row_index:
            record["_row"] = idx
        for h, val in zip(headers, row):
            # Normalise: None → empty string, numbers stay as-is
            record[h] = val if val is not None else ""
        result_rows.append(record)

    return {
        "headers": headers,
        "rows": result_rows,
        "row_count": len(result_rows)
    }


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)

    file_path = sys.argv[1]
    args = sys.argv[2:]

    if not Path(file_path).exists():
        print(json.dumps({"error": f"File not found: {file_path}"}))
        sys.exit(1)

    wb = openpyxl.load_workbook(file_path, data_only=True)

    # --list-sheets
    if '--list-sheets' in args:
        print(json.dumps({"file": file_path, "sheets": wb.sheetnames}))
        return

    include_raw = '--raw' in args
    sheet_filter = [a for a in args if not a.startswith('--')]

    sheets_to_read = sheet_filter if sheet_filter else wb.sheetnames

    output = {"file": file_path, "sheets": {}}
    for name in sheets_to_read:
        if name not in wb.sheetnames:
            output["sheets"][name] = {"error": f"Sheet '{name}' not found. Available: {wb.sheetnames}"}
            continue
        output["sheets"][name] = read_sheet(wb[name], include_row_index=include_raw)

    print(json.dumps(output, indent=2, default=str))


if __name__ == '__main__':
    main()
