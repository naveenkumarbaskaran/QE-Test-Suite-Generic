# Shared Test Catalog
## Scope: Cross-team reference — all squads
## Maintained by: repo owner (upstream repo)

> These test cases cover core application scenarios that apply across all teams.
> All team forks inherit this file unchanged.
>
> Do NOT modify this file in a team fork — raise a PR to the upstream repo to add or update entries.
> Your team's own tests belong in `.claude/catalog/catalog.md` in your fork.

Generated: —
Documents: 0 (template — add your shared tests here)

---

## Summary Table

| Test ID | Application | Scenarios | Steps | Role | Date | Scope |
|---------|-------------|-----------|-------|------|------|-------|
| TC-ORD-SMOKE-001 | Order List | 3 | 18 | ORDER_MANAGER | — | All teams |
| TC-APR-SMOKE-001 | Approval Inbox | 2 | 12 | APPROVER | — | All teams |
| TC-RET-SMOKE-001 | Returns Portal | 2 | 14 | RETURNS_AGENT | — | All teams |
| TC-E2E-ORDER-001 | Full lifecycle E2E | End-to-end | TBD | ORDER_MANAGER | — | All teams |

---

## Detailed Entries

### TC-ORD-SMOKE-001 — Order List smoke test

**Application:** Order List (ORD-LIST)
**Role:** ORDER_MANAGER
**Scenarios:** Search, filter, drill-down
**Pre-requisites:** At least one order exists in the test environment
**Source file:** workspace/docs/TC-ORD-SMOKE-001.docx

Scenarios:
1. Search by order ID → correct order appears
2. Filter by status (PENDING) → only pending orders shown
3. Open order detail → full detail view loads

---

### TC-APR-SMOKE-001 — Approval Inbox smoke test

**Application:** Approval Inbox (APR-INBOX)
**Role:** APPROVER
**Scenarios:** View pending, approve action
**Pre-requisites:** At least one order in PENDING state above approval threshold
**Source file:** workspace/docs/TC-APR-SMOKE-001.docx

Scenarios:
1. View approval inbox → pending orders appear
2. Approve an order → order moves to APPROVED state

---

### TC-RET-SMOKE-001 — Returns Portal smoke test

**Application:** Returns Portal (RET-PORTAL)
**Role:** RETURNS_AGENT
**Scenarios:** Initiate return, view return status
**Pre-requisites:** At least one order in COMPLETED state within return window
**Source file:** workspace/docs/TC-RET-SMOKE-001.docx

Scenarios:
1. Initiate return → return created, order moves to RETURNED state
2. View return history → return appears in list

---

### TC-E2E-ORDER-001 — Full order lifecycle end-to-end

**Application:** Multiple (ORD-CREATE → APR-INBOX → WH-TASKS → ORD-DETAIL)
**Role:** Multiple (ORDER_MANAGER, APPROVER, WAREHOUSE_OPS)
**Scenarios:** End-to-end from order creation to delivery confirmation
**Pre-requisites:** All test accounts available, product in stock
**Source file:** workspace/docs/TC-E2E-ORDER-001.docx

Stages:
1. Create order (ORDER_MANAGER)
2. Submit for approval (ORDER_MANAGER)
3. Approve order (APPROVER)
4. Start fulfillment (WAREHOUSE_OPS)
5. Dispatch order (WAREHOUSE_OPS)
6. Confirm delivery (ORDER_MANAGER)

---

## How to Contribute to This File

1. Identify a test that covers functionality shared by all teams
2. Add an entry to the Summary Table and a Detailed Entry section
3. Commit to a branch and raise a PR to the upstream repo
4. The repo owner will review and merge

Run `/contribute-catalog` to start the contribution workflow.
