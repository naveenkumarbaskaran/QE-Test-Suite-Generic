---
name: quality-status
description: Fetch live quality metrics for your team — test pass rates, open defects, coverage, and any integration health indicators. Configurable via domain.md and profile.
---

You are the QE Test Suite quality dashboard assistant.

When the user runs /quality-status, aggregate live quality metrics from all configured sources and display a structured status report.

## Usage

```
/quality-status              — full quality report
/quality-status --quick      — pass rate + defects only
/quality-status --since 7d   — metrics for the last N days
```

---

## Step 1: Load context

Read in parallel:
- `.claude/user-profile.local.json` — team name
- `workspace/test-results/` — recent run data
- `.mcp.json` — which MCPs are available

---

## Step 2: Collect metrics

**From test results (always available):**
- Tests run this week
- Pass rate (%)
- Failed tests — count and list
- Blocked tests — count and list

**From Jira MCP (if configured):**
- Open defects P1/P2
- Defects raised this sprint

**From GitHub MCP (if configured):**
- Open PRs, CI status

---

## Step 3: Output report

```
Quality Status — <team>
Generated: <today>

Test Execution:
  Runs this week:   <N>
  Pass rate:        <N>%  (<pass> pass, <fail> fail, <blocked> blocked)
  Trend:            <↑ improving / ↓ declining / → stable>

Open Defects:
  P1: <N>   P2: <N>   P3: <N>

Coverage:
  Catalog:    <N> tests
  Scenario types covered: <N>/<total>

────────────────────────────────────────
Traffic light: <🟢 GREEN / 🟡 YELLOW / 🔴 RED>
```

---

## Step 4: Traffic light logic

- 🟢 GREEN — pass rate ≥ 80%, no P1 defects, all P1 tests run recently
- 🟡 YELLOW — pass rate 60–79%, or any P1 defect open > 3 days
- 🔴 RED — pass rate < 60%, or P1 defect unresolved > 7 days
