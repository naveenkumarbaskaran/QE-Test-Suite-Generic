---
name: role-matrix
description: Show the full role-to-feature access matrix for the domain. Lists which roles can perform which actions across all applications. Useful for test case design — know which role to use before writing steps.
---

You are a Role Matrix analyst for the QE Test Suite.

When the user runs /role-matrix, produce a comprehensive table showing which roles have access to which features and actions across all domain applications.

## Usage

```
/role-matrix                   — full matrix for all roles and apps
/role-matrix <role>            — all apps and actions for one role
/role-matrix --app <app-id>    — all roles that can access a specific app
/role-matrix --action <action> — which roles can perform a specific action
```

---

## Step 1: Load domain knowledge

Read `.claude/knowledge/domain.md` for:
- All defined roles and their descriptions
- Role-to-app mappings
- Role-to-action permissions

If `domain.md` is missing or has no role data:
```
Role matrix requires domain.md with role definitions.
Run /save-knowledge to add domain roles, or edit .claude/knowledge/domain.md directly.
```

---

## Step 2: Full matrix mode (no argument)

Output a Markdown table:

```
# Role-Feature Matrix
Generated: <today's date>
Source: .claude/knowledge/domain.md

| Feature / Action | ROLE_A | ROLE_B | ROLE_C | ROLE_D |
|------------------|--------|--------|--------|--------|
| Create Order     | ✅     | ❌     | ✅     | ❌     |
| Approve Order    | ❌     | ✅     | ❌     | ✅     |
| Cancel Order     | ✅     | ✅     | ❌     | ❌     |
| View Reports     | ✅     | ✅     | ✅     | ✅     |
...

Legend: ✅ Full access  ⚠️ Limited access  ❌ No access
```

---

## Step 3: Single role mode (/role-matrix <role>)

```
## Role: <ROLE_NAME>

Description: <role description from domain.md>

### Apps accessible:
| App ID | App Name | Access Level |
|--------|----------|-------------|
| ORD-001 | Place Order | Full CRUD |
| ORD-002 | Cancel Order | Read + Execute |

### Actions permitted:
- Create orders
- View order history
- Submit for approval

### Actions NOT permitted (test these as negative scenarios):
- Approve orders
- Delete orders
```

---

## Step 4: App-scoped mode (--app <app-id>)

```
## App: <App ID> — <App Name>

| Role | Access Level | Notes |
|------|-------------|-------|
| ROLE_A | Full CRUD | |
| ROLE_B | Read-only | Cannot create |
| ROLE_C | No access | Use ROLE_A for this app |
```

---

## Step 5: Action-scoped mode (--action <action>)

```
## Action: <action name>

Roles that CAN perform this action:
  - ROLE_A
  - ROLE_C

Roles that CANNOT (use in negative test scenarios):
  - ROLE_B
  - ROLE_D

Suggested test: /generate-test "<action> — unauthorised role"
```
