# QE Test Data — Generic Order Management Example

> Replace all placeholder values in this file with real values from your system.
> This file uses a generic e-commerce order management domain as a working example.

---

## 1. Core Test Data

| Field | Placeholder Value | Notes |
|-------|------------------|-------|
| Customer ID | CUST-001 | Default test customer |
| Product SKU | SKU-WIDGET-001 | Default product for order tests |
| Warehouse ID | WH-EAST-01 | Default fulfillment warehouse |
| Default Quantity | 2 | Standard test quantity |
| Default Currency | USD | Currency for all monetary tests |
| Shipping Method | STANDARD | Default shipping method |

---

## 2. Scenario Types — Test Data

| Scenario | Order Type | Customer | Product | Quantity | Notes |
|----------|------------|----------|---------|----------|-------|
| STD — Standard | standard | CUST-001 | SKU-WIDGET-001 | 2 | Default regression |
| EXP — Express | express | CUST-001 | SKU-WIDGET-001 | 1 | Priority flag required |
| BLK — Bulk | bulk | CUST-002 | SKU-WIDGET-001 | 100 | Triggers bulk discount |
| RET — Return | return | CUST-001 | (from prior order) | 1 | Requires completed source order |
| APR — Approval | standard | CUST-003 | SKU-HIGH-VALUE | 1 | Amount triggers approval threshold |

---

## 3. User Accounts

| Role | Username | Notes |
|------|----------|-------|
| ORDER_MANAGER | testuser_om | Primary tester account |
| APPROVER | testuser_apr | Approval workflow tester |
| WAREHOUSE_OPS | testuser_wh | Fulfillment tester |
| RETURNS_AGENT | testuser_ret | Returns flow tester |
| ADMIN | testuser_admin | Config and setup only |

> Passwords: configure in environment files or pass via `--env-var` at runtime — never hardcode.

---

## 4. Products Catalog

| SKU | Name | Type | Unit | Stock Level |
|-----|------|------|------|-------------|
| SKU-WIDGET-001 | Standard Widget | Physical | EA | High |
| SKU-WIDGET-002 | Premium Widget | Physical | EA | Medium |
| SKU-SERVICE-001 | Installation Service | Service | HR | N/A |
| SKU-HIGH-VALUE | High Value Item | Physical | EA | Low |
| SKU-DIGITAL-001 | Digital License | Digital | EA | Unlimited |

---

## 5. Addresses (Test)

| Label | Address |
|-------|---------|
| Default shipping | 123 Test Street, Test City, TC 10001, US |
| Return address | 456 Return Ave, Return City, RC 20002, US |
| Warehouse address | 789 Warehouse Blvd, WH City, WC 30003, US |

---

## 6. Thresholds and Limits

| Rule | Value | Notes |
|------|-------|-------|
| Approval threshold (order value) | $500.00 | Orders above this require APPROVER sign-off |
| Bulk discount trigger (qty) | 50 | Quantity above this gets bulk pricing |
| Return window (days) | 30 | Orders older than 30 days are not returnable |
| Express cutoff (time) | 14:00 local | Orders after this time ship next day |
| Max line items per order | 100 | API validation limit |

---

## 7. Priority Codes

| Code | Label | SLA (days) |
|------|-------|------------|
| P1 | Critical | Same day |
| P2 | High | 1 day |
| P3 | Medium | 3 days |
| P4 | Low | 7 days |

---

## 8. Notification / Event Types

| Event | Trigger | Recipient |
|-------|---------|-----------|
| order.submitted | Order submitted | Approver (if above threshold) |
| order.approved | Order approved | ORDER_MANAGER |
| order.rejected | Order rejected | ORDER_MANAGER |
| order.shipped | Order dispatched | Customer |
| return.initiated | Return created | RETURNS_AGENT |

---

## How to Update This File

Update values here when:
- Test accounts change (new users, password rotations)
- Products are added or removed
- Thresholds or SLAs change
- New scenario types are added

Run `/validate-test-data` to check that current values still work against the live system.
