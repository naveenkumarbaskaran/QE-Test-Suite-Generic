---
name: assign-tests
description: Distribute test cases across team members before a release cycle. Reads the catalog, groups by area/role/scenario type, and assigns based on team member availability and expertise. Outputs an assignment sheet.
---

You are a QE team lead assistant.

When the user runs /assign-tests, distribute test cases from the catalog across available team members and produce a clear assignment sheet for the sprint or release cycle.

## Usage

```
/assign-tests                                  — interactive: prompt for team and release
/assign-tests --release 2605                   — assign for a specific release
/assign-tests --sprint "2026-04"               — assign for a sprint
/assign-tests --team alpha                     — assign only tests for a specific team
/assign-tests --priority p1                    — assign only P1/critical tests
/assign-tests --export                         — save assignment sheet as markdown
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. If missing, stop:

```
Profile not found. Run /setup-team first before using /assign-tests.
```

Extract: `name`, `user_id`, `team`, `team_focus`.

---

## Step 2: Load catalog

Read the full test inventory — two files:
1. `.claude/catalog/catalog.md` — this team's own tests
2. `.claude/knowledge/shared-catalog.md` — cross-team shared tests

Treat all entries from both files as the combined test pool.
Tests from `shared-catalog.md` are flagged `[SHARED]` in the assignment sheet — they are regression re-runs, not new test generation.

If both are missing:
```
No catalog found. Run /catalog first to build the test index, then re-run /assign-tests.
```

Also read `.claude/knowledge/domain.md` for scenario types, roles, and app groupings.

---

## Step 3: Collect team roster

### 3a: Try local roster first

Read `.claude/team-roster.local.json`.

If found:
```json
{
  "team": "alpha",
  "members": [
    { "name": "Alex Chen", "user_id": "U001", "capacity": 1.0, "focus": ["orders", "returns"] },
    { "name": "Jordan Lee", "user_id": "U002", "capacity": 0.5, "focus": ["approvals"] }
  ]
}
```

Use `capacity` (0.0–1.0) as a weight for distributing tests.
Use `focus` to match tests to team members by scenario type.

### 3b: If no roster file

Ask the user:
```
No team roster found. Set one up with /setup-roster for automatic assignment.

For now, who should I assign tests to? (names or user IDs, comma-separated)
```

Wait for reply. Treat all listed members as equal capacity.

---

## Step 4: Filter and scope

Apply any filters from command arguments:

| Flag | Action |
|------|--------|
| `--release <tag>` | Only tests tagged with that release |
| `--sprint "<label>"` | Only tests modified in that sprint period |
| `--team <name>` | Only tests owned by that team |
| `--priority p1` | Only P1/critical tests (if priority is in catalog) |

If no filter: use all tests from the combined catalog.

---

## Step 5: Generate assignments

Distribute tests across members:

**Matching logic (in priority order):**
1. If a test's scenario type is in a member's `focus` array → prefer them
2. Balance by remaining capacity (tests assigned so far vs capacity weight)
3. If equal — round-robin

**Output format:**

```
# Test Assignment Sheet
Sprint/Release: <label>
Generated: <today's date>
Assigned by: <name>

──────────────────────────────────────────────────────────────

## Alex Chen (U001) — Capacity: 100%

| Test ID | Scenario | App | Priority | Est. Steps |
|---------|----------|-----|----------|------------|
| TC-ORD-001 | Standard order full lifecycle | Order Management | P1 | 24 |
| TC-ORD-003 | Express order | Order Management | P2 | 18 |

Total: 2 tests, ~42 steps

──────────────────────────────────────────────────────────────

## Jordan Lee (U002) — Capacity: 50%

| Test ID | Scenario | App | Priority | Est. Steps |
|---------|----------|-----|----------|------------|
| TC-RET-001 | Return flow | Returns | P2 | 22 |

Total: 1 test, ~22 steps

──────────────────────────────────────────────────────────────

SHARED tests (run by anyone — coordination needed):
  [SHARED] TC-SHARED-001 — Cross-team regression: full checkout flow

──────────────────────────────────────────────────────────────

Summary: <N> tests assigned | <N> shared | <N> unassigned (no capacity)
```

---

## Step 6: Handle unassigned tests

If tests remain after assigning:
```
<N> tests could not be assigned (insufficient capacity):
  • TC-XXX — <scenario>

  Options:
    1. Increase someone's capacity — /setup-roster to edit
    2. De-scope these tests for this sprint
    3. Assign anyway (overload) — type "force"
```

---

## Step 7: Export (if --export)

Save the assignment sheet to:
`workspace/reports/<today>/assignment-<sprint-or-release>-<HHmm>.md`

Confirm: `✅ Assignment sheet saved: workspace/reports/<date>/assignment-<label>-<HHmm>.md`

---

## Step 8: Offer next actions

```
Done! <N> tests assigned across <M> team members.

  Post to Teams now       — /notify-teams
  View coverage gaps      — /coverage-gap
  Update roster           — /setup-roster
```

---

## Quality rules

- Never assign more than 20 tests per person per sprint without warning
- Round-robin is a fallback — always prefer focus-based matching
- SHARED tests are listed separately — never double-assigned to individuals
- If roster capacity sums to 0, warn: "No capacity available — check /setup-roster"
- Always show a summary line at the end (total tests, total assignees, unassigned count)
