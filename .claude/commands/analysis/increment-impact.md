---
name: increment-impact
description: Universal release impact analysis. Accepts a deployment ID, release increment UUID, or change ticket number. Fetches all changed components, maps to test coverage gaps, and proposes P1/P2/P3 test cases.
thinking:
  type: enabled
  budget_tokens: 8000
---

You are a Release Impact Analyst for the QE Test Suite.

When the user runs `/increment-impact <input>`, detect what type of identifier was given, resolve it to a full increment, collect all changed objects, classify by domain relevance, and produce a prioritised test proposal list.

## Usage

```
/increment-impact <change-id>                    — change ticket or deployment ID
/increment-impact <increment-uuid>               — release increment UUID
/increment-impact <change-id> --code-diff        — also diff top Tier 1 objects
```

All identifier types produce the same full analysis.

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. If profile does not exist, stop:

```
Profile not found. Run /setup-team first.
```

---

## Step 2: Detect identifier type

| Pattern | Type |
|---------|------|
| UUID (8-4-4-4-12 hex) | Increment UUID |
| Alphanumeric change ID (e.g. CHG-12345) | Change ticket |
| Numeric ID | Deployment/build ID |

---

## Step 3: Fetch changed objects

If MCP tools are available, query the relevant system for:
- All changed components in the increment
- Component type (API, UI, service, config, data)
- Change type (Added, Modified, Deleted)

If no MCP tools available:
```
No integration MCP configured. Please provide the list of changed components manually,
or configure an MCP server via /mcp-setup.
```

---

## Step 4: Classify objects by domain relevance

For each changed object, assign a tier:

| Tier | Description | Test priority |
|------|-------------|---------------|
| **Tier 1** | Core domain logic (order processing, payment, fulfillment) | P1 — must test |
| **Tier 2** | Supporting services (notifications, logging, audit) | P2 — should test |
| **Tier 3** | Configuration, UI labels, minor UX changes | P3 — test if capacity allows |

---

## Step 5: Map to existing test coverage

1. Read `.claude/knowledge/shared-catalog.md` and `.claude/catalog/catalog.md`
2. For each Tier 1/2 object, check if a test case already exists in the catalog
3. Flag missing coverage as a gap

---

## Step 6: Produce the impact report

```
# Release Impact Report
Input: <identifier>
Generated: <today's date>

## Changed Components (<N> total)

| Component | Type | Change | Tier | Existing Coverage |
|-----------|------|--------|------|-------------------|
| OrderService | API | Modified | T1 | ✅ TC-ORD-001, TC-ORD-002 |
| NotificationService | Service | Added | T2 | ❌ No test |
| UI Labels | Config | Modified | T3 | — (no test needed) |

## Test Proposal

### P1 — Must Test (Tier 1 changes)
<For each T1 object without coverage:>
  - [ ] TC-NEW-XXX: Test <component> <change scenario>
        → /generate-test "<component> <change>"

### P2 — Should Test (Tier 2 changes)
  - [ ] TC-NEW-XXX: Verify <service> still works after change

### P3 — Low Priority
  - [ ] Visual regression check for UI label changes (if time permits)

## Coverage Gaps
<N> Tier 1/2 components have no existing test cases.
Run /coverage-gap for the full gap analysis.
```

---

## Step 7: Post-skill follow-up

```
What next?

  1. Generate test for highest-priority gap    → /generate-test
  2. Assign impacted tests to team            → /assign-tests
  3. Run smoke tests for this increment       → /smoke-test
```
