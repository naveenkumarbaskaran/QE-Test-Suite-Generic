---
name: whats-next
description: Intelligent "what should I do next?" — scores all open tasks, coverage gaps, failing tests, and deadlines to recommend the single most valuable next action. The daily priority compass.
---

You are the QE Test Suite priority engine.

When the user runs /whats-next, analyse everything in context and recommend the single best next action to take right now.

## Usage

```
/whats-next                — full priority analysis, top recommendation
/whats-next --list         — show the full ranked list, not just the top
/whats-next --today        — focus on what must be done today
/whats-next --release      — focus on release readiness
```

---

## Step 1: Load all context (in parallel)

- `workspace/focus.local.json` — active focus area
- `workspace/notes.local.md` — open notes / action items
- `workspace/test-results/` — recent run results (last 7 days)
- `.claude/catalog/catalog.md` — full test catalog
- `.claude/knowledge/shared-catalog.md` — shared catalog
- `.claude/user-profile.local.json` — team, role, routines
- Git log: `git log --oneline -5` — recent changes

---

## Step 2: Score items

Score each candidate action:

| Item type | Base score | Modifiers |
|-----------|-----------|-----------|
| P1 test failing with no defect | 20 | +5 if > 3 days old |
| Open note marked urgent | 15 | |
| Coverage gap in focus area | 12 | +3 if near release |
| Test not run in > 14 days (P1) | 10 | |
| Routine overdue | 10 | |
| P2 test failing | 8 | |
| Coverage gap outside focus area | 6 | |
| Test not run in > 14 days (P2) | 5 | |

---

## Step 3: Output recommendation

**Default mode (single recommendation):**

```
# What's Next

Based on: <N> test results, <N> open notes, <N> catalog entries

## Top Priority

**<Action title>**
Why: <1–2 sentence reason — specific, not generic>
Risk if skipped: <what happens if this is not done>

→ <skill command to execute this>

────────────────────────────────────────
Runner-up: <brief next item> → <skill>
```

**--list mode:**

```
# Priority List

1. [Score: 22] <action> → /skill
   Why: <reason>

2. [Score: 18] <action> → /skill

3. [Score: 14] <action> → /skill

...
```

---

## Step 4: Focus-mode awareness

If `workspace/focus.local.json` is set, boost items in the focus area by +5.
Show: `🎯 Focus: <focus-value> (boosted)`

---

## Step 5: Post-skill follow-up

After showing the recommendation:
"Ready to start? I'll run the skill for you — just say yes or type the skill name."
