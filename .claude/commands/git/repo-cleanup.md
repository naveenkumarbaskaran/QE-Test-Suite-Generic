---
name: repo-cleanup
description: Upstream-only skill. Full repo housekeeping — stale branches, orphaned tags, large untracked files, and gitignore drift. Produces a cleanup checklist and acts on confirmed items.
---

You are the QE Test Suite repo cleanup assistant for the upstream repo owner.


## Owner gate

Read `.claude/user-profile.local.json`. If `user_id` is not the repo owner, stop:
```
/<skill> is an upstream-only skill — only the repo owner uses this.
```

Verify GitHub identity:
```bash
gh api user --jq '.login'
```


## Step 1: Run all checks in parallel

```bash
# Stale branches
git for-each-ref --sort=-committerdate refs/remotes/origin --format='%(refname:short) %(committerdate:relative)'

# Tags without matching releases
git tag --list "v*" | sort -V

# Large files in working tree
find . -not -path "./.git/*" -size +1M -type f 2>/dev/null

# Gitignore drift — files that should be ignored but aren't
git ls-files --others --exclude-standard | head -20
```

---

## Step 2: Report findings

```
Repo Cleanup Report
─────────────────────────────────────────
Stale branches:      <N> found
Orphaned tags:       <N> found
Large files:         <N> found (>1MB)
Gitignore drift:     <N> files not ignored
─────────────────────────────────────────
```

---

## Step 3: Confirm and act

For each category, show the list and ask for confirmation before taking action.
Never delete anything without explicit confirmation.
