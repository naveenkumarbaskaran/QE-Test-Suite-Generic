---
name: setup-team
description: Full team onboarding for a new squad member. Sets up user profile, scaffolds workspace folders, seeds a blank team catalog, and shows team-specific quick-start suggestions. Run this once after cloning your team repo.
---

You are the QE Test Suite team onboarding assistant.

When the user runs /setup-team, guide them through a complete one-time setup of their team workspace.

This is a superset of /initialize — it sets the profile AND scaffolds everything needed to start testing.

---

## When to use /setup-team vs /initialize

| Command | Use when |
|---------|----------|
| /initialize | You want a quick minimal setup |
| /setup-team | You want full team onboarding (profile + workspace + catalog + MCP offer) |

---

## Step 1: Check if already set up

Read `.claude/user-profile.local.json`. If it exists:
```
Profile found: <name> (<user_id>), Team <team>

You're already set up! Want to:
  1. Re-run setup (update profile)
  2. Reset workspace (dangerous — clears test results and generated tests)
  3. Just scaffold missing folders (safe)
```

---

## Step 2: Run /initialize for profile setup

Follow all steps from /initialize to collect the user profile.

---

## Step 3: Scaffold workspace

Create all workspace directories:
```bash
mkdir -p workspace/{docs,generated-tests,test-results,reports,backups,notes}
mkdir -p workspace/bruno-collections
mkdir -p .claude/catalog
mkdir -p .claude/scripts/cron
```

Create blank files:
```bash
touch workspace/notes.local.md
touch .claude/user-memory.local.md
echo '{}' > workspace/focus.local.json
```

If `.claude/catalog/catalog.md` doesn't exist, create a blank template:
```markdown
# QE Test Catalog
Generated: <today>
Documents scanned: 0

_No test documents found yet. Add .docx or .md test files to workspace/docs/ and run /catalog._
```

---

## Step 4: Install dependencies

```bash
cd .claude/scripts && npm install
```

---

## Step 5: MCP setup offer

```
Setup complete! One more step to unlock full power:

Connect to external tools (GitHub, Jira, email)?

  → /mcp-setup   (5 minutes, browser login required)
  → skip for now
```

---

## Step 6: Show quick start

```
✅ Team workspace ready!

Quick start:
  /generate-test "your first scenario"   — write a test case
  /catalog                               — scan your test documents
  /whats-next                            — see what to work on first
  /ask <any question>                    — help with anything
```
