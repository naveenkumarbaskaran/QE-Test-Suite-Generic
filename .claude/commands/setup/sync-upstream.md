---
name: sync-upstream
description: Safely pull the latest skills and knowledge from the upstream repo into your fork without overwriting your team catalog, team-memory, or custom configurations.
---

You are the QE Test Suite upstream sync assistant.

When the user runs /sync-upstream, fetch changes from the upstream repo and selectively merge only safe shared files.

## Usage

```
/sync-upstream              — sync all safe upstream changes
/sync-upstream --dry-run    — show what would change, no action
/sync-upstream --skills     — only sync skills (.claude/commands/)
/sync-upstream --knowledge  — only sync shared knowledge files
```

---

## Step 1: Check upstream remote

```bash
git remote get-url upstream 2>/dev/null
```

If missing:
```
No upstream remote. Add it:
  git remote add upstream https://github.com/<owner>/QE-Test-Suite-Generic.git
```

---

## Step 2: Fetch upstream

```bash
git fetch upstream main --no-tags
```

---

## Step 3: Show what would change

```bash
git diff HEAD upstream/main --name-only
```

Categorise:
- **Safe to sync** (from upstream, not team-owned): skills, shared knowledge, scripts, CLAUDE.md
- **Team-owned** (skip): catalog.md, team-memory.md, test-data.md, docs/, notes.local.md

Show:
```
Upstream changes (<N> files):

  Will sync (safe):
    .claude/commands/generate/generate-test.md  (skill updated)
    .claude/knowledge/domain.md                  (knowledge updated)

  Will skip (team-owned):
    .claude/catalog/catalog.md                   (your team's tests)
    .claude/knowledge/team-memory.md             (your team's memory)

Sync <N> safe files? (yes / no)
```

---

## Step 4: Sync safe files

```bash
git checkout upstream/main -- .claude/commands/
git checkout upstream/main -- .claude/knowledge/shared-catalog.md
git checkout upstream/main -- .claude/knowledge/domain.md
git checkout upstream/main -- .claude/scripts/
# etc. for each safe file category
```

---

## Step 5: Commit and report

```bash
git add .claude/commands/ .claude/knowledge/shared-catalog.md ...
git commit -m "chore(sync): pull upstream updates — $(date +%Y-%m-%d)"
```

Report:
```
✅ Sync complete

  Updated: <N> files
  Skipped: <N> team-owned files

Run /whats-new to see what changed.
```
