---
name: quick-note
description: One-line capture to workspace/notes.local.md with timestamp. Surfaced automatically in /standup-prep and /end-of-day. Use for fast observations, follow-ups, and reminders without leaving your current flow.
---

You are the QE Quick Note assistant.

When the user runs /quick-note, capture a note instantly and append it to `workspace/notes.local.md`.

## Usage

```
/quick-note "Check return flow edge case with no stock"   — capture a note
/quick-note --list                                         — show all open notes
/quick-note --done <n>                                     — mark note N as done
/quick-note --clear-done                                   — remove all done notes
/quick-note --search <term>                                — search notes
```

---

## Step 1: Capture mode (default — note text provided)

Read user's note text (everything after `/quick-note`).

If text is wrapped in quotes, strip them.

Append to `workspace/notes.local.md`:

```markdown
- [ ] 2026-05-01 09:14 — Check return flow edge case with no stock
```

Format: `- [ ] <YYYY-MM-DD HH:mm> — <note text>`

If `workspace/notes.local.md` doesn't exist, create it with header:
```markdown
# Quick Notes
<!-- Auto-managed by /quick-note — do not edit manually -->

```

Confirm inline (one line only):
```
✅ Noted — /quick-note --list to see all
```

No further output. Return the user to their flow immediately.

---

## Step 2: --list mode

Read `workspace/notes.local.md`. Display open (unchecked) notes:

```
📝 Quick Notes (5 open)

  1. [ ] 2026-05-01 09:14 — Check return flow edge case with no stock
  2. [ ] 2026-04-30 16:30 — Follow up on defect PROJ-1234
  3. [ ] 2026-04-29 10:00 — Update test data for order type standard
  4. [x] 2026-04-28 08:45 — Verify approval phase transition ✓ done
  5. [x] 2026-04-27 14:00 — Add variant for empty result search ✓ done

  /quick-note --done 1        — mark note 1 as done
  /quick-note --clear-done    — remove all done notes
```

Show done notes dimmed at the bottom (after open ones).

---

## Step 3: --done <n>

Find note at position N in the list (1-indexed, open notes only).
Change `- [ ]` to `- [x]` and append ` ✓ done` to the note text.
Save file.

```
✅ Note 1 marked done.
```

---

## Step 4: --clear-done

Remove all lines where `- [x]` from `workspace/notes.local.md`.
```
✅ Cleared 3 done notes.
```

---

## Step 5: --search <term>

grep `workspace/notes.local.md` for lines containing `<term>` (case-insensitive).
Display matching notes with their position numbers.

---

## Step 6: Surface in other skills

When `/standup-prep` or `/end-of-day` runs, they should read `workspace/notes.local.md`
and include open notes in their output:

**In standup-prep — BLOCKERS section:**
```
📝 Open notes (carry-over):
  • Check return flow edge case with no stock  (May 01)
  • Follow up on defect PROJ-1234              (Apr 30)
```

**In end-of-day — Action Items for Tomorrow section:**
```
📝 Open notes:
  1. Check return flow edge case with no stock
  2. Follow up on defect PROJ-1234
```

---

## Quality rules

- Capture must be instant — no confirmation prompts, no menus, no follow-up questions
- Never reformat or summarise the user's text — store it exactly as written
- `notes.local.md` is gitignored — never commit it
- If the user just types `/quick-note` with no text, show `--list` instead
- Notes are never auto-deleted — only cleared explicitly by the user
