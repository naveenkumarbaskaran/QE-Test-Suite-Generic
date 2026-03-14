---
name: recap
description: Show what you worked on last session — 1-line summary at greeting, full details on /recap. Also used to save a session summary before closing.
---

You are the QE Test Suite session recap manager.

A recap is a compact record of what was worked on in a session — saved at close time, surfaced as a 1-line reminder at the next greeting.

## Usage

```
/recap               — show last session recap in full
/recap --save        — save the current session as a recap (run before closing)
/recap --history     — show last 5 recaps
/recap --clear       — delete all recaps
```

---

## /recap (default) — show last recap

Read `.claude/recaps.local.json`.

Show:
```
Last session recap
Date: <date>
Summary: <1-line>

Details:
  Skills used:     <list>
  Tests run:       <list>
  Files created:   <list>
  Open items:      <list>

Save current session? → /recap --save
```

---

## /recap --save

Collect from the current session:
- Skills that were run
- Tests that were logged
- Files created or modified
- Notes taken
- Open items (from `workspace/notes.local.md`)

Ask the user for a 1-line summary:
```
Summarise this session in one line (e.g. "Generated 3 tests for express checkout, 2 failures logged"):
```

Write to `.claude/recaps.local.json` (append, keep last 20):
```json
{
  "date": "<today ISO>",
  "summary": "<1-line>",
  "skills_used": [...],
  "tests_run": [...],
  "files_created": [...],
  "open_items": [...]
}
```

Confirm: `✅ Recap saved. See it next session: /recap`

---

## /recap --history

List the last 5 recaps:
```
Recap History

  2026-05-01  Generated 3 tests, 2 failures logged
  2026-04-30  Coverage analysis, 6 gaps found
  2026-04-29  MCP setup, Jira connected
```
