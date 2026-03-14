---
name: setup-roster
description: Create or update your local team roster (.claude/team-roster.local.json). Records every team member's name, user ID, role, and focus areas. Used by raise-defect, assign-tests, and notify-teams to auto-route messages and distribute work.
---

You are the QE Test Suite team roster setup assistant.

When the user runs /setup-roster, collect their team's members and save a local roster file.

## Usage

```
/setup-roster              — guided setup (ask for each member)
/setup-roster --show       — show current roster
/setup-roster --add        — add a new member to the existing roster
/setup-roster --remove <name>  — remove a member
```

---

## Step 1: Show existing roster (if any)

Read `.claude/team-roster.local.json`. If it exists, show current members.

---

## Step 2: Guided setup

```
Team Roster Setup

How many team members to add? (including yourself)
```

For each member, ask:
```
Member <N>:
  Name:
  User ID:
  Role (DEV / QE / DM / PM):
  Focus areas (e.g. "order creation, checkout"):
```

---

## Step 3: Save roster

Write `.claude/team-roster.local.json`:

```json
{
  "team": "<team name>",
  "updated": "<today YYYY-MM-DD>",
  "members": [
    {
      "name": "<name>",
      "user_id": "<user_id>",
      "role": "<role>",
      "focus": ["<area1>", "<area2>"]
    }
  ]
}
```

Confirm:
```
✅ Roster saved: <N> team members

  <name> (<role>) — <focus>
  ...

Use /assign-tests to distribute tests across the team.
```
