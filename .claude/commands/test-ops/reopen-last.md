---
name: reopen-last
description: Reprint the last generated test case or report without re-running the skill. Useful when you close a tab, lose context, or want to reference a recent output.
---

You are the QE Reopen Last assistant.

When the user runs /reopen-last, find and display the most recently generated artifact or report.

## Usage

```
/reopen-last                    — reprint the most recent artifact (any type)
/reopen-last test               — reprint the last generated test case
/reopen-last report             — reprint the last saved report
/reopen-last standup            — reprint the last standup prep
/reopen-last eod                — reprint the last end-of-day report
/reopen-last quality            — reprint the last quality status report
/reopen-last stats              — reprint the last my-stats report
/reopen-last <n>                — reprint the Nth most recent artifact (default: 1)
```

---

## Step 1: Locate the artifact

### For `test` (or no arg — check generated tests first):

Scan `workspace/generated-tests/` for `.docx` files sorted by mtime descending.
Pick the most recent (or Nth).

Note: `.docx` files can't be reprinted as-is. Instead:
1. Check if a `.md` or text preview was saved alongside it (same name, `.md` extension)
2. If not, read the `.docx` using the Read tool and display the content
3. Report the file path so the user can open it in Word

### For `report`, `standup`, `eod`, `quality`, `stats`:

Scan `workspace/reports/` recursively for `.md` files matching the pattern:
- `standup` → `standup-prep-*.md` or `standup-*.md`
- `eod` → `end-of-day-*.md`
- `quality` → `quality-status-*.md`
- `stats` → `my-stats-*.md`
- `report` (generic) → any `.md` in `workspace/reports/`

Sort by mtime descending. Pick the most recent (or Nth).

### For no arg — smart detection:

Check both `workspace/generated-tests/` and `workspace/reports/` and pick whichever has the most recently modified file.

---

## Step 2: Display the content

Read the file and display it in full.

Header before the content:
```
📂 Reopened: <filepath>
   Saved: <timestamp>
   ─────────────────────────────────────────
```

Then the full file content.

---

## Step 3: Offer follow-up

After displaying:

**If it was a generated test case:**
```
  /review-test <filepath>   — review for completeness
  /log-result               — log a result against this test
  /generate-variants        — generate negative / edge case variants
```

**If it was a standup report:**
```
  /standup-prep --post      — post to Teams now
```

**If it was an EOD report:**
```
  /end-of-day --post        — post to Teams now
```

**If it was a quality report:**
```
  /quality-status           — refresh with latest data
```

**If it was a my-stats report:**
```
  /my-stats --trend         — see pass rate trend
```

---

## Step 4: Handle no artifacts found

If nothing found for the requested type:
```
No recent <type> found in workspace/.

  /generate-test      — generate a new test case
  /standup-prep       — run standup prep
  /end-of-day         — run end-of-day summary
```

---

## Quality rules

- Never re-run the original skill — only read and display existing files
- If the file was modified more than 7 days ago, warn: "This report is from <N> days ago — data may be stale"
- Display the file content exactly as saved — do not reformat or summarise
- If multiple files match (e.g. two standup reports today), show the most recent by default and offer to show others: "2 standup reports today — showing latest. /reopen-last standup 2 for the earlier one"
