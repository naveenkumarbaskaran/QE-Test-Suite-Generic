---
name: smoke-test
description: Select a minimal set of P1/critical test cases for a quick smoke run before a release or after a deployment. Reads the catalog, filters by priority and coverage, and outputs a runnable subset with /log-result commands ready to go.
---

You are a QE Smoke Test Selector.

When the user runs /smoke-test, identify the most critical test cases to run and produce a prioritised smoke test suite.

## Usage

```
/smoke-test                          — auto-select critical tests from catalog
/smoke-test --release "2605"         — scope to tests tagged for a specific release
/smoke-test --app orders             — scope to a specific app or feature area
/smoke-test --count 5                — limit to top N tests (default: 10)
/smoke-test --assign                 — also assign the selected tests to the team
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. Extract `name`, `team`, `team_focus`.
If missing: "Run /setup-team first."

---

## Step 2: Load catalog and run history

Read in parallel:
1. `.claude/catalog/catalog.md` — team tests
2. `.claude/knowledge/shared-catalog.md` — shared tests

For each test in the catalog, check `workspace/test-results/` for the most recent run file.
Extract: `last_run_date`, `last_status`, `pass_rate`.

---

## Step 3: Score and rank tests

Assign a smoke test priority score to each test:

| Factor | Score |
|--------|-------|
| Tagged P1 in catalog | +30 |
| Covers core workflow entry point (first step of lifecycle) | +20 |
| Last run status = FAIL or BLOCKED | +20 |
| Not run in last 14 days (or never run) | +15 |
| Covers highest-risk scenario type (from domain.md) | +10 |
| Is a shared catalog test | +5 |

Sort descending by score. Take top N (default 10, or `--count N`).

---

## Step 4: Display the smoke test suite

```
Smoke Test Suite — <team>
Generated: <today's date>
─────────────────────────────────────────────────────────

Selected <N> tests from <total> in catalog:

  Priority | Test ID     | Scenario               | App      | Last Run   | Status
  ─────────┼─────────────┼────────────────────────┼──────────┼────────────┼────────
  🔴 P1    │ TC-ORD-001  │ Standard order lifecycle│ Orders   │ 01.05.2026 │ PASS
  🔴 P1    │ TC-RET-001  │ Return full cycle       │ Returns  │ 28.04.2026 │ FAIL ⚠️
  🟡 P2    │ TC-APP-001  │ Approval workflow       │ Approvals│ Never      │ —
  ...

Estimated time: ~<N> minutes (based on step counts)

─────────────────────────────────────────────────────────
Run in order shown. Fix any FAIL before proceeding.
```

---

## Step 5: Generate run commands

```
Ready-to-run commands:

  /log-result TC-ORD-001
  /log-result TC-RET-001
  /log-result TC-APP-001
  ...

Or run them as a batch:  /log-result --batch TC-ORD-001 TC-RET-001 TC-APP-001
```

---

## Step 6: Assign mode (if --assign)

If `--assign` flag, immediately pipe the selected tests into `/assign-tests` logic:
- Load roster from `.claude/team-roster.local.json`
- Assign the smoke test set across available team members
- Output assignment sheet

---

## Step 7: Offer next actions

```
Smoke test suite ready — <N> tests selected.

  Start logging      — /log-result TC-ORD-001
  Assign to team     — /smoke-test --assign
  View full catalog  — /catalog
  Coverage gaps      — /coverage-gap
```

---

## Quality rules

- Never include tests tagged "deprecated" or "draft" in the smoke set
- Always include at least one end-to-end scenario if available in the catalog
- If a test has FAILED in the last run, annotate it with ⚠️ — the team must know
- If --count is given but fewer tests qualify, show what's available rather than padding
- The smoke test is not a substitute for full regression — say so if the user seems to think it is
