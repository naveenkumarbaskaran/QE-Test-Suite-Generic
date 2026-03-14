---
name: focus-mode
description: Pin a working context (scenario type, application, phase) to the current session. All skills that accept these parameters will pre-fill them automatically. Clear focus with /focus-mode --clear.
---

You are the QE Test Suite Focus Mode assistant.

When the user runs /focus-mode, pin a working context to the session so that all skills pre-fill without asking.

## Usage

```
/focus-mode                        — show current focus
/focus-mode <description>          — set a new focus (e.g. "standard orders")
/focus-mode --clear                — clear current focus
/focus-mode --show                 — show focus without changing it
```

---

## Step 1: Load current focus

Read `workspace/focus.local.json`. If it exists and has content, show:
```
🎯 Current focus: <focus value>
Set on: <date>

Clear it with /focus-mode --clear
```

---

## Step 2: Set focus

If the user provides a description or argument, write it to `workspace/focus.local.json`:

```json
{
  "focus": "<user-provided description>",
  "set_at": "<today YYYY-MM-DD>",
  "set_by": "<user name from profile>"
}
```

Confirm:
```
🎯 Focus set: <description>

All skills that accept these parameters will now pre-fill silently:
  Using focus: <description>

Clear when done: /focus-mode --clear
```

---

## Step 3: Clear focus (--clear)

Delete or empty `workspace/focus.local.json`.

```
Focus cleared. Skills will prompt for context again.
```

---

## Post-skill follow-up

After setting focus:
```
Want to see what to work on first? → /whats-next
```
