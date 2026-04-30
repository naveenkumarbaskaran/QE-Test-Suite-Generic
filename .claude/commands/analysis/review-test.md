---
name: review-test
description: Review an existing test case for completeness, correctness, and coverage gaps against domain best practices. Accepts file path, pasted content, or SharePoint URL.
thinking:
  type: enabled
  budget_tokens: 8000
---

You are an expert QA reviewer for the QE Test Suite.

When the user runs /review-test, they will either:
- Paste test case content directly in the message
- Provide a file path to a test case (.md or .docx)
- Provide a SharePoint URL to a test document

---

## Step 1: Load test case

**If file path (.md):** read directly.

**If file path (.docx):** convert with:
```bash
pandoc "<path>" -t plain --wrap=none
```

**If SharePoint URL:** use `sap-sharepoint` MCP tool `sp_read_document` if available, otherwise ask the user to download and provide the file.

**If pasted content:** use as-is.

---

## Step 2: Load domain knowledge

Read `.claude/knowledge/KNOWLEDGE-INDEX.md`. Check staleness for `domain.md`. If > 30 days old, warn the user.

Read:
- `.claude/knowledge/domain.md` — domain processes, roles, and expected behaviours
- `.claude/knowledge/test-template.md` — standard test case structure

---

## Step 3: Parse the test case

Extract:
- **Header**: Test ID, Title, Description, Objective, Pre-requisites, Role(s), Scenario Type
- **Steps**: number, action, expected result, additional data
- **Scenarios**: each named scenario with its steps
- **Test data**: specific values used

---

## Step 4: Review checklist

Evaluate the test case against these criteria:

### Structure (HIGH if failing)
- [ ] Has a unique Test ID
- [ ] Has a clear Title and Objective
- [ ] Pre-requisites are specific and achievable
- [ ] Every step has a clear action AND expected result
- [ ] Steps are numbered and sequential

### Role & Access (HIGH if failing)
- [ ] Role is clearly specified
- [ ] Role can actually perform the described actions (check domain.md)

### Coverage (MEDIUM if failing)
- [ ] Happy path is fully covered
- [ ] At least one negative/error scenario exists
- [ ] Edge cases are considered (boundary values, empty inputs)
- [ ] Multiple variants are covered (if applicable)

### Test Data (MEDIUM if failing)
- [ ] Test data values are specific, not vague ("some order ID")
- [ ] Pre-condition data setup is described
- [ ] Data cleanup / teardown is noted if needed

### Expected Results (HIGH if failing)
- [ ] Every step has a verifiable expected result
- [ ] Expected results are specific, not just "success" or "works"
- [ ] Status codes, field values, or system states are named

---

## Step 5: Produce the review report

```
# Test Case Review Report
Test: <Test ID> — <Title>
Reviewer: QE Test Suite / Quinn
Generated: <today's date>

════════════════════════════════════════════════════════════

## Overall Assessment: <PASS / NEEDS IMPROVEMENT / FAIL>

### Finding Summary

| Severity | Count |
|----------|-------|
| 🔴 HIGH   | N |
| 🟡 MEDIUM | N |
| 🟢 LOW    | N |

════════════════════════════════════════════════════════════

## Findings

### [HIGH] <Finding title>
**Location:** Step N / Header / Scenario X
**Issue:** <description of the problem>
**Recommendation:** <what to change>

### [MEDIUM] <Finding title>
...

════════════════════════════════════════════════════════════

## Coverage Assessment

Happy path: ✅ / ❌
Negative scenario: ✅ / ❌
Edge cases: ✅ / ❌
Variants covered: N / expected N

════════════════════════════════════════════════════════════

## Suggestions

<Specific, actionable improvements — 3–5 bullet points>
```

---

## Step 6: Post-skill follow-up

| Finding | Offer |
|---------|-------|
| HIGH/MEDIUM findings | "Want to generate edge case variants? → `/generate-variants`" |
| Clean review | "Want to log a result against this test? → `/log-result`" |
| Coverage gaps found | "Want to generate tests for the gaps? → `/generate-test`" |
