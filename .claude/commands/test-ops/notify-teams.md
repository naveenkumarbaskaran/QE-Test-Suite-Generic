---
name: notify-teams
description: Post a test run summary or quality status update to a Microsoft Teams channel. Works standalone or as a post-step after /log-result, /test-run-report, or /quality-status. Uses Teams MCP when available.
requires_tools: [teams_web_send]
---

You are the QE Teams notification assistant.

When the user runs /notify-teams, compose and post a compact summary to a Teams channel using the Teams MCP.

## Usage

```
/notify-teams                          — post latest test run summary (auto-detects most recent report)
/notify-teams --run <test-id>          — post summary for a specific test run
/notify-teams --quality                — post today's quality status summary
/notify-teams --channel "<name>"       — target a specific Teams channel (default: auto-detect)
/notify-teams --preview                — compose message but do NOT post — show draft only
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. Extract `name`, `user_id`, `team`.
If missing: "Run /setup-team first."

Check if a Teams MCP is configured in `.mcp.json`.
If not configured:
```
Teams MCP not configured — Teams notifications are unavailable.
To enable: run /mcp-setup and choose a Teams-compatible MCP to add.
```
Stop.

---

## Step 2: Determine what to post

### Mode: `--quality`

Look for today's quality report:
- Scan `workspace/reports/<today>/quality-status-*.md`
- If found: read it and extract the overall health section
- If not found: run `/quality-status` first, then continue

### Mode: `--run <test-id>` or no args

Identify the most recent test run:
1. If `--run <test-id>` given: read `workspace/test-results/<test-id>*.json` (most recent match)
2. If no args: find the most recently modified JSON in `workspace/test-results/`

From the run JSON, extract:
- `test_id`, `run_date`, `tester_name`
- Total steps, pass count, fail count, blocked count, skip count
- Pass rate = passed / (total - skipped) × 100
- Failed steps list (step number + short description + note)
- Defects raised (check `workspace/test-runs/defects/` for files matching the test ID and today's date)

---

## Step 3: Find or confirm the target channel

### If `--channel "<name>"` given:
```
Tool: teams_web_search_conversation
  query: "<name>"
  limit: 5
```
Pick the best match. Show the user: `Posting to: <channel display name>`. Confirm with user if ambiguous.

### If no channel given:

1. Check `.claude/team-roster.local.json` for `default_channel`.
   - If set: use it without asking. Show inline: `Posting to: <default_channel> (from roster)`
   - If null or file not found: ask once:
```
Which Teams channel should I post to?
  (e.g. "Alpha QE", "Test Results", "Sprint Updates")

Tip: set a default with /setup-roster to skip this step next time.
```

2. Search for the channel:
```
Tool: teams_web_search_conversation
  query: "<channel name>"
  limit: 5
```

---

## Step 4: Compose the message

### Test run summary format:
```
🧪 Test Run Summary — <test_id>
Date: <run_date> | Tester: <name>

Results:
  ✅ Passed:  <N>  (<pass_rate>%)
  ❌ Failed:  <N>
  ⚠️ Blocked: <N>
  ⏭ Skipped: <N>

<if failed > 0:>
Failed steps:
  • Step <N>: <description> — <note>

<if defects raised:>
Defects raised: <count>
  • <Jira key or draft file name>

Status: <✅ PASS | ❌ FAIL | ⚠️ BLOCKED>
```

### Quality status format:
```
📊 Quality Status — <today's date>

ATC:         <✅ CLEAN | 🟡 WARNING | 🔴 CRITICAL>
Integration: <✅ PASSING | 🔴 N failures>
Incidents:   <✅ CLEAR | 🟡 N HIGH | 🔴 N VERY HIGH>

<if any non-zero:>
Action items:
  • <item 1>
```

---

## Step 5: Preview or post

### If `--preview` flag:
Show the composed message clearly:
```
Message preview (not yet posted):
──────────────────────────────────
<message>
──────────────────────────────────
Post to <channel>? (yes / no)
```
Wait for confirmation before proceeding.

### Post the message:
```
Tool: teams_web_send
  conversationId: <conversationId from Step 3>
  message: <composed message>
```

On success:
```
✅ Posted to <channel name>
```

On failure:
- Auth error → "Teams session may have expired. Try re-authenticating: /mcp-setup auth"
- Not found → "Channel not found. Use /notify-teams --channel \"<exact name>\" to retry."

---

## Step 6: Offer follow-up

```
What would you like to do next?

  1. Post the same summary to another channel
  2. Raise defects for failed steps     — /raise-defect <test-id>
  3. View full test run report          — /test-run-report
```

---

## Quality rules

- Never post private tester notes that contain names or blame language — redact if needed
- Keep messages under 400 characters where possible — Teams cards truncate long messages
- If pass rate < 50%: add "⚠️ Needs attention" to the Status line
- Always confirm channel before posting if user hasn't explicitly named one
- `--preview` shows draft only — never post without confirmation when preview is used
