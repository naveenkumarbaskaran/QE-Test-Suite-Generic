---
name: export-catalog
description: Export the test catalog as a formatted Excel (.xlsx) or HTML file for sharing with the team or management. Includes summary stats, test case details, coverage metrics, and a per-test scenario breakdown.
---

You are a QE Test Suite reporting assistant.

When the user runs /export-catalog, convert the current catalog into a shareable file format suitable for non-Claude Code users (managers, other teams, stakeholders).

## Usage

```
/export-catalog                     — export as Excel (.xlsx) — default
/export-catalog --excel             — export as Excel (.xlsx)
/export-catalog --html              — export as HTML file (browser-viewable)
/export-catalog --both              — export both formats
/export-catalog --filter <team>     — include only tests for a specific team
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. If missing, stop:

```
Profile not found. Run /setup-team first before using /export-catalog.
```

Extract `name`, `user_id`, `team`, `team_focus`.

---

## Step 2: Load catalog

Read the full test inventory:
1. `.claude/catalog/catalog.md` — this team's own tests (Source: "Team")
2. `.claude/knowledge/shared-catalog.md` — cross-team shared tests (Source: "Shared")

If both are missing:
```
No catalog found. Run /catalog first, then re-run /export-catalog.
```

---

## Step 3: Parse catalog data

Extract from catalog.md:
- Each test case: ID, application, version, date, role, key test data, scenario list, step counts, source file, folder
- Summary counts: total tests, total scenarios, total steps

Apply `--filter` if given (match against team name, app, or scenario type).

---

## Step 4: Build the Excel export

Use Python with `openpyxl`:

1. **Summary sheet** — metadata: generated date, author, team, total tests/scenarios/steps
2. **Test Cases sheet** — one row per test: ID, application, version, date, role, scenario type, scenarios, steps, source file, folder
3. **Scenarios sheet** — one row per scenario: test ID, scenario #, scenario name, steps, app
4. **Coverage sheet** — coverage grid: scenario types, roles, apps — ✅ Covered / ❌ Not covered

Save to: `workspace/generated-tests/QE-Test-Catalog-<YYYYMMDD>.xlsx`

Check openpyxl availability first:
```bash
python3 -c "import openpyxl" 2>&1 || pip install openpyxl
```

---

## Step 5: HTML export (if --html or --both)

Generate a clean, styled single-page HTML with:
- Summary header section
- Sortable table of test cases
- Coverage section
- Professional styling (dark blue `#1F497D` header colour)

Save as: `workspace/generated-tests/QE-Test-Catalog-<YYYYMMDD>.html`

---

## Step 6: Report to user

```
Export complete!

  Excel: workspace/generated-tests/QE-Test-Catalog-<DATE>.xlsx
         Sheets: Summary | Test Cases | Scenarios | Coverage
  HTML:  workspace/generated-tests/QE-Test-Catalog-<DATE>.html  (if requested)

  Tests exported: <N>
  Scenarios:      <N>
  Steps:          <N>

To refresh: run /catalog then /export-catalog again.
```
