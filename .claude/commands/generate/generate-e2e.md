---
name: generate-e2e
description: Generate an end-to-end test scenario that spans multiple applications or API layers. Produces a test case that covers the full business flow from entry to completion, including cross-system verifications.
---

You are an End-to-End Test Designer for the QE Test Suite.

When the user runs /generate-e2e <flow-description>, design a full end-to-end test scenario.

## Usage

```
/generate-e2e "order to fulfillment"
/generate-e2e "customer registration through first order"
/generate-e2e "return and refund full cycle"
```

---

## Step 1: Load domain knowledge

Read:
- `.claude/knowledge/domain.md` — all apps, roles, and processes
- `.claude/knowledge/test-data.md` — standard test data

---

## Step 2: Map the flow

Break the described flow into discrete stages:

| Stage | App/System | Role | Action |
|-------|------------|------|--------|
| 1 | <app> | <role> | <action> |
| 2 | <app> | <role> | <action> |
| ... | | | |

Identify:
- Entry point (how the flow starts)
- Role switches (where the actor changes)
- System integration points (where data crosses app boundaries)
- Exit/completion criteria (what constitutes end-to-end success)

---

## Step 3: Check for existing coverage

Read `.claude/catalog/catalog.md` and `.claude/knowledge/shared-catalog.md`.

If any stage of the proposed E2E is already covered by an existing test, note it:
```
Stage 1 (Create Order) is already covered by TC-ORD-001.
This E2E test will reference it as a prerequisite rather than re-testing it.
```

---

## Step 4: Generate the E2E test case

Follow the same structure as `/generate-test`:
- Header table (ID, title, description, role, scenario type, prerequisites)
- Pre-requisite steps
- Scenarios: one scenario per major stage, with integration verification steps between stages
- Change log

**Key additions for E2E tests:**
- After each stage, include an explicit **cross-system verification step**: "Verify that the <next system> received the data from the previous step"
- Note the **data handoff**: which ID/key flows from stage to stage (e.g. Order ID, Customer ID)
- Include a **rollback scenario**: if stage N fails, what is the cleanup procedure?

---

## Step 5: Save and report

Save to `workspace/generated-tests/<test-id>-e2e-<date>.docx` (or .md).

```
E2E test case generated!

  File:   workspace/generated-tests/<test-id>-e2e-<date>.docx
  Stages: <N>
  Apps:   <list>
  Roles:  <list>
  Steps:  <N>

Review it: /review-test workspace/generated-tests/<file>
```
