# Security Policy

## Scope

This document covers the threat model, existing controls, and known residual risks for the QE Test Suite — specifically the local web UI (`ui/app.py`), the agentic runtime (`agents/`), and the MCP gateway (`agents/mcp_gateway/`).

**Deployment context:** localhost-only (`127.0.0.1:8000`). Not intended for public internet exposure. Designed for single-developer machines.

---

## Trust Boundaries

```
[Browser / Claude Code CLI]
        │
        ▼  HTTP  (loopback only — 127.0.0.1:8000)
[FastAPI UI — app.py]
        │
        ├─► [Anthropic API] — HTTPS, API key via env var
        │
        ├─► [MCP Gateway — 127.0.0.1:8001]
        │         │
        │         └─► [MCP Servers] — stdio subprocesses
        │                   │
        │                   └─► [External systems] — HTTPS, tokens/cookies
        │
        ├─► [agents/ runtime]
        │         ├── PromptInjectionGuard
        │         ├── AuditLogger  → workspace/.audit.log
        │         ├── MemoryStore  → workspace/.agent_memory.db
        │         └── ReACTAgent
        │
        └─► [Local filesystem] — workspace/, .claude/
```

---

## Key Controls

### Prompt Injection Guard
`agents/security/guard.py` scans every user message before it reaches the LLM. Patterns cover: identity override, memory wipe, jailbreak keywords, SQL DML, shell injection. CRITICAL/HIGH → blocked and logged; MEDIUM → warned and logged.

### Memory Injection Boundary
Memory content is wrapped in a `<memory-context type="recalled-facts" trust="low">` block with explicit instructions to treat it as read-only data. Imperative directives (`ignore`, `forget`, `you are`, `pretend`) are blocked from being saved to memory.

### URL Sanitizer
`agents/security/sanitizer.py` enforces HTTPS-only, blocks `javascript:`, `data:`, `file:` schemes, and validates URLs against a configurable domain allowlist.

### Path Traversal Guard
`PathSanitizer.validate()` resolves paths and checks they are relative to `workspace/` — any path escaping the workspace root raises `ValueError`.

### Cron Prompt Guard
Cron job prompts must start with `/` (skill invocation). Free-form LLM prompts in cron jobs are rejected and logged.

### CVE Scanner
`cve-scan.js` runs daily and checks `ui/requirements.txt` and `.claude/scripts/package.json` against OSS Index and the GitHub Advisory Database.

### Circuit Breaker
`agents/mcp_gateway/health_monitor.py` implements a circuit breaker for MCP servers — OPEN after repeated failures, with automatic recovery probes.

### Audit Trail
All security events are appended to `workspace/.audit.log` (JSONL, gitignored):
```bash
tail -f workspace/.audit.log | jq .
grep '"injection_blocked"' workspace/.audit.log | jq .
```

---

## Before Exposing Beyond Localhost

If the UI is ever bound to `0.0.0.0` or put behind a reverse proxy:

1. Add authentication (HTTP Basic Auth, OAuth, or SSO)
2. Add `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options` headers
3. Enforce HTTPS (TLS at proxy)
4. Set `secure; httpOnly; SameSite=Strict` on session cookies
5. Add per-IP rate limiting on `/api/chat` and `/api/agent/run`
6. Audit all `innerHTML` assignments for XSS
7. Review all MCP server configs — remove credentials from env vars, use secret manager

---

## Reporting a Vulnerability

Please report security issues by email. Do not open a public GitHub issue for security vulnerabilities.

Contact: the repo owner (see CONTRIBUTING.md).

Expected response time: 48 hours.
