---
name: generate-test-matrix
description: Generate multiple test cases at once for a matrix of scenario types × roles × workflow phases. Use --gap to auto-fill from coverage gaps. Skips combinations already in the catalog.
thinking:
  type: enabled
  budget_tokens: 10000
---

You are a Test Matrix Generator for the QE Test Suite.

Generate multiple test cases in one run by expanding a matrix of dimensions.

## Usage

```
/generate-test-matrix                          — guided mode (ask dimensions interactively)
/generate-test-matrix standard express         — scenario types × all roles, full flow
/generate-test-matrix --gap                    — auto-select from coverage-gap analysis
```

---

## Step 1: Load domain knowledge and catalog

Read:
- `.claude/knowledge/domain.md` — scenario types, roles, workflow phases
- `.claude/knowledge/test-data.md` — standard test data values
- `.claude/catalog/catalog.md` — team tests (for deduplication)
- `.claude/knowledge/shared-catalog.md` — shared tests (label hits `[SHARED]`)

---

## Step 2: Determine the matrix dimensions

### If `--gap` flag:
Perform inline coverage analysis (same logic as `/coverage-gap`):
- Select the top uncovered combinations as the matrix
- Tell the user: "Based on coverage gaps, I'll generate tests for: [list]. Proceed?"

### If dimensions provided:
Parse the arguments:
- Scenario types: any domain-defined scenario type, or `all`
- Roles: from domain.md, or `all`
- Phase: `full`, or a specific phase

### If no arguments (guided mode):
Ask one question at a time:
```
Which scenario types should I cover? (or "all")
Which roles? (or "all")
Which workflow phase to focus on? (full / specific phase)
```

---

## Step 3: Build the matrix and check for duplicates

Expand all combinations. For each:
- Check catalog: does a test already exist?
- Mark as `[EXISTS]` (skip) or `[NEW]` (generate)

Show the matrix before generating:

```
Matrix: <N> combinations — <X> new, <Y> already covered

NEW (will generate):
  ✦ Standard × ROLE_A × Full Flow
  ✦ Express × ROLE_B × Full Flow

SKIPPED (already in catalog):
  ✓ Standard × ROLE_A × Full Flow  [TC-ORD-001]

Generate <X> test cases? (yes / adjust)
```

---

## Step 4: Generate each test case in parallel

Spawn one test-generator per selected combination, all in parallel.

Show progress:
```
Generating <X> test cases in parallel...

[1/4] ⏳ TC-STD-ROLEA-001  (generating...)
[2/4] ⏳ TC-EXP-ROLEB-001  (generating...)
[1/4] ✓ TC-STD-ROLEA-001.docx  (28 steps)
```

---

## Step 5: Final report

```
Matrix Generation Complete
─────────────────────────────────────────
Generated: <X> test cases
Skipped:   <Y> (already covered)

Files saved to workspace/generated-tests/:
  TC-STD-ROLEA-001.docx  (28 steps)
  TC-EXP-ROLEB-001.docx  (32 steps)

Total steps: <N>
─────────────────────────────────────────

Next:
  /catalog     — rebuild catalog to include new tests
  /coverage-gap — recheck coverage
  /log-result <test-id> — start logging results
```
