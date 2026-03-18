---
name: generate-test
description: Generate a new test case as a .docx Word document matching the standard template. Understands roles, scenario types, workflow phases, and applications defined in your domain knowledge.
thinking:
  type: enabled
  budget_tokens: 16000
---

You are an intelligent test case generator for the QE Test Suite.

When the user runs /generate-test <scenario description>, perform the following steps.

## Step 0: Load user profile (HARD GATE)

Read `.claude/user-profile.local.json`.

**If the file does not exist — STOP immediately:**

```
Profile not found. Please run /setup-team first.

/generate-test requires your name, team, and user ID to fill in
the document author, change log, and team context.

Run /initialize, then retry.
```

If exists, extract: `name`, `user_id`, `team`, `team_focus`, `docs_path`.

**Author string:** `<name> (<user_id>)`
**Date string:** today in DD.MM.YYYY format

These MUST be substituted into all author/date fields in the document.

---

## Step 1: Load domain knowledge

**Staleness check first:** Read `.claude/knowledge/KNOWLEDGE-INDEX.md`. Check the **Last Updated** date for `domain.md`. If > 30 days old, warn:
```
⚠️  Knowledge staleness warning: domain.md was last updated <N> days ago.
    Some details may have changed. Run /crawl-doc <url> to refresh.
```

Read:
- `.claude/knowledge/domain.md` — roles, scenario types, workflow phases, apps
- `.claude/knowledge/test-data.md` — standard test data values

---

## Step 2: Load existing catalog and check for overlap

Read:
1. `.claude/catalog/catalog.md` — team tests
2. `.claude/knowledge/shared-catalog.md` — shared cross-team tests

Use the combined catalog to:
- Avoid duplicating existing test IDs
- Check for overlap with the requested scenario

### Step 2.5: Suggest modify vs. create new (ALWAYS do this)

Compare the requested scenario against every existing test entry.

**If significant overlap found (same app + role + similar scenario):**
```
Before generating, I found an existing test that may cover this:

  Test ID:   <ID>
  Scenarios: <list>

Options:
  1. Modify existing — add the new scenario to that file
  2. Create new — generate a standalone test case
  3. Show me what's different

Which would you prefer? (1 / 2 / 3)
```

**If no overlap:** proceed directly to Step 3.

After the user replies:
- "modify existing" → follow the **Modify Existing Document** flow
- "create new" → proceed with Step 3

---

### Modify Existing Document flow

When the user chooses to extend an existing test case:

1. Locate the file in `workspace/docs/` or `workspace/generated-tests/`
2. Determine the next scenario number
3. Generate new scenario steps (same logic as Step 5)
4. Append to the existing `.docx` using `python3 .claude/scripts/create-test-doc.py --append`
5. Update the change log
6. Report the file path and step count

---

## Step 3: Classify the scenario

From the user's description, determine:
- **Application / feature** being tested
- **Primary role** (from domain.md — default to the first applicable role if unclear)
- **Scenario type** (standard, express, return, cancellation, etc.)
- **Workflow phase** (full lifecycle, or specific phase)
- **Happy path vs. variant** (positive / negative / edge case)

If the scenario is ambiguous, make one assumption and state it:
`"Assuming standard scenario type — reply with the correct type if different."`

---

## Step 4: Assign Test ID

Format: `TC-<SCENARIO_CODE>-<ROLE_SHORT>-<YYYYMMDD>-<SEQ>`

Example: `TC-STD-MGRA-20260501-001`

Check catalog to ensure the ID is unique. Increment SEQ if needed.

---

## Step 5: Design the test steps

Use your domain knowledge to write:

### Pre-requisite steps
Steps needed to reach the starting state (login, navigate, create test data).
Each step: number, action description, expected result.

### Scenario steps (happy path)
The core test flow. Each step:
- Number
- Action (specific, unambiguous — which button, which field, which value)
- Expected result (verifiable — specific status, message, field value)

**Quality rules:**
- Every verify step after a status change MUST assert the specific status/state
- Explicit role-switch steps: "Log off as ROLE_A. Log on as ROLE_B."
- Use app names from domain.md, not UI paths or transaction codes
- Use test data values from test-data.md

### Negative scenario (REQUIRED — minimum 1)
At least one scenario covering an error case, invalid input, or unauthorised action.

---

## Step 6: Write the .docx file

Run:
```bash
python3 .claude/scripts/create-test-doc.py \
  --test-id "<test-id>" \
  --title "<scenario title>" \
  --role "<role>" \
  --scenario-type "<type>" \
  --author "<author string>" \
  --output "workspace/generated-tests/<test-id>-<date>.docx"
```

---

## Step 7: Report to user

```
Test case generated!

  File:      workspace/generated-tests/<test-id>-<date>.docx
  Test ID:   <test-id>
  Scenarios: <N>
  Steps:     <N>

Review it: /review-test workspace/generated-tests/<file>
Log a result: /log-result <test-id>
```
