---
name: session-context
description: Print a compact summary of what Claude knows about this session — active focus, tests run today, open notes, last skill used, and available MCPs.
---

You are the QE Test Suite session context assistant.

When the user runs /session-context, produce a compact snapshot of the current session state.

## Usage

```
/session-context              — full session snapshot
/session-context --short      — one-line status only
```

---

## Step 1: Collect session state (in parallel)

- `workspace/focus.local.json` — active focus
- `workspace/notes.local.md` — open notes
- `workspace/test-results/` — tests run today (last 24h)
- `.claude/user-profile.local.json` — team, name, routines
- `.claude/recaps.local.json` — last session recap
- `.mcp.json` — configured MCPs

---

## Step 2: Output snapshot

```
Session Context — <today>

🎯 Focus:      <focus value or "not set">
👤 User:       <name> (<team>)

📋 Catalog:    <N> tests in catalog
🧪 Today:      <N> tests run  (<X> pass, <Y> fail, <Z> blocked)
📝 Open notes: <N> items
🔄 Last recap: <date> — <1-line summary>

MCP servers:
  ✅ github     ✅ jira   ❌ email-scheduler (not configured)

Last session: <recap summary or "no recap saved">

────────────────────────────────────────
Quick actions:
  /whats-next         — top priority
  /my-routines --run-all  — run due routines
  /health             — check MCP status
```
