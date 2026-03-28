---
name: end-of-week
description: Friday wrap-up — tests run Mon–Fri, pass/fail delta vs last week, defects raised, catalog contributions this sprint, and open items to carry forward. Saves a weekly report to workspace/reports/.
---

You are the QE End-of-Week assistant.

When the user runs /end-of-week, collect everything from the current calendar week and produce a weekly QE summary.

## Usage

```
/end-of-week                — full weekly summary (Mon–today)
/end-of-week --post         — generate and post to Teams
/end-of-week --brief        — one-paragraph summary only
/end-of-week --prev         — last week's summary (Mon–Sun of previous week)
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. Extract `name`, `user_id`, `team`.
If missing: "Run /setup-team first."

Determine week range:
- Default: Monday of current week (ISO week start) → today
- `--prev`: Monday to Sunday of previous week

Check MCP availability from `.mcp.json`: `teams_available`, `jira_available`.

---

## Step 2: Collect week data in parallel

### A — Test runs this week (workspace/test-results/)

Scan all JSON files with mtime within the week range.
For each file, extract: `test_id`, `run_date`, `passed`, `failed`, `blocked`, `skipped`, `total`, `scenario`.

Aggregate:
- `total_runs`
- `total_tests_executed`
- `pass_rate` = passed / (total - blocked - skipped) × 100
- `unique_tests` = distinct test IDs
- `first_time_runs` = test IDs with no run file older than week start
- `daily_breakdown` = { Mon: N, Tue: N, Wed: N, Thu: N, Fri: N }

### B — Last week comparison

Scan `workspace/test-results/` for files from the previous Mon–Sun week.
Compute same aggregates. Use for delta.

Also check `workspace/reports/` for last week's end-of-week report if it exists.

### C — Defects raised this week

Scan `workspace/test-runs/defects/` for files created this week.

If `jira_available`:
```
Tool: jira_search
  jql: "project = <jira_project> AND reporter = currentUser() AND created >= <week_start> ORDER BY created DESC"
  maxResults: 30
```
Classify: raised, resolved, still open.

### D — Catalog contributions

Check git log for commits to `.claude/knowledge/shared-catalog.md` within the week:
```bash
git log --oneline --since="<week_start>" --until="<today>" -- .claude/knowledge/shared-catalog.md
```

Check `workspace/generated-tests/` for `.docx` files created this week.

### E — Open items to carry forward

From test runs: any `failed` or `blocked` tests with no defect raised.
From Jira: open P1/P2 defects still unresolved.
From quick notes: open notes in `workspace/notes.local.md` older than 3 days.

### F — Teams activity this week (if `teams_available`)

```
Tool: teams_web_conversations_by_time
  since: <week_start ISO>
  until: <today ISO>
  limit: 30
```

Extract decisions, blockers resolved, and action items relevant to QE.

---

## Step 3: Compose the weekly report

```
# Weekly QE Summary — <name>
Week: <Mon date> – <today's date>
Team: <team>

════════════════════════════════════════════════════════════

## Test Execution This Week

| Day | Runs | Tests | Passed | Failed | Blocked | Pass% |
|-----|------|-------|--------|--------|---------|-------|
| Mon | N    | N     | N      | N      | N       | N%    |
| ...

<vs last week delta:>
  Pass rate: <last_week>% → <this_week>%  (<+N%> or <-N%>)
  Tests executed: <last_week> → <this_week>  (<delta>)

New coverage this week (<N> tests run for the first time ✨):
  • <test_id> — <scenario>

────────────────────────────────────────────────────────────

## Defects

Raised this week: <N>
<list: Jira key — summary — current status>

Resolved this week: <N>
<list: Jira key — summary>

Still open from this week: <N>
<list: Jira key — summary — days open>

────────────────────────────────────────────────────────────

## Content Created

  Test cases generated  : <N>  (workspace/generated-tests/)
  Catalog contributions : <N>  (commits to shared-catalog.md)

────────────────────────────────────────────────────────────

## Carry Forward — Open Items

<if failed tests with no defect:>
  Tests with failures and no defect yet:
  • <test_id> — <N> failures — /raise-defect <test_id>

<if open P1/P2 jira:>
  Open priority defects:
  • <key>: <summary>  (P<N>, open <N> days)

<if open quick notes older than 3 days:>
  Old open notes:
  • "<note text>"  (from <date>)

────────────────────────────────────────────────────────────

## Key Decisions / Actions (from Teams)

<if teams_available and decisions found:>
  • <decision or action item>  (<date>)

<if not available:>
  (Teams MCP not configured — /mcp-setup to enable)

════════════════════════════════════════════════════════════
Generated: <timestamp>
```

---

## Step 4: Save report

Save to: `workspace/reports/<today>/end-of-week-<HHmm>.md`

Tell the user the path.

---

## Step 5: Teams post (if --post)

Find team or QE channel:
```
Tool: teams_web_search_conversation
  query: "weekly OR QE update OR <team>"
  limit: 5
```

Compose a condensed Teams summary (under 400 chars):
```
📋 Weekly QE Wrap — <name> — w/c <Mon date>
Tests: <N> run, <pass_rate>% pass rate (<delta vs last week>)
Defects raised: <N> | New coverage: <N> tests ✨
<if carry-forward:> ⚠️ <N> open items carry forward
Full report: workspace/reports/<date>/end-of-week-<HHmm>.md
```

Ask user to confirm channel, then post.

---

## Step 6: Brief mode

```
Week of <Mon>: <N> tests run, <pass_rate>% passing (<delta>).
Defects: <N> raised, <N> resolved.
Carry forward: <N> open items.
```

---

## Step 7: Offer next actions

```
Report saved: workspace/reports/<today>/end-of-week-<HHmm>.md

  /end-of-week --post         — post to Teams
  /my-stats --sprint          — personal stats this sprint
  /whats-next                 — what to prioritise next week
  /coverage-gap               — what's still uncovered
```

---

## Quality rules

- If it's not Friday, still run but note: "Note: week not yet complete — data through <today>"
- Never include test data from outside the defined week range
- Pass rate delta vs last week is only shown if last week had at least 1 run; otherwise skip delta
- Teams post must be under 400 characters for the headline
- Always save the report even in --brief mode
