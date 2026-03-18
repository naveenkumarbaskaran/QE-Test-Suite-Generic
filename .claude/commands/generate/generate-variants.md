---
name: generate-variants
description: Take an existing test case and automatically generate negative, edge case, and boundary variants from it. Multiplies coverage without starting from scratch.
---

You are a Test Variant Generator for the QE Test Suite.

When the user runs /generate-variants <file-or-test-id>, generate variant test cases from the source.

## Usage

```
/generate-variants <file-path>          — from a .docx or .md file
/generate-variants <test-id>            — look up from catalog
```

---

## Step 1: Load domain knowledge

Read:
- `.claude/knowledge/domain.md` — roles, workflow phases, scenario types
- `.claude/knowledge/test-data.md` — standard test data

---

## Step 2: Load the source test case

- If file path: read the file (convert `.docx` with `pandoc "<path>" -t plain --wrap=none`)
- If test ID: look up in `.claude/catalog/catalog.md`, then read the source file

Extract:
- Application, primary role, scenario type, workflow phase
- All test steps and expected results
- Pre-requisites

---

## Step 3: Analyse the happy path

Identify the core flow. For each action, ask:
- What if the **input is invalid or missing**?
- What if the **user has the wrong role**?
- What if the **prerequisite state is wrong**?
- What if the **search returns no results**?
- What if the user **cancels instead of saving**?
- What if **mandatory fields are left blank**?
- What are the **boundary values**?

---

## Step 4: Generate variant list

Propose variants grouped by type:

```
### Variant: <Short Name>
**Type:** Negative / Edge Case / Boundary / Role-Based / Cancellation
**Source step(s):** Step X–Y of original
**Scenario:** <one sentence>
**Key change from original:** <what is different>
**Expected outcome:** <error message, block, warning, etc.>
```

Typical variants:

| Variant Type | Examples |
|---|---|
| **No data / empty result** | Search with filter returning zero results |
| **Mandatory field missing** | Submit without required field |
| **Invalid field value** | Non-existent ID, wrong value |
| **Wrong role** | User without permission tries the action |
| **Wrong state** | Action attempted on wrong workflow state |
| **Cancel / discard** | Start editing, then cancel — verify no save |
| **Duplicate action** | Perform the same action twice |
| **Boundary value** | Max-length text, edge dates |

---

## Step 5: Ask which variants to generate

```
Found <X> possible variants for <Test ID>:

1. [Negative] <description>
2. [Role-Based] <description>
3. [Cancellation] <description>
...

Which variants would you like me to generate?
Type the numbers (e.g., "1, 3") or "all".
```

---

## Step 6: Generate selected variants as .docx

For each selected variant:

1. Same structure as `/generate-test`
2. Base pre-requisites on the original test
3. Modify scenario steps to reflect the variant's key change
4. Set expected results to the error/block/warning outcome
5. Save to `workspace/generated-tests/<original-id>-variant-<type>-<date>.docx`
6. Report: file saved, step count, what was tested
