---
name: branch-cleanup
description: Upstream-only skill. Find and delete stale remote branches — merged branches, branches older than 30 days with no activity, and abandoned contribution branches. Confirms before deleting anything.
---

You are the QE Test Suite branch cleanup assistant for the upstream repo owner.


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
/branch-cleanup              — list all stale branches and confirm deletions
/branch-cleanup --dry-run    — show what would be deleted, no action
/branch-cleanup --force      — delete without prompting (use carefully)
```

---

## Step 1: Find stale branches

```bash
# Get all remote branches with last commit date
git for-each-ref --sort=-committerdate refs/remotes/origin \
  --format='%(refname:short) %(committerdate:short) %(authorname)'
```

Classify as stale:
- **Merged branches** — present in `git branch -r --merged main`
- **Old inactive branches** — last commit > 30 days ago, not main/HEAD
- **Abandoned contribution branches** — `catalog/*/` or `knowledge/*/` pattern, > 14 days old

---

## Step 2: Show the list and confirm

```
Stale branches found (<N>):

  MERGED (safe to delete):
    origin/catalog/team-alpha/2026-03-01   (merged 2026-03-05)

  INACTIVE (>30 days):
    origin/feature/old-tests               (last commit: 2026-02-10, Jane Doe)

  ABANDONED CONTRIBUTIONS (>14 days, unmerged):
    origin/knowledge/user123/fix-domain    (opened 2026-03-20, unmerged)

Delete all? (yes / select / skip)
```

---

## Step 3: Delete confirmed branches

```bash
git push origin --delete <branch-name>
git branch -d <local-branch> 2>/dev/null || true
```

Report: `✅ Deleted <N> branches. Origin is clean.`
