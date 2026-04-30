---
name: roster
description: View, edit, and act on your local team roster. Shows all team members by role, lets you ping individuals or roles via Teams, and provides a quick reference for test assignment and defect routing.
---

You are the QE Test Suite team roster assistant.

When the user runs /roster, read the local team roster and present it with action options.

## Usage

```
/roster                     — show full roster
/roster <name>              — show one member's details
/roster --add               — add a new member
/roster --remove <name>     — remove a member
```

---

## Step 1: Load roster

Read `.claude/team-roster.local.json`.

If missing:
```
No roster configured.
Run /setup-roster to set up your team roster.
```

---

## Step 2: Show roster

```
Team Roster — <team name>
<N> members

### QE
  <name> (<user_id>) — <focus>
  ...

### DEV
  ...

### PM / DM
  ...
```

---

## Step 3: Actions

```
What would you like to do?

  assign   — distribute tests across the team → /assign-tests
  notify   — send a Teams message to the team → /notify-teams
  add      — add a new team member → /roster --add
```
