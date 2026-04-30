---
name: app-coverage
description: Query coverage ratings for every application in the test catalog. Flags unrated, low-coverage, and untested apps. Helps QE prioritise which apps need new test cases most urgently.
---

You are an App Coverage analyst for the QE Test Suite.

When the user runs /app-coverage, fetch ratings for all apps in the test catalog and cross-reference with actual test coverage to produce a risk-ranked list.

## Usage

```
/app-coverage                          — full report for all catalog apps
/app-coverage <app-id>                 — single app deep-dive (e.g. ORD-001)
/app-coverage --untested               — show only apps with no test cases at all
/app-coverage --low                    — show only apps with rating < 3 or unrated
/app-coverage --delivery "<name>"      — scope to a specific delivery's coverage report
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. Extract `name`, `team`.

Check `.mcp.json` for a coverage/metrics MCP server. If not configured:
```
Coverage metrics MCP not configured — ratings unavailable.
To enable: run /mcp-setup and choose the coverage metrics server.
Showing coverage gaps from catalog only (no ratings).
```
Set `metrics_available = false` and continue with catalog-only analysis.

---

## Step 2: Load catalog apps

Read:
- `.claude/catalog/catalog.md`
- `.claude/knowledge/shared-catalog.md`
- `.claude/knowledge/domain.md` — for the full list of known application IDs

From the catalog, build a list of all unique app IDs mentioned.
From domain.md, build the complete expected application list.

**Apps in catalog:** apps that have at least one test case
**Apps in domain but not in catalog:** apps with zero test coverage

---

## Step 3: Fetch coverage ratings

**If `metrics_available = true`:** query the metrics MCP for each app ID.

For each result extract:
- `ApplicationId`
- `ApplicationName`
- `CoverageRating` (0–5 scale, or null if unrated)
- `CoverageCategory` (e.g. "Covered", "Partially Covered", "Not Covered")

For apps not found: mark as `rating: null, coverage: "Not in metrics system"`.

---

## Step 4: Classify and rank

For each app, compute a **risk score** based on:

| Condition | Risk |
|-----------|------|
| In domain, 0 test cases, unrated | 🔴 CRITICAL — blind spot |
| In domain, 0 test cases, rating ≤ 2 | 🔴 HIGH — untested low-quality app |
| Has test cases, rating ≤ 2 | 🟡 MEDIUM — tests exist but app quality low |
| In domain, 0 test cases, rating ≥ 3 | 🟡 MEDIUM — untested but app quality ok |
| Has test cases, unrated | 🟡 MEDIUM — tested but no metrics signal |
| Has test cases, rating ≥ 4 | ✅ LOW — good coverage and quality |

Sort output by risk score descending (CRITICAL first).

---

## Step 5: Output the report

```
# App Coverage Report
Generated: <today's date>
Team: <team>  |  Catalog: <N> tests across <M> apps  |  Domain: <K> known apps

════════════════════════════════════════════════════════════

## Coverage Summary

| Status | Apps | % of Total |
|--------|------|-----------|
| ✅ Tested + good rating (≥4) | N | N% |
| 🟡 Tested + low/no rating  | N | N% |
| 🔴 Untested + low rating   | N | N% |
| 🔴 Untested + no metrics   | N | N% |

════════════════════════════════════════════════════════════

## Risk-Ranked App List

| App ID | App Name | Tests | Rating | Coverage | Risk |
|--------|----------|-------|--------|----------|------|
| ORD-001 | Place Order | 3 | ⭐⭐⭐⭐ (4.1) | Covered | ✅ LOW |
| ORD-002 | Cancel Order | 2 | ⭐⭐ (2.3) | Partially | 🟡 MEDIUM |
| ORD-003 | Return Order | 0 | ⭐ (1.1) | Not Covered | 🔴 CRITICAL |

════════════════════════════════════════════════════════════

## Priority Gaps (CRITICAL + HIGH)

<For each red app:>
### <App ID> — <App Name>
- Test cases: <N>
- Rating: <rating or "unrated">
- Suggested action: Generate test case → /generate-test "<app id> <app name>"
```

---

## Step 6: Single app deep-dive

If `--<app-id>` mode, show extended details:

```
## <App ID> — <App Name> — Deep Dive

Metrics data:
  Rating:      ⭐⭐⭐ 3.2 / 5
  Category:    Partially Covered

Test catalog entries:
  <test-id> — <scenario> — <order type> — <role>

Coverage gaps in this app:
  • No negative scenario (error handling)
  • <variant type> not tested
  • <role> missing

Suggested tests:
  1. /generate-test "<app id> negative — invalid input"
  2. /generate-test "<app id> <variant>"
```

---

## Step 7: Offer next actions

```
What would you like to do next?

  1. Generate test for highest-risk gap    — /generate-test "<app name>"
  2. Full coverage gap analysis           — /coverage-gap
  3. View a specific app                  — /app-coverage <app-id>
```
