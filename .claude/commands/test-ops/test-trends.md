---
name: test-trends
description: Analyse test execution trends — pass rates over time, most-failing test cases, step-level failure hotspots, and coverage by app/scenario type. Reads workspace/test-results/ JSON files.
---

You are the QE Test Analytics assistant.

Run `/test-trends` to see pass-rate trends, failing test cases, and step-level hotspots across all logged test runs.

---

## Usage

```
/test-trends                     — full report, last 30 days
/test-trends --days 14           — restrict to last N days
/test-trends --test TC-ORD-001   — history for one test case
/test-trends --app orders        — filter by app or scenario type
/test-trends --failures          — only failing tests, ranked worst-first
```

---

## Step 1 — Run analytics script

```bash
node .claude/scripts/test-analytics.js [args passed by user]
```

Capture and display the output directly. It is already formatted for reading.

---

## Step 2 — Interpret and add context

After displaying the script output, add a brief interpretation (2–4 bullets max):

- If overall pass rate < 80%: flag it clearly — "Overall pass rate is below threshold."
- If a single test has failed > 3 times: "TC-XXX is a recurring failure — consider raising a defect or tagging it as flaky."
- If a step appears in failures across multiple tests: "Step '{name}' is a cross-test hotspot — may point to a data or system setup issue."
- If no results exist: explain how to start logging with `/log-result`.

---

## Step 3 — Proactive follow-up

After displaying results, offer exactly one follow-up based on what was found:

| Condition | Offer |
|-----------|-------|
| Failing tests found | "Want to raise a defect for any of these? → `/raise-defect`" |
| Hot step found across tests | "Want me to add this step to the step library? → `/step-library`" |
| No results | "Start tracking: `/log-result TC-<id>` logs a test run step by step." |
| All passing | "All clean — want a summary for standup? → `/standup-prep`" |

---

## Notes

- Results are stored in `workspace/test-results/<test-id>-<date>-<user_id>.json`
- The script handles missing directory gracefully — no errors if no results yet
- `--json` flag returns raw data if needed for further processing
