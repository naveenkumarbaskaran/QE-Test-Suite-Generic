# Contributing to QE Test Suite

## Repo Owner

**Naveen Kumar Baskaran** — your-email@example.com

All PRs targeting `main` must be reviewed and merged by the repo owner.

---

## Owner-Only Paths

The following paths are maintained by the repo owner. Contributors should not raise PRs touching these directly — use the `/contribute` skill to submit changes via the wizard:

| Path | Reason |
|------|--------|
| `.claude/commands/` | Skill definitions — changes affect all users |
| `.claude/knowledge/` | Shared domain knowledge — must stay in sync |
| `agents/` | Agentic OS Python package |
| `.claude/scripts/` | Automation scripts |
| `ui/` | FastAPI web UI |
| `CLAUDE.md` | Claude behaviour instructions |
| `CONTRIBUTING.md` | This file |
| `README.md` | Main repo documentation |
| `ARCHITECTURE.md` | Technical architecture |

**Contributors can always update:** `shared-catalog.md`, `domain.md`, `test-data.md`, `team-memory.md` via `/contribute`.

---

## Branch Strategy

| Branch | Purpose | Who pushes |
|--------|---------|------------|
| `main` | Stable, protected | PRs only — no direct push |
| `catalog/<team>/<YYYY-MM-DD>` | Catalog contributions | Created by `/contribute --type catalog` |
| `knowledge/<username>/<topic>` | Knowledge contributions | Created by `/contribute --type finding\|domain\|testdata\|template` |
| `feature/<topic>` | New features / skills | Fork contributors |
| `fix/<topic>` | Bug fixes | Fork contributors |

---

## How to Contribute

The `/contribute` skill is the **single entry point** for knowledge contributions. It handles the branch, commit, and PR automatically.

| Contribution type | File changed | Command |
|-------------------|-------------|---------|
| Test catalog entries | `shared-catalog.md` | `/contribute --type catalog` |
| Cross-team finding | `team-memory.md` | `/contribute --type finding` |
| Domain correction | `domain.md` | `/contribute --type domain` |
| Test data correction | `test-data.md` | `/contribute --type testdata` |
| Template improvement | `test-template.md` | `/contribute --type template` |

### Sync before contributing

```bash
/sync-upstream
```

### Manual PR workflow

```bash
git checkout main
git checkout -b knowledge/<your-username>/<short-description>
git add <allowed knowledge files only>
git commit -m "knowledge(<scope>): describe what changed and why"
git push -u origin knowledge/<your-username>/<short-description>
# Open a PR targeting main
```

### PR guidelines

- One logical change per PR
- Short title: what changed and why
- Never include `workspace/` or `*.local.*` files

---

## Adding a New Skill

1. Create a file in `.claude/commands/<category>/<skill-name>.md`
2. Add the required frontmatter:

```yaml
---
name: skill-name
description: one-line description shown in /help

platforms: [macos, linux]       # optional
requires_tools: [web_search]    # optional — hide if MCP unavailable
---
```

3. Write the skill body — describe what Claude should do when the skill runs
4. Add the skill to the skills index: `node .claude/scripts/build-skills-index.js`
5. Raise a PR

---

## Adding a New Subagent

Edit `AGENTS.md` to define the subagent name, tools allowed, tools blocked, and permission mode. Reference by name in skill files.

---

## What NOT to Commit

| Path | Reason |
|------|--------|
| `workspace/` | Per-user generated tests, reports, results |
| `.claude/user-profile.local.json` | Personal profile |
| `.claude/user-memory.local.md` | Personal notes |
| `.claude/team-roster.local.json` | Team member details |
| `.mcp.json` | Personal MCP paths and tokens |
| `.claude/scripts/node_modules/` | Installed Node deps |
| `ui/.venv/` | Python virtual env |
| `workspace/.agent_memory.db` | Per-user memory |
| `workspace/.audit.log` | Local audit trail |

---

## Updating the Docs Cache

After a new release of your application under test:

```bash
# Crawl a single documentation page
/crawl-doc <url>

# Rebuild the full knowledge base
cd .claude/scripts
node build-knowledge.js --topic all

# Batch crawl from a URL list
node batch-crawl.js --file urls.txt --out results.json
```

Commit the updated `.claude/knowledge/` files and raise a PR.

---

## Resolving Merge Conflicts

```bash
git fetch upstream main
git rebase upstream/main
# Resolve any <<<<<<< markers
git add <resolved-file>
git rebase --continue
git push --force-with-lease origin <your-branch>
```
