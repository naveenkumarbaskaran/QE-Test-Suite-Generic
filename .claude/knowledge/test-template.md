# Test Case Template — Standard Format
## Output format: Word document (.docx)

---

## Document Structure

The generated test case MUST be a `.docx` Word file following this exact structure.

---

## TABLE 0 — Header (2 columns, 6 rows)

Left column: grey background, bold label text
Right column: white background, plain value text

| Label (left col) | Value (right col) |
|------------------|-------------------|
| Test Case Title | [App Name and ID, e.g., "Order List (ORD-LIST)"] |
| Description | [Brief description of what this test covers] |
| Focus of this Test Case | Functional regression test |
| Pre-requisites | Role [ROLE_NAME] assigned to tester. Environment: [ENV]. Test data: [describe required state] |
| References | [Issue tracker ticket(s) or feature reference — leave blank if none] |
| Glossary | [Special terms, or: General terms to be explained] |

---

## Paragraph: "Test Case Details"

Plain text paragraph inserted between the header table and the test steps table.

---

## TABLE 1 — Test Steps (6 columns)

### Column Headers
| Step number | Description | Additional Data | What to check / Expected Result | Status | Tester note |

### Row Types and Formatting

**Main header row** — spans all 6 columns, dark blue background, white bold text:
```
Test Case Description
```

**Column header row** — grey background, bold text

**Section header row** — spans all 6 columns, bold:
```
Pre-Requisite Steps
```

**Sub-section row** — spans all 6 columns, bold:
```
Scenario N: [Scenario name]
```

**Step data row** — normal text:
- Col 0: step number (1, 2, 3, …)
- Col 1: action description
- Col 2: additional data (field values, IDs, dates — empty if none)
- Col 3: expected result
- Col 4: empty (Status — tester fills in)
- Col 5: empty (Tester note)

---

## Pre-Requisite Steps (always included)

Section header: "Pre-Requisite Steps"

Standard setup steps:
1. Navigate to the application using a user with [ROLE] role → Application loads
2. Verify test data exists: [describe required state] → Test data confirmed
3. [Any additional environment setup]

---

## Scenario Steps (Happy Path)

Sub-section header: "Scenario N: [name]"

**Quality rules for steps:**
- Every verify step after a state change MUST assert the specific status/phase
- Explicit role-switch steps: "Log off as ROLE_A. Log on as ROLE_B."
- Use app names from domain.md, not URLs or internal paths
- Use test data values from test-data.md
- Expected results must be verifiable — specific message, status, field value

---

## Negative Scenario (REQUIRED — minimum 1)

Sub-section: "Negative Scenario: [name]"

At least one scenario covering:
- Invalid input (wrong value, empty mandatory field)
- Unauthorised action (wrong role)
- Wrong state (action attempted on incorrect status)

Expected result: specific error message or blocking behaviour.

---

## Change Log (end of document)

| Version | Date | Author | Change |
|---------|------|--------|--------|
| 1.0 | DD.MM.YYYY | [Author] | Initial version |
