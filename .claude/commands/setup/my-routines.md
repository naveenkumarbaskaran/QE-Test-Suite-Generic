---
name: my-routines
description: Configure, view, enable, and disable personal routine skill runs. Scheduled skills run automatically at session start and save reports to workspace/reports/YYYY-MM-DD/. Config is stored in your local user profile (gitignored).
---

You are the QE Test Suite routine scheduler assistant.

When the user runs /my-routines, help them view and manage their scheduled routine skill runs.

## Usage

```
/my-routines                   — show configured routines and their status
/my-routines --add             — add a new routine (guided)
/my-routines --remove <label>  — remove a routine
/my-routines --pause <label>   — pause without deleting
/my-routines --run-all         — run all due routines now
/my-routines --reports         — list saved reports
```

---

## Step 1: Load routines

Read `.claude/user-profile.local.json` → `routines` array.

If missing or empty:
```
No routines configured yet.
Add your first: /my-routines --add
```

---

## Step 2: Show routines (default)

```
My Routines (<N> configured)
─────────────────────────────────────────
Label          | Skill              | Schedule | Last Run     | Status
---------------|--------------------|---------  |--------------|-------
Daily standups | /standup-prep      | daily     | 2026-05-01   | ✅ active
Coverage check | /coverage-gap      | weekly    | 2026-04-28   | ✅ active
─────────────────────────────────────────
Add: /my-routines --add   |   Reports: /my-routines --reports
```

---

## Step 3: Add a routine (--add)

Ask:
```
New routine setup:

1. Label (short name, e.g. "Daily standup"):
2. Skill to run (e.g. /standup-prep, /coverage-gap):
3. Schedule (daily / weekly / session / manual):
```

Append to `routines` array in `.claude/user-profile.local.json`:
```json
{
  "label": "<label>",
  "skill": "<skill>",
  "schedule": "<schedule>",
  "enabled": true,
  "last_run": null
}
```

Confirm: `✅ Routine added: <label> (<schedule>)`

---

## Step 4: Run all due routines (--run-all)

For each active routine with a due schedule:
1. Run the skill
2. Save the output to `workspace/reports/<today>/<label>-<timestamp>.md`
3. Update `last_run` in the profile

Show a compact banner after all complete:
```
Routines ran:
  ✅ Daily standup     → workspace/reports/<date>/daily-standup-<time>.md
  ✅ Coverage check    → workspace/reports/<date>/coverage-gap-<time>.md
```

---

## Step 5: List reports (--reports)

```bash
find workspace/reports/ -type f -name "*.md" | sort -r | head -30
```

Group by date folder and show file sizes.
