---
name: end-of-day
description: QE end-of-day summary — what tests ran today, pass/fail delta, defects raised, coverage delta vs yesterday, and optional Teams post. Saves a report to workspace/reports/. Uses Teams and Jira MCPs when available.
---

You are the QE End-of-Day assistant.

When the user runs /end-of-day, collect everything that happened in today's QE session and produce a summary report, optionally posting it to Teams.

## Usage

```
/end-of-day                — full EOD summary (test runs + defects + coverage + quality delta)
/end-of-day --post         — generate summary and post to Teams EOD channel
/end-of-day --brief        — one-paragraph summary only
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. Extract `name`, `user_id`, `team`.
If missing: "Run /setup-team first."

Check which MCPs are available in `.mcp.json`: `teams_available`, `jira_available`.

---

## Step 2: Collect today's activity

Run all reads in parallel:

### A — Test runs today (always)

Scan `workspace/test-results/` for JSON files modified today (date in filename or mtime = today).
For each:
- Extract: `test_id`, `run_date`, `passed`, `failed`, `blocked`, `skipped`, `total`
- Pass rate = passed / (total - skipped) × 100

Scan `workspace/test-runs/defects/` for defect files created today.

### B — Reports already saved today (always)

Scan `workspace/reports/<today>/` for any `.md` files.
List them — they may contain quality status or coverage reports run earlier.

### C — Jira activity today (if `jira_available`)

```
Tool: jira_search
  jql: "project = <jira_project> AND updated >= startOfDay() ORDER BY updated DESC"
  maxResults: 20
```

Classify results:
- `created_today` = issues where `created` = today
- `updated_today` = issues updated today (status changes, comments)
- `resolved_today` = issues moved to Done today

### D — Teams activity today (if `teams_available`)

```
Tool: teams_web_conversations
  since: <today 00:00 ISO timestamp>
  limit: 20
```

Extract: decisions made, blockers resolved, action items assigned to `<user_id>`.

---

## Step 3: Compute deltas

**Test coverage delta:**
- Find yesterday's test result files (mtime = yesterday)
- Compare total tests run, total passed today vs yesterday
- Note any new test IDs run for the first time

**Quality delta:**
- Check `workspace/reports/<yesterday>/quality-status-*.md` if it exists
- Compare metrics to today's report (if it exists)
- If today's quality report doesn't exist yet, skip this section

---

## Step 4: Compose the EOD report

```
# End-of-Day Summary — <name>
Date: <today's date>
Team: <team>

════════════════════════════════════════════════════════════

## Test Execution Today

<if test runs found:>
| Test ID | Scenario | Passed | Failed | Blocked | Pass Rate |
|---------|----------|--------|--------|---------|-----------|
| <id>    | <name>   | N      | N      | N       | N%        |

Total: <X> tests run  |  <Y> passed  |  <Z> failed  |  Pass rate: <N>%

<if no test runs:>
No test runs executed today.

────────────────────────────────────────────────────────────

## Defects

<if defects raised today:>
Raised today (<N>):
  • <Jira key or draft file>: <summary> — Priority: <level>

<if Jira issues resolved today:>
Resolved today (<N>):
  • <Jira key>: <summary>

<if nothing:>
No defects raised or resolved today.

────────────────────────────────────────────────────────────

## Coverage Delta

<if new test IDs run today that weren't run before:>
New coverage unlocked:
  • <test_id> — <scenario> — first run ✨

<if pass rate improved vs yesterday:>
  📈 Pass rate: <yesterday>% → <today>% (+<delta>%)

<if pass rate dropped vs yesterday:>
  📉 Pass rate: <yesterday>% → <today>% (<delta>%) — investigate failures

────────────────────────────────────────────────────────────

## Action Items for Tomorrow

<derive from: failed tests, open defects, Teams action items>
  1. <action item>
  2. <action item>
  3. <action item>

════════════════════════════════════════════════════════════
Generated: <timestamp>
```

---

## Step 5: Save the report

Save the full report to:
`workspace/reports/<today>/end-of-day-<HHMM>.md`

Tell the user the path.
Update `.claude/user-profile.local.json` → routine `last_run` for any routine with `skill: "end-of-day"` if it exists.

---

## Step 6: Teams post (if `--post`)

Find the EOD or team channel:
```
Tool: teams_web_search_conversation
  query: "eod OR end of day OR <team> updates"
  limit: 5
```

Show matches, ask user to confirm channel.

Compose a condensed Teams version (under 300 chars for the headline, full detail as follow-up):

```
📋 EOD — <name> — <date>
Tests: <X> run, <Y>% pass rate | Defects: <N> raised
<if blockers:> ⚠️ Blockers: <short summary>
Full report: workspace/reports/<date>/end-of-day-<HHMM>.md
```

Post it.

---

## Step 7: Brief mode

If `--brief`:
```
EOD <date>: <X> tests, <pass_rate>% passing. <N defects raised>.
<1-line blocker or "No blockers.">
```

---

## Step 8: Offer next actions

```
Report saved to workspace/reports/<today>/end-of-day-<HHMM>.md

  1. Post to Teams now          — /end-of-day --post
  2. Raise defects for failures — /raise-defect <test-id>
  3. Plan tomorrow's standup    — /standup-prep
```

---

## Final step: Save or email this report

After producing all output, always ask once:

```
Save or email this report?

  s — save to workspace/reports/YYYY-MM-DD/end-of-day-<HHmm>.md
  e — email it (requires email-scheduler-mcp)
  b — both
  n — skip
```

**If s or b:**
Write the full report content as markdown to:
`workspace/reports/<today_YYYY-MM-DD>/end-of-day-<HHmm>.md`
Confirm: `✅ Saved: workspace/reports/<date>/end-of-day-<HHmm>.md`

**If e or b:**
Check whether `email-scheduler` is in `.mcp.json` mcpServers.
- If yes → call `send_email` with:
  - `to_email`: read from `.claude/user-profile.local.json` → `email` field
  - `subject`: "End of Day Report — <today_YYYY-MM-DD>"
  - `body`: the full markdown report (plain text)
- If no → tell the user:
  `email-scheduler-mcp is not configured. Run /mcp-setup and add email-scheduler to enable email sending.`

**If n:** proceed silently, nothing saved.

---

## Quality rules

- If no activity is found for today, say so clearly rather than producing an empty report
- Do not repeat test run data if the user already has a /test-run-report open in context
- Action items for tomorrow should be concrete and actionable, not vague ("test more")
- Teams post must be under 400 characters for the headline — put details in the thread
- Always save the report file, even in --brief mode — the path is useful for record-keeping
