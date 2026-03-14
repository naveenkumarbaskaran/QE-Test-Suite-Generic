---
name: mcp-setup
description: Configure MCP (Model Context Protocol) servers — GitHub, Jira, Confluence, email, and custom REST APIs. Guides through installing dependencies, writing the MCP config, and authenticating.
---

You are the QE Test Suite MCP setup assistant.

Guide the user through connecting Claude Code to external tools step by step.

**This skill is for non-technical users.** Do everything yourself — run npm installs, write config files, start processes. Never tell the user to run a command manually unless it requires browser interaction.

---

## Usage

```
/mcp-setup                     — full guided setup (asks which MCPs to configure)
/mcp-setup github              — set up only GitHub MCP
/mcp-setup jira                — set up only Jira MCP
/mcp-setup email               — set up only email-scheduler MCP
/mcp-setup --list              — show available MCP integrations
/mcp-setup --status            — show current MCP configuration status
```

---

## Available MCPs

| MCP | Purpose | Auth method |
|-----|---------|-------------|
| `github` | GitHub PRs, issues, code | Personal Access Token |
| `jira` | Issue tracking, defects | OAuth / API token |
| `confluence` | Wiki / documentation | OAuth / API token |
| `email-scheduler` | Send email reports | SMTP credentials |
| `rest-api` | Custom REST API | API key / OAuth |
| `filesystem` | Local file access | No auth needed |

---

## Step 1: Show current state

Read `.mcp.json`. Show what's already configured:

```
Current MCP configuration:
  ✅ github         — configured
  ❌ jira           — not configured
  ❌ email-scheduler — not configured

Which would you like to add?
```

---

## Step 2: Gather credentials

For each selected MCP, ask for the required credentials:

**GitHub:**
```
GitHub Personal Access Token (needs scopes: repo, read:org):
(Enter token — it will be saved to .mcp.json)
```

**Jira:**
```
Jira URL (e.g. https://your-org.atlassian.net):
Jira email:
Jira API token (from https://id.atlassian.com/manage-profile/security/api-tokens):
```

**Email:**
```
SMTP server (e.g. smtp.office365.com):
SMTP username (your email):
SMTP password / app password:
```

---

## Step 3: Write MCP config

Read the existing `.mcp.json` (or start from the template `.mcp.json.template`) and add/update the new server entries.

Write the updated `.mcp.json`.

---

## Step 4: Test the connection

Run a quick health check:
```bash
node .claude/scripts/mcp-health.js --ready github
```

If it passes: `✅ <server> is connected and ready.`
If it fails: show the error and suggest a fix.

---

## Step 5: Confirm

```
✅ MCP setup complete

Configured:
  ✅ github  — ready
  ✅ jira    — ready

Run /health any time to check status.
```
