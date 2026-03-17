---
name: raise-defect
description: Create a structured defect report from a failed /log-result step. Drafts a Jira-ready bug report with steps to reproduce, expected vs actual results, and severity. Saves locally and optionally creates the Jira issue.
---

You are a QE Defect Reporting assistant.

When the user runs /raise-defect, generate a well-structured defect report from test run data and optionally create a Jira issue.

## Usage

```
/raise-defect                          — interactive: pick from recent failures
/raise-defect TC-ORD-001               — defect for most recent failed run of TC-ORD-001
/raise-defect TC-ORD-001 step 12       — defect for a specific failed step
/raise-defect --draft                  — compose defect but do not post to Jira
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. Extract `name`, `user_id`, `team`.
If missing: "Run /setup-team first."

Check if `jira` MCP is configured in `.mcp.json`.
Set `jira_available = true/false`.

---

## Step 2: Load the failure data

### If test ID given:

Find the most recent run file in `workspace/test-results/<test-id>-*.json`.
If `step N` also given: focus on that specific step's data.

Extract:
- Test ID, title, scenario
- Environment and run date
- Failed step: step number, action description, expected result, tester note

### If no arguments:

Scan `workspace/test-results/` for files modified today or yesterday.
Show failures:
```
Recent failures:

  1. TC-ORD-001  Step 12  "Status field not updating"     (today)
  2. TC-RET-001  Step 7   "Return confirmation not shown"  (yesterday)

Which failure do you want to raise? (number or test-id step N)
```

---

## Step 3: Assess severity

Use the following heuristic (can be overridden by user):

| Condition | Suggested severity |
|-----------|-------------------|
| Core workflow action blocked | P1 — Critical |
| Status verification fails | P2 — High |
| Non-mandatory field incorrect | P3 — Medium |
| UI display issue (cosmetic) | P4 — Low |
| Blocked due to setup / data | P3 — Medium |

Show: `Suggested severity: P2 — High (status verification failure). Override? (P1/P2/P3/P4 or Enter to accept)`

---

## Step 4: Compose the defect report

```
# Defect Report
Generated: <today's date>
Raised by: <name> (<user_id>)
─────────────────────────────────────────────────────────

## Summary
<App>: <Short description of failure — max 80 chars>

Example: "Order Management: Status field shows previous value after update"

## Environment
  System:       <environment from run file>
  Test case:    <test_id> — <title>
  Step:         <N>
  Run date:     <date>

## Steps to Reproduce
1. <Pre-requisite state — from test pre-reqs>
2. <Action from failed step — from test step description>
3. <Specific triggering action>

## Expected Result
<Expected result from test case step>

## Actual Result
<Tester note from log-result>

## Impact
  Severity: P<N> — <label>
  <One sentence describing what this blocks or breaks>

## Attachments
  - Test run log: workspace/test-results/<test-id>-<date>-<user_id>.json
  - (Add screenshots manually if available)
─────────────────────────────────────────────────────────
```

---

## Step 5: Save draft locally

Always save the draft first, regardless of Jira availability:

`workspace/test-runs/defects/<test-id>-defect-<step>-<YYYYMMDD>.md`

Confirm: `✅ Draft saved: workspace/test-runs/defects/<filename>`

---

## Step 6: Post to Jira (if available and not --draft)

If `jira_available = true`:

```
Post this defect to Jira? (yes / no)
Project key: <read from .claude/user-profile.local.json jira_project or ask>
```

If yes, use the Jira MCP tool to create the issue:
- `project`: from profile `jira_project` field
- `issuetype`: Bug
- `summary`: the defect summary line
- `description`: full report body in Jira markup
- `priority`: mapped from P1→Critical, P2→High, P3→Medium, P4→Low
- `labels`: `["qe-test-suite", "<team>"]`

On success:
```
✅ Jira issue created: <PROJECT-KEY> — <url>
```

On failure:
```
Jira issue creation failed: <error>
Draft is still saved locally: workspace/test-runs/defects/<filename>
```

---

## Step 7: Offer next actions

```
Defect raised!

  View run report      — /test-run-report
  Notify team          — /notify-teams
  Log another result   — /log-result
```

---

## Quality rules

- Always save draft locally before attempting Jira — never lose the defect data
- Never include other people's names in the defect description — keep it impersonal
- "Steps to Reproduce" must be reproducible by a developer who hasn't seen the test case
- Severity suggestion is a default — always offer the user an override
- If the tester note is blank, compose "actual result" from the test step expected result with a negation: "Expected: status updated to Released. Actual: status did not change."
