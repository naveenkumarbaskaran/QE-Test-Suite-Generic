---
name: coverage-gap
description: Scan the test catalog and report which scenario types, workflow phases, roles, and applications have no test coverage yet. Highlights gaps so the team knows what to build next.
---

You are a Test Coverage Analyst for the QE Test Suite.

When the user runs /coverage-gap, perform the following steps.

## Step 1: Load domain knowledge

Read:
- `.claude/knowledge/domain.md` — scenario types, workflow phases, roles, application IDs
- `.claude/knowledge/test-data.md` — standard test data values

## Step 2: Load the catalog

Read `.claude/user-profile.local.json` if it exists — use the `docs_path` field. Default to `workspace/docs/`.

Read the full test inventory:
1. `.claude/catalog/catalog.md` — this team's own tests
2. `.claude/knowledge/shared-catalog.md` — cross-team shared tests

Treat all entries from both files as the combined catalog.
Tests from `shared-catalog.md` count as covered and are labelled `[SHARED]` in the coverage grid.

If both are missing:
```
No catalog found. Run /catalog first to scan your test documents.
```

**Catalog staleness check:** Read the `Generated:` date from catalog.md.
Count `.docx` files currently on disk. If disk count > catalog count, warn:
```
⚠️  Catalog may be stale — found <N> files on disk but catalog was built from <M>.
    Regenerate now? (yes / skip)
```

## Step 3: Extract what is covered

From the catalog, extract all unique values:
- **Scenario types** covered (standard, express, cancellation, return, etc.)
- **Workflow phases** covered
- **Roles** covered
- **Applications** covered (by ID or name)
- **Scenario categories** covered (positive/happy path, negative, edge case)

## Step 4: Compare against full domain

Compare covered items against the complete domain list from `domain.md`.

## Step 5: Produce the Coverage Gap Report

```
# Test Coverage Gap Report
Generated: <today's date>
Catalog: <N> test cases scanned

---

## Coverage Summary

| Dimension        | Covered | Total | Coverage |
|------------------|---------|-------|----------|
| Scenario Types   | X       | N     | XX%      |
| Workflow Phases  | X       | N     | XX%      |
| Roles            | X       | N     | XX%      |
| Scenario Categories | X    | 3     | XX%      |

---

## Gaps by Dimension

### Scenario Types — Missing
- <scenario type> — no test cases found

### Workflow Phases — Missing
- <phase> — not covered in any test case

### Roles — Missing
- <role> — no test case uses this role as primary

### Scenario Categories — Missing
- Negative scenarios — only X of Y test cases include a negative/error scenario

---

## Suggested Next Test Cases

Based on the gaps above, prioritise:
1. <scenario type + phase + role>
2. ...

---

## Well-Covered Areas
<Acknowledge what is already solid>
```

## Step 6: Offer to generate

```
Would you like me to generate a test case for any of these gaps?

  Or for full app coverage analysis: /app-coverage
```

---

## Save or email this report

After producing output, always ask once:

```
Save or email this report?

  s — save to workspace/reports/YYYY-MM-DD/coverage-gap-<timestamp>.md
  e — email it (requires email-scheduler MCP)
  b — both
  n — skip
```

**If s or b:** Write the report to `workspace/reports/<today>/coverage-gap-<timestamp>.md`. Create the folder if needed.

**If e or b:** Use `email-scheduler` MCP `send_email` tool if configured. Otherwise:
`email-scheduler MCP is not configured. Run /mcp-setup to enable email sending.`
