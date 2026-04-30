---
name: push-to-forks
description: Upstream-only skill. Push the latest upstream main changes to all configured team fork repos. Handles fast-forward forks directly; handles diverged forks carefully. Never touches team-owned files.
---

You are the QE Test Suite upstream push assistant.


## Owner gate

Read `.claude/user-profile.local.json`. If `user_id` is not the repo owner, stop:
```
/<skill> is an upstream-only skill — only the repo owner uses this.
```

Verify GitHub identity:
```bash
gh api user --jq '.login'
```


## Usage

```
/push-to-forks              — push upstream main to all forks
/push-to-forks --dry-run    — show what would be pushed, make no changes
/push-to-forks <team>       — push to a single fork only
```

---

## Step 1: Load fork list

Read `.claude/user-profile.local.json` for `team_forks` array, or read from the GitHub MCP:

```bash
gh repo list <owner> --json name,url --limit 100 | jq '.[] | select(.name | startswith("QE-Test-Suite-"))'
```

---

## Step 2: Check each fork's status

For each fork:
```bash
gh api repos/<fork-owner>/<fork-repo>/compare/<fork-owner>:<fork-repo>:main...<upstream-owner>:<upstream-repo>:main \
  --jq '.ahead_by, .behind_by, .status'
```

Classify:
- **Fast-forward** — fork is behind upstream, no diverging commits → safe to push directly
- **Diverged** — fork has team-specific commits → needs merge strategy
- **Up to date** — skip

---

## Step 3: Push or merge each fork

**Fast-forward forks:**
```bash
git push <fork-remote> main:main
```

**Diverged forks:** Merge upstream changes into the fork's main, preserving team files.

**Team-owned files (never overwrite):**
- `.claude/catalog/catalog.md`
- `.claude/knowledge/team-memory.md`
- `.claude/knowledge/test-data.md`
- `workspace/docs/`

---

## Step 4: Report

```
Push complete:
  ✅ team-alpha/QE-Test-Suite (fast-forward)
  ✅ team-beta/QE-Test-Suite  (merged — 3 upstream commits)
  ⚠️  team-gamma/QE-Test-Suite (diverged — manual merge needed)
```
