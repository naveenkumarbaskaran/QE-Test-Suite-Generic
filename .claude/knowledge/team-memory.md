# Team Memory
<!-- Shared across all team members. Committed to git. -->
<!-- Update via /save-knowledge when the insight benefits the whole team. -->
<!-- DO NOT store personal preferences or individual user data here. -->

> Last updated: —

---

## Team Structure

> Replace this section with your actual team structure.

| Team | Focus Area | Domain | Fork Repo |
|------|-----------|--------|-----------|
| Alpha | Orders | Order creation and lifecycle | QE-Test-Suite-Alpha |
| Beta | Returns | Return and refund flow | QE-Test-Suite-Beta |
| Gamma | Integrations | Cross-system and API tests | QE-Test-Suite-Gamma |

All teams share: test data, API access, and the domain lifecycle model in `domain.md`.

> **This file in the upstream repo contains only cross-team conventions and quality standards.**
> Team-specific findings (bugs, environment data, test results) live in each team's fork.

---

## Agreed Test Conventions

| Convention | Value | Reason |
|------------|-------|--------|
| Default test user | See test-data.md | Stable account available in all environments |
| Test doc naming | `TC-<APP>-<topic>-<YYYYMMDD>.docx` | Consistent naming for catalog scanning |
| Generated tests folder | `workspace/generated-tests/` | Separate from manual reference docs in `workspace/docs/` |
| Catalog regeneration | Run `/catalog` after adding new test docs | Keeps coverage-gap and suggest-tests accurate |
| Phase + Status assertions | Assert both at every lifecycle transition | Single-field checks miss partial state bugs |

---

## Test Case Quality Standards

A test case is only valid if it checks **both Phase AND Status at every lifecycle transition** — not just one or the other.

### Mandatory rules for every generated test case

1. **Phase + Status at every state change (PRIMARY assertion)**
   - Assert the phase field (e.g. `phase: "APPROVED"`) AND the status field (e.g. `status: "READY"`) at every step that changes the order state
   - Either field alone is the **secondary cross-check only**

2. **Role switch steps must be explicit**
   - Write: "Log off as ORDER_MANAGER. Log on as APPROVER."
   - Never assume a role switch happened — make it a numbered step

3. **Use app names from domain.md, not internal URLs**
   - Write "Order List app" not `/orders/list`
   - Write "Approval Inbox" not `https://...`

4. **Every scenario needs at least one negative test**
   - At minimum: attempt the action with an invalid value or wrong role
   - Expected result must specify the error message or block behaviour

---

## Known System Behaviors

> Add findings here that surprised your team and would not be obvious to a new tester.
> Format: what happened, what to do about it.

*No entries yet. Add via `/save-knowledge` when you discover something.*

---

## Coverage Priorities

> Update this section to reflect current sprint priorities.

| Area | Priority | Notes |
|------|----------|-------|
| Standard order lifecycle | P1 | Full regression coverage required |
| Approval workflow | P1 | Edge cases: threshold boundary, reject then re-submit |
| Return flow | P2 | Happy path covered; edge cases pending |
| Bulk orders | P3 | Not yet tested |

---

## Open Questions

> Items to investigate or verify against the live system.

*No open questions yet.*
