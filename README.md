# QE Test Suite

**AI-powered quality engineering test suite built on [Claude Code](https://claude.ai/code).**

Generate, review, catalog, and run tests for any web application — grounded in your own live documentation and system knowledge.

Includes **Quinn**, a plain-English QE companion powered by a ReACT reasoning engine with persistent memory, MCP integrations, and a FastAPI web UI you can talk to directly.

---

> **Disclaimer**
>
> This suite is AI-assisted — outputs are suggestions, not guarantees.
>
> - **Skills may not always work as expected.** Generated test cases, coverage reports, and audit results depend on the quality of your catalog and knowledge base. Always review outputs before using them in a real test cycle.
> - **Generated test cases require human review.** Do not treat AI-generated `.docx` files as final documentation without a QE engineer reviewing them.
> - **Live system queries depend on your MCP configuration.** Skills that connect to a live system (`/system-query`, `/validate-test-data`) require working MCP connectivity.

---

## Quinn — Your QE Companion

Beyond slash commands, the suite includes a full **agentic OS** — talk to it in plain English.

> "Check coverage gaps and generate tests for the top 3 missing scenarios"
>
> → Quinn automatically runs a coverage check, finds the gaps, then generates test suggestions — without you needing to know which commands to use.

Quinn also **remembers preferences and observations** across sessions.

---

## Features

| Category | What it does |
|----------|-------------|
| **Generate** | Scaffold `.docx` test cases, Bruno API collections, E2E flows, test matrices |
| **Review** | Review test cases for completeness, role correctness, and edge cases |
| **Catalog** | Maintain a shared test catalog, track coverage gaps, export to Excel |
| **Test Ops** | Log results, raise defects, assign tests, standup prep, end-of-day summary |
| **Analysis** | Pre-release audit, smoke test selection, coverage by role/app, trend analysis |
| **Knowledge** | Crawl docs, save domain knowledge, search wiki/confluence |
| **Automation** | Scheduled routines, cron jobs, CI/CD GitHub Actions workflows |
| **Web UI** | FastAPI dashboard for catalog, coverage, results, agent chat, MCP health |

---

## Quick Start

```bash
# 1. Clone
git clone https://github.com/your-username/qe-test-suite.git
cd qe-test-suite

# 2. Install Node deps (used by scripts and hooks)
cd .claude/scripts && npm install && cd ../..

# 3. Set up MCP connections (optional — needed for live system integrations)
cp .mcp.json.template .mcp.json
# Edit .mcp.json with your tokens and paths

# 4. Open in Claude Code
claude .

# 5. Run first-time setup
/initialize
```

That's it. Claude Code reads `CLAUDE.md` on start and Quinn is ready.

---

## Skills (Slash Commands)

65+ skills organized into categories. A few highlights:

```
/generate-test          Generate a full .docx test case
/review-test            Review an existing test case for gaps
/coverage-gap           Find untested scenarios in the catalog
/log-result             Log a test execution result
/raise-defect           Generate a structured defect report
/smoke-test             Select critical P1 tests for a release
/pre-release-audit      Flag affected tests before a release
/standup-prep           Morning QE briefing
/end-of-day             EOD summary and next-day notes
/run-bruno              Run a Bruno API collection interactively
/my-routines            Schedule recurring daily/weekly tasks
/cron-jobs              Precise clock-based scheduling
/whats-next             Opinionated "what to work on now"
/quality-status         Live quality metrics for your team
/health                 Check MCP server auth health
/contribute             Raise a contribution PR upstream
```

Full list: `.claude/commands/` or run `/ask what skills are available`

---

## Architecture

```
Claude Code CLI  ──────────────────────────────────────────────────────────┐
  │                                                                         │
  ├── .claude/commands/   65+ skills (slash commands, Markdown prompts)     │
  ├── .claude/knowledge/  Domain knowledge, test template, catalog          │
  ├── .claude/scripts/    Node.js automation (session, cron, health, nudge) │
  └── CLAUDE.md           Behaviour instructions + companion personality    │
                                                                             │
FastAPI UI  (ui/)  ────────────────────────────────────────────────────────┤
  │                                                                         │
  └── agents/                                                               │
        ├── core/          ReACT reasoning engine (LangGraph)               │
        ├── mcp_gateway/   MCP server registry + circuit breaker            │
        ├── memory/        Persistent SQLite memory (observations, prefs)   │
        ├── security/      Prompt injection guard, path sanitizer, SQL guard│
        ├── skills/        Skill registry (maps NL → slash commands)        │
        └── tools/         Analytics tools, skill execution tools           │
                                                                             │
MCP Servers (.mcp.json)  ─────────────────────────────────────────────────┘
  GitHub · Jira · Confluence · REST API · (your systems here)
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| AI / LLM | [Anthropic Claude](https://claude.ai) via Claude Code CLI |
| Agent framework | [LangGraph](https://langchain-ai.github.io/langgraph/) (ReACT) |
| Web UI | [FastAPI](https://fastapi.tiangolo.com/) + Jinja2 + PicoCSS |
| API testing | [Bruno](https://www.usebruno.com/) |
| Scripts | Node.js 20 |
| Memory | SQLite (aiosqlite) |
| CI/CD | GitHub Actions |

---

## Project Structure

```
.claude/
  commands/         All skills (slash commands)
  knowledge/        Domain knowledge + test catalog
  scripts/          Automation scripts (Node.js)
  settings.json     Hook configuration (SessionStart, PostToolUse, PreCompact)

agents/             ReACT agentic OS (Python)
ui/                 FastAPI web dashboard
workspace/          Per-user: reports, generated tests, Bruno collections
  reports/          Daily routine outputs
  generated-tests/  .docx test cases
  bruno-collections/ Bruno API test collections
  test-results/     Logged test run JSON

.github/workflows/  CI/CD: Bruno tests, smoke test, pre-release audit
CLAUDE.md           Claude Code instructions + companion behaviour
```

---

## Key Files

| File | Purpose |
|------|---------|
| `CLAUDE.md` | Claude Code behaviour, greeting flow, companion personality |
| `CONTRIBUTING.md` | How to contribute — branching, PR process, knowledge updates |
| `COMPANION-GUIDE.md` | How to use Quinn in plain English |
| `AGENTS.md` | Subagent definitions and scoped permissions |
| `SECURITY.md` | Threat model and security controls |
| `.mcp.json.template` | MCP server config template |
| `.claude/settings.json` | Hook definitions (session lifecycle automation) |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

---

## License

MIT — see [LICENSE](LICENSE).
