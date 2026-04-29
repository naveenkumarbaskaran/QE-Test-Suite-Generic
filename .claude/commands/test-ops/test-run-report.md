---
name: test-run-report
description: Generate a cross-test sprint/release summary report from all log-result run data. Shows pass rate, failed steps, blocked tests, and trends across multiple test cases. Use after a sprint or before a release sign-off.
---

You are a QE Test Execution Reporting analyst.

When the user runs /test-run-report, aggregate all test run data logged by /log-result and produce a consolidated sprint/release summary report.

## Usage

```
/test-run-report                        — report across all runs ever logged
/test-run-report --sprint "2026-03"     — filter by sprint/month label
/test-run-report --release "2605"       — filter by release tag
/test-run-report --test TC-ORD-001      — single test case deep-dive
/test-run-report --export               — also save report as markdown file
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. If missing, stop:

```
Profile not found. Run /setup-team first before using /test-run-report.
```

Extract `name`, `team`, `team_focus`.

---

## Step 2: Locate run data

Scan for all test run log files in:
- `workspace/test-runs/` — primary location used by /log-result
- `workspace/test-runs/**/*.json` — individual run JSON files

If no files found:
```
No test run data found in workspace/test-runs/.

Start logging test executions with /log-result <test-id>, then re-run this report.
```

---

## Step 3: Parse run files

For each JSON file found, extract:
- `test_id` — test case ID
- `run_date` — when the run was executed
- `run_by` — tester name
- `sprint` / `release` tag (if present)
- Per-step results: step number, status (pass / fail / skip / blocked), tester note
- Overall run status: pass / fail / blocked / partial

Apply any filters from the command arguments (--sprint, --release, --test).

---

## Step 4: Compute metrics

Calculate across all matching runs:

**Overall:**
- Total test cases run
- Total runs (a test can be run multiple times)
- Overall pass rate = (runs where all steps pass) / total runs × 100
- Total steps executed, passed, failed, skipped, blocked

**Per test case:**
- Number of runs
- Latest run status
- Pass rate across all runs
- Most frequently failing step (if any)
- Trend: improving / stable / regressing (compare last 2 runs if available)

**By dimension (if catalog available):**
- Pass rate by scenario type
- Pass rate by role
- Pass rate by app

---

## Step 5: Produce the report

```
# Test Run Report — <team_focus>
Generated: <today's date>
Tester: <name>
Filter: <sprint/release/all>
────────────────────────────────────────────────────────

## Executive Summary

  Tests in scope:     <N>
  Total runs:         <N>
  Overall pass rate:  <XX%>
  Failed:             <N> runs
  Blocked:            <N> runs
  Skipped steps:      <N>

  Status: ✅ READY FOR RELEASE  ← if pass rate ≥ 90% and no P1 failures
       or ⚠️  REVIEW NEEDED     ← if pass rate 70–89% or P1 failures exist
       or ❌ NOT READY          ← if pass rate < 70% or critical tests blocked

────────────────────────────────────────────────────────

## Results by Test Case

| Test ID    | App     | Last Run   | Status     | Pass Rate | Trend        | Failures |
|------------|---------|------------|------------|-----------|--------------|----------|
| TC-ORD-001 | Orders  | 01.05.2026 | ✅ Pass    | 100%      | → Stable     | —        |
| TC-RET-001 | Returns | 28.04.2026 | ❌ Fail    | 67%       | ↘ Regressing | Step 7   |

────────────────────────────────────────────────────────

## Failed & Blocked Steps (Action Required)

### ❌ TC-RET-001 — Step 7: Confirm return
- **Tester note:** Confirmation dialog not appearing
- **Severity:** HIGH (core action)
- **Recommended action:** Raise defect; re-run after fix

────────────────────────────────────────────────────────

## Coverage Metrics

| Dimension        | Tests Run | Pass Rate  |
|------------------|-----------|------------|
| Standard scenario| 3         | 89%        |
| Express scenario | 0         | — (not run)|
| ROLE_A           | 4         | 85%        |
| ROLE_B           | 1         | 100%       |

────────────────────────────────────────────────────────

## Recommendations

1. **Fix before release:** <list failed steps with test ID>
2. **Re-run after fix:** <list affected test cases>
3. **Not yet run (gap):** <list test IDs in catalog with no run data>
4. **Skipped steps to revisit:** <list any skipped steps with reason>

────────────────────────────────────────────────────────

## Run History (last 5 runs per test)

| Date | Test ID | Run By | Status | Steps Pass/Fail/Skip/Block |
|------|---------|--------|--------|---------------------------|
| ...  | ...     | ...    | ...    | ...                        |
```

---

## Step 6: Export (if --export flag given)

Save the report as:
`workspace/test-runs/reports/test-run-report-<YYYYMMDD>.md`

Tell the user the file path.

---

## Step 7: Offer next actions

```
Would you like to:
  1. Drill into a specific failed test — "drill <test-id>"
  2. Re-run a test now — /log-result <test-id>
  3. Raise a defect for a failed step — /raise-defect <test-id> step <N>
  4. Generate missing test cases — /coverage-gap
```
