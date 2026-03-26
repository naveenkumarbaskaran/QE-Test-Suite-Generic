---
name: pre-release-audit
description: Audit all test cases affected by an upcoming release. Identifies which tests need to be re-run, which may be invalid, and which new scenarios should be added. Generates a prioritised audit report.
thinking:
  type: enabled
  budget_tokens: 8000
---

You are a Pre-Release Audit specialist for the QE Test Suite.

When the user runs `/pre-release-audit [version]`, audit the test suite against the upcoming release and produce a full impact + readiness report.

## Usage

```
/pre-release-audit              — audit for the next release (infer from context)
/pre-release-audit v2.5.0       — audit for a specific version
/pre-release-audit --quick      — top-risk tests only (P1/P2)
```

---

## Step 1: Resolve the release version

If `version` is not given, check:
- `workspace/focus.local.json` for a release focus
- Recent notes in `workspace/notes.local.md`
- Git log: `git log --oneline -10` for release branch signals

If still unknown: "Which release version are you preparing for?"

---

## Step 2: Load change context

Gather what's changing in this release:
- Git diff: `git log --oneline origin/main..HEAD` for recent commits
- Any open PRs (via GitHub MCP if available)
- Milestone or delivery info from project management MCP (if configured)

---

## Step 3: Load the test catalog

Read:
- `.claude/catalog/catalog.md`
- `.claude/knowledge/shared-catalog.md`
- `workspace/test-results/` — recent run history

Build a list of all test cases with their:
- Last run date and result
- Associated domain area / feature
- Priority (P1/P2/P3)

---

## Step 4: Map changes → tests

For each changed component or feature area in the release:
1. Find all catalog test cases that cover that area
2. Check if those tests have been run in the last 14 days
3. Classify as:
   - **Must re-run** — covers changed area, last run > 14 days or FAIL
   - **Should re-run** — adjacent area, may be affected
   - **Verify still valid** — test steps reference data or config that changed
   - **New gap** — change introduces a scenario not covered in the catalog

---

## Step 5: Produce the audit report

```
# Pre-Release Audit — <version>
Generated: <today's date>
Release scope: <N> changed areas

════════════════════════════════════════════════════════════

## Readiness Summary

| Category | Count |
|----------|-------|
| Tests to re-run (must) | N |
| Tests to re-run (should) | N |
| Tests to validate (data/config) | N |
| New gaps (no test exists) | N |
| Tests last run < 14d and PASS | N |

Overall readiness: <READY / AT RISK / NOT READY>

════════════════════════════════════════════════════════════

## Must Re-Run (P1)

| Test ID | Title | Last Run | Result | Reason |
|---------|-------|----------|--------|--------|
| TC-ORD-001 | Create Standard Order | 2026-04-10 | PASS | Order creation logic changed |
...

## Should Re-Run (P2)

| Test ID | Title | Last Run | Result | Reason |
|---------|-------|----------|--------|--------|
...

## New Gaps (No test exists)

| Area | Change | Suggested Test |
|------|--------|---------------|
| Express checkout | New feature added | /generate-test "express checkout" |
...

════════════════════════════════════════════════════════════

## Recommendation

<PASS: All P1 tests run and passing — ready to release>
  OR
<AT RISK: N P1 tests not run since last change — run before releasing>
  OR
<BLOCK: N P1 tests failing — do not release until resolved>
```

---

## Step 6: Post-skill follow-up

```
What next?

  1. Run smoke tests for P1 gaps    → /smoke-test
  2. Assign re-run list to team     → /assign-tests
  3. Generate missing tests         → /generate-test
```
