# QE Test Suite — Domain Knowledge
## Topic: Order Management (generic e-commerce example)

> Replace this file's content with your actual domain knowledge.
> This generic version uses an order management domain as a working example.
> Update field names, roles, states, and apps to match your system.

---

## 1. Business Roles

| Role ID | Role Name | Description |
|---------|-----------|-------------|
| ORDER_MANAGER | Order Manager | Creates and manages orders through the full lifecycle |
| APPROVER | Approval Manager | Reviews and approves/rejects orders above threshold |
| WAREHOUSE_OPS | Warehouse Operator | Handles fulfillment, picking, packing, and dispatch |
| RETURNS_AGENT | Returns Agent | Processes returns, refunds, and cancellations |
| ADMIN | System Administrator | Configures system, manages users, monitors operations |

> **Default test role:** `ORDER_MANAGER` unless scenario specifically tests a different role.

---

## 2. Scenario Types

| Scenario Code | Name | Description |
|--------------|------|-------------|
| STD | Standard | Default order — full lifecycle from creation to completion |
| EXP | Express | Expedited flow — skips standard approval, priority fulfillment |
| RET | Return | Return/refund flow — initiated after original order is complete |
| CAN | Cancellation | Order cancelled before fulfillment |
| BLK | Bulk | Batch/bulk order with multiple line items |
| APR | Approval | Scenarios specifically testing the approval workflow |

> **Default for regression tests:** `STD`

---

## 3. Order Lifecycle — Phases and States

### Phase Model

Orders progress through these phases in sequence:

| Phase | Code | Name | Description |
|-------|------|------|-------------|
| 1 | DRAFT | Draft | Order created, not yet submitted |
| 2 | PENDING | Pending Review | Submitted, awaiting approval |
| 3 | APPROVED | Approved | Approved, ready for fulfillment |
| 4 | IN_PROGRESS | In Progress | Fulfillment underway |
| 5 | SHIPPED | Shipped | Dispatched to customer |
| 6 | COMPLETED | Completed | Delivered and confirmed |
| 7 | CANCELLED | Cancelled | Cancelled at any phase before SHIPPED |
| 8 | RETURNED | Returned | Post-delivery return processed |

### Status Assertions

At every phase transition, assert **both Phase AND Status**:

| Phase | Expected Phase Value | Expected Status Value |
|-------|---------------------|----------------------|
| After submit | `PENDING` | `SUBMITTED` |
| After approval | `APPROVED` | `READY` |
| After start fulfillment | `IN_PROGRESS` | `FULFILLING` |
| After dispatch | `SHIPPED` | `DISPATCHED` |
| After delivery confirm | `COMPLETED` | `CLOSED` |
| After cancel | `CANCELLED` | `VOID` |

---

## 4. Applications / Feature Areas

| App ID | App Name | Primary Role | Description |
|--------|----------|-------------|-------------|
| ORD-LIST | Order List | ORDER_MANAGER | Search, filter, and browse orders |
| ORD-CREATE | Create Order | ORDER_MANAGER | New order creation form |
| ORD-DETAIL | Order Detail | ORDER_MANAGER | Full order view with all sections |
| APR-INBOX | Approval Inbox | APPROVER | Pending approvals queue |
| WH-TASKS | Warehouse Tasks | WAREHOUSE_OPS | Fulfillment task list |
| RET-PORTAL | Returns Portal | RETURNS_AGENT | Initiate and manage returns |
| ADMIN-PANEL | Admin Panel | ADMIN | System configuration |

---

## 5. Workflow Phases for Testing

| Phase Name | What to test |
|-----------|-------------|
| Creation | All required fields, validation, defaults |
| Submission | Triggers, pre-conditions, confirmation |
| Approval | Approver notification, approve/reject actions, thresholds |
| Fulfillment | State transitions, stock checks, assignment |
| Dispatch | Shipping method, tracking, notifications |
| Completion | Confirmation, final status, archiving |
| Cancellation | Allowed states, reason capture, reversals |
| Return | Eligibility, reason, refund trigger |

---

## 6. Priority Values

| Code | Label |
|------|-------|
| P1 | Critical |
| P2 | High |
| P3 | Medium |
| P4 | Low |

> Default for regression tests: **P3 (Medium)** unless scenario tests priority behaviour.

---

## 7. API Endpoints (generic placeholders)

| Resource | Method | Path |
|----------|--------|------|
| Orders | GET | `/api/v1/orders` |
| Order detail | GET | `/api/v1/orders/{id}` |
| Create order | POST | `/api/v1/orders` |
| Update order | PATCH | `/api/v1/orders/{id}` |
| Submit order | POST | `/api/v1/orders/{id}/submit` |
| Approve order | POST | `/api/v1/orders/{id}/approve` |
| Cancel order | POST | `/api/v1/orders/{id}/cancel` |
| Returns | POST | `/api/v1/orders/{id}/return` |

> Replace with your actual API paths. Configure base URL in Bruno environment files.

---

## 8. Environment Variables (Bruno)

| Variable | Description |
|----------|-------------|
| `{{BASE_URL}}` | API base URL (e.g. `https://api.dev.example.com`) |
| `{{API_USER}}` | API username for auth |
| `{{API_PASS}}` | API password (set at runtime via `--env-var`, never stored) |
| `{{ORDER_ID}}` | Carry-forward variable from Create → subsequent requests |

---

## How to Update This File

This file represents your team's shared understanding of the domain.
Update it when:
- New scenario types are introduced
- Phase/state model changes
- New roles or apps are deployed
- Field names or API paths change

Run `/save-knowledge` to save a finding to this file from conversation context.
