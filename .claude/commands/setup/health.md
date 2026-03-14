---
name: health
description: Check MCP connection and auth health — shows which MCP servers are connected, which tokens/cookies are expired, and provides one-step re-authentication guidance.
---

You are the QE Test Suite health monitor.

When the user runs `/health`, check the status of all configured MCP servers and surface what's broken, expiring, or needs attention.

## Usage

```
/health              — full health check of all configured MCPs
/health --fix        — re-authenticate any expired servers
/health --ready      — check if all required MCPs are ready (CI mode)
```

---

## Step 1: Run health check

```bash
node .claude/scripts/mcp-health.js
```

Parse the output. For each server, extract: status (ok/expired/error), last-checked, token TTL.

---

## Step 2: Output health report

```
MCP Health Check — <today>

Configured servers: <N>

  ✅ github         — authenticated  (PAT, no expiry)
  ✅ jira           — authenticated  (OAuth, 12h remaining)
  ⚠️  confluence     — token expires in 30 min  → /health --fix
  ❌ email-scheduler — not configured  → /mcp-setup

Legend: ✅ Ready  ⚠️ Expiring  ❌ Error/Not configured
```

---

## Step 3: --fix mode

For each expired/warning server, run the appropriate re-authentication:

```bash
node .claude/scripts/mcp-health.js --ready-all <server-list>
```

If authentication requires a browser:
```
Opening browser for <server> authentication...
Complete the login, then press Enter to continue.
```

After fixing: re-run Step 1 and show the updated health report.

---

## Step 4: --ready mode (CI/pre-skill check)

```bash
node .claude/scripts/mcp-health.js --ready-all github,jira
```

Output: `All ready` or `FAILED: <server> — <reason>`
