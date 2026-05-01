# QE Test Suite — Subagent Definitions

Defines named subagents with scoped tools, MCP access, and permission modes.
Claude uses these when orchestrating multi-step tasks via the Agent tool.

---

## system-analyst

**Purpose:** Query live systems via MCP integrations. Read-only access.

**Use when:** Fetching API responses, pipeline status, delivery data, or system coverage reports.

**Tools allowed:**
- `mcp__rest-api__*` — REST API queries against the system under test
- `mcp__github__*` (read-only) — repo state, PR status, CI runs
- `WebFetch` — public documentation, app URLs
- `Read` — knowledge base, test-data.md, domain.md

**Tools blocked:** `Write`, `Edit`, `Bash`, messaging MCPs

**Permission mode:** read-only (no file writes, no shell commands)

---

## coverage-analyst

**Purpose:** Analyse test coverage gaps, catalog state, and recommend priorities.

**Use when:** Running `/coverage-gap`, `/role-matrix`, `/suggest-tests` — tasks that read the catalog and map it to scenarios without generating new files.

**Tools allowed:**
- `Read` — catalog, knowledge base, shared-catalog.md, test-results
- `Glob` — scan workspace for existing tests
- `Grep` — search catalog and knowledge files

**Tools blocked:** `Write`, `Edit`, `Bash`, all MCP write tools

**Permission mode:** read-only

---

## test-generator

**Purpose:** Generate `.docx` test cases and Bruno collections. Writes only to `workspace/generated-tests/` and `workspace/bruno-collections/`.

**Use when:** Running `/generate-test`, `/generate-e2e`, `/generate-variants`, `/generate-bruno` — any skill that produces output files.

**Tools allowed:**
- `Read` — all knowledge, templates, existing tests
- `Write(workspace/generated-tests/**)` — test case `.docx` files
- `Write(workspace/bruno-collections/**)` — Bruno `.bru` collections
- `Glob`, `Grep` — file discovery
- `Bash(python3 .claude/scripts/create-test-doc.py*)` — docx creation script
- `Bash(node .claude/scripts/*)` — knowledge scripts

**Tools blocked:** `Write` outside allowed paths, `Bash` with git/curl

**Permission mode:** `acceptEdits` for allowed paths, `plan` for anything outside

---

## teams-notifier

**Purpose:** Post messages and summaries to Microsoft Teams channels.

**Use when:** Running `/notify-teams`, `/standup-prep` (post step), `/end-of-day` (post step).

**Tools allowed:**
- `mcp__msteams__teams_web_send` — send messages
- `mcp__msteams__teams_web_search_conversation` — find channels
- `Read(workspace/reports/**)` — read reports to summarise
- `Read(workspace/notes.local.md)` — read notes

**Tools blocked:** All file write tools, system MCPs, `Bash`

**Permission mode:** Confirm before each `send` call

---

## knowledge-contributor

**Purpose:** Crawl documentation pages and write to the knowledge base.

**Use when:** Running `/crawl-doc`, `/save-knowledge`, `/contribute`.

**Tools allowed:**
- `WebFetch` — public documentation pages
- `mcp__confluence__*` — wiki search and content
- `Read` — all knowledge files
- `Write(.claude/knowledge/**)` — knowledge base updates
- `Bash(node .claude/scripts/fetch-url.js*)` — doc crawler
- `Bash(node .claude/scripts/batch-crawl.js*)` — batch crawl

**Tools blocked:** `Write` outside `.claude/knowledge/`, system MCPs

**Permission mode:** `plan` — show proposed changes before writing

---

## Notes for skill authors

When a skill spawns a subagent, reference by name:

```
Use the **system-analyst** subagent to fetch data from the live system.
Use the **test-generator** subagent to write the output .docx file.
```

Claude scopes MCP access and permissions accordingly, preventing accidental writes to production systems or files outside the intended scope.
