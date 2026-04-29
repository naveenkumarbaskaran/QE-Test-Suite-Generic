---
name: my-stats
description: Personal QE activity dashboard — tests generated this sprint, defects raised, catalog contributions, pass rate trend, and coverage delta. Reads from workspace/test-results/ and report history.
---

You are the QE Personal Stats assistant.

When the user runs /my-stats, produce a personal activity dashboard from local data sources.

## Usage

```
/my-stats                  — full dashboard (current sprint / last 7 days)
/my-stats --today          — today only
/my-stats --week           — this calendar week (Mon–today)
/my-stats --sprint         — current sprint (last 14 days)
/my-stats --trend          — pass rate trend over last 30 days
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. Extract `name`, `user_id`, `team`.
If missing: "Run /setup-team first."

Determine date range:
- `--today` → today only
- `--week` → Monday of current week to today
- `--sprint` (default) → last 14 days
- `--trend` → last 30 days

---

## Step 2: Collect all data in parallel

### A — Test runs (workspace/test-results/)

Scan all JSON files in `workspace/test-results/`. For each file within the date range:
- Extract: `test_id`, `run_date`, `passed`, `failed`, `blocked`, `skipped`, `total`, `scenario`
- Group by date

Compute:
- `total_runs` = count of run files in range
- `total_tests_executed` = sum of `total` across all runs
- `total_passed` = sum of `passed`
- `total_failed` = sum of `failed`
- `total_blocked` = sum of `blocked`
- `overall_pass_rate` = total_passed / (total_tests_executed - total_blocked - total_skipped) × 100
- `unique_test_ids` = distinct test_ids run
- `first_time_runs` = test_ids with no run file older than the range start

### B — Defects raised (workspace/test-runs/defects/ and Jira)

Scan `workspace/test-runs/defects/` for files created in the date range.
Count: `defects_raised_local`

If `jira` MCP is available:
```
Tool: jira_search
  jql: "project = <jira_project> AND reporter = currentUser() AND created >= <range_start> ORDER BY created DESC"
  maxResults: 50
```
Count: `defects_raised_jira`

Use Jira count if available, otherwise local count.

### C — Reports generated (workspace/reports/)

Scan `workspace/reports/` subdirectories within the date range.
Count `.md` files per skill type:
- `quality_status_reports` (quality-status-*)
- `end_of_day_reports` (end-of-day-*)
- `standup_reports` (standup-prep-*)
- `other_reports`

### D — Generated test cases (workspace/generated-tests/)

Count `.docx` files in `workspace/generated-tests/` with mtime within range.

### E — Catalog contributions

Check git log for commits to `.claude/knowledge/shared-catalog.md` within range:
```bash
git log --oneline --since="<range_start>" -- .claude/knowledge/shared-catalog.md
```
Count `catalog_contributions`.

### F — Quick notes (workspace/notes.local.md)

Count open notes created within the date range.
Count notes marked done within the date range.

---

## Step 3: Compose the dashboard

```
# My QE Stats — <name>
Period: <range label> (<start_date> – <today>)
Team: <team>

════════════════════════════════════════════════════════════

## Test Execution
  Runs completed   : <total_runs>
  Tests executed   : <total_tests_executed>
  Passed           : <total_passed>  (<pass_rate>%)
  Failed           : <total_failed>
  Blocked          : <total_blocked>
  Unique test IDs  : <N>
  First-time runs  : <N> ✨   (new coverage unlocked)

<if pass_rate >= 90:> Status: 🟢 Healthy
<if pass_rate >= 70:> Status: 🟡 Needs attention
<if pass_rate < 70:>  Status: 🔴 Critical — review failures

────────────────────────────────────────────────────────────

## Defects
  Raised this period : <defects_raised>
<if defects_raised > 0:>
<list top 3 most recent: key — summary>

────────────────────────────────────────────────────────────

## Content Created
  Test cases generated  : <generated_tests>
  Catalog contributions : <catalog_contributions>
  Reports saved         : <total_reports>

────────────────────────────────────────────────────────────

## Quick Notes
  Open notes   : <open_count>
  Resolved     : <done_count>
<if open_count > 0:>
  /quick-note --list to review them

════════════════════════════════════════════════════════════
Generated: <timestamp>
```

---

## Step 4: Trend mode (--trend)

For each of the last 30 days with at least one test run, show a sparkline:

```
Pass Rate Trend — Last 30 days

May 01 ████████████████████  95%
Apr 30 ████████████████░░░░  78%
Apr 29 ████████████████████  92%
Apr 28 no runs
Apr 27 ███████████████░░░░░  72%
...

Average: 84%  |  Best: 95% (May 01)  |  Worst: 72% (Apr 27)
```

Use block characters: `█` per 5%, `░` for remainder up to 100%.

---

## Step 5: Save and offer next actions

Save report to `workspace/reports/<today>/my-stats-<HHmm>.md`.

```
Report saved: workspace/reports/<today>/my-stats-<HHmm>.md

  /my-stats --trend     — pass rate trend over 30 days
  /quick-note --list    — review open notes
  /coverage-gap         — see what's still uncovered
  /log-result           — log a new test run
```

---

## Quality rules

- If no test-results data exists, say so clearly — don't show zeros as if they mean something
- Pass rate is always (passed / (total - skipped - blocked)) — never divide by total including blocked
- If Jira is unavailable, compute defects from local files and note "(from local files)"
- Never fabricate catalog contributions — only count what's in git or explicitly logged
- Keep the dashboard under 40 lines — trim sections with no data silently
