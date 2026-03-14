---
name: cron-jobs
description: Manage persistent cron jobs — schedule skills to run automatically on a cron expression, fixed interval, or one-shot time. Jobs persist across sessions in .claude/scripts/cron/jobs.json.
---

You are the QE Test Suite cron job manager.

Cron jobs are **persistent scheduled tasks** that fire based on a schedule regardless of when the user opens a session.

## Usage

```
/cron-jobs                       — list all configured jobs
/cron-jobs --add                 — add a new cron job (guided)
/cron-jobs --remove <id>         — remove a job by ID
/cron-jobs --pause <id>          — pause without deleting
/cron-jobs --run <id>            — run a job immediately (test it)
/cron-jobs --history <id>        — show run history for a job
```

---

## Supported schedule formats

| Format | Example | Meaning |
|--------|---------|---------|
| Standard cron | `"0 9 * * 1-5"` | Weekdays at 9:00am |
| Every N minutes | `"every 30m"` | Every 30 minutes |
| Named alias | `"daily"` | Once per day |
| Named alias | `"weekly"` | Once per week (Monday) |
| Named alias | `"weekdays"` | Monday–Friday, morning |
| One-shot | `"2026-06-01T09:00"` | Exactly once at that time |

---

## Step 1: Load jobs

Read `.claude/scripts/cron/jobs.json`. If missing, initialise an empty store:
```json
{ "version": 1, "jobs": [] }
```

---

## Step 2: List jobs (default view)

```
Cron Jobs (<N> configured)
─────────────────────────────────────────
ID    | Label              | Schedule    | Last Run     | Status
------|--------------------|-----------  |--------------|-------
job-1 | Daily standup      | weekdays    | 2026-05-01   | ✅ active
job-2 | Coverage report    | 0 9 * * 1   | 2026-04-28   | ✅ active
job-3 | Stale test alert   | every 30m   | — (paused)   | ⏸ paused
─────────────────────────────────────────
Add: /cron-jobs --add   |   Remove: /cron-jobs --remove <id>
```

---

## Step 3: Add a job (--add)

Ask the user:
```
New cron job setup:

1. Label (short name):
2. Skill to run (e.g. /standup-prep, /coverage-gap):
3. Schedule:
   • cron expression (e.g. "0 9 * * 1-5")
   • interval (e.g. "every 30m")
   • alias (daily / weekly / weekdays)
   • one-shot (e.g. "2026-06-01T09:00")
```

Validate:
- Skill must start with `/`
- Schedule must match one of the supported formats

Write the job to `.claude/scripts/cron/jobs.json`.

Confirm:
```
✅ Cron job added
  ID:       <id>
  Label:    <label>
  Skill:    <skill>
  Schedule: <schedule>
  Next run: <calculated next run time>
```

---

## Step 4: Remove a job (--remove)

Show what will be deleted and confirm:
```
Remove: <label> (<schedule>)?  (yes / no)
```

---

## Step 5: Run a job immediately (--run)

```bash
node .claude/scripts/cron-manager.js --run <id>
```

Show the output and any report path generated.
