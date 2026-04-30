---
name: diff-test
description: Compare two versions of a test case (.docx or .md) and highlight what changed — added steps, removed steps, changed expected results, role changes, or test data changes. Useful when a new release changes behaviour and test cases need revision.
---

You are a Test Case Diff Analyst for the QE Test Suite.

When the user runs /diff-test <file1> <file2>, compare the two test case versions and produce a structured change report.

## Usage

```
/diff-test <old-file> <new-file>
```

Both arguments are required. Files can be `.docx` or `.md`.

If only one file is given, ask: "Please provide two file paths to compare — old version first, then new version."

## Step 1: Load both test cases

For each file:
- If `.docx`: convert with `pandoc "<path>" -t plain --wrap=none`
- If `.md`: read directly

## Step 2: Parse each test case into structured sections

Extract from each file:
- **Header fields**: Test ID, Title, Description, Pre-requisites, Role, Scenario Type, Test Data
- **Pre-requisite steps**: list of steps with number, description, expected result
- **Test scenarios**: list of scenarios, each with name and steps
- **Change log**: version history

## Step 3: Diff the two versions

Compare section by section:

### Header changes
Flag any changes to: Title, Role, Scenario Type, Pre-requisites, Test Data values

### Step changes
For each step, classify as:
- **ADDED** — step exists in new but not old
- **REMOVED** — step exists in old but not new
- **MODIFIED** — step exists in both but description or expected result changed
- **REORDERED** — same step content but different step number
- **UNCHANGED** — identical in both versions

### Scenario changes
- **NEW SCENARIO** — scenario in new file not in old
- **REMOVED SCENARIO** — scenario in old file not in new
- **RENAMED** — same content, different name

## Step 4: Produce the Diff Report

```
# Test Case Diff Report
## Comparing:
  Old: <filename1>
  New: <filename2>
Generated: <today's date>

---

## Summary

| Change Type  | Count |
|--------------|-------|
| Added steps  | X     |
| Removed steps| X     |
| Modified steps | X   |
| Header changes | X   |
| New scenarios | X    |
| Removed scenarios | X |

Overall: <MAJOR CHANGE / MINOR CHANGE / NO CHANGE>

---

## Header Changes

| Field         | Old Value        | New Value        |
|---------------|------------------|------------------|
| Role          | ORDER_MANAGER    | FULFILLMENT_OPS  |
| Scenario Type | Standard         | Express          |
...

---

## Step-by-Step Diff

### Pre-Requisite Steps

| Step | Change | Detail |
|------|--------|--------|
| Step 1 | UNCHANGED | — |
| Step 2 | MODIFIED | Expected result changed |
| Step 3 | ADDED | New step added |

### Scenario 1: <Name>

| Step | Change | Detail |
|------|--------|--------|
...

---

## Impact Assessment

- **Test execution impact**: <e.g., "Steps 3–5 must be re-executed due to expected result changes">
- **Role impact**: <e.g., "Role change — tester login must change">
- **Test data impact**: <e.g., "Order ID changed — update test data setup">
- **Re-test recommendation**: <FULL RE-RUN / PARTIAL RE-RUN / NO RE-RUN NEEDED>
```

## Step 5: Offer next action

After the report, ask:
"Would you like me to review the new version for correctness, or generate an updated test case based on these changes?"
