---
name: snapshot-catalog
description: Upstream-only skill. Creates a git tag snapshot of shared-catalog.md and pushes it to GitHub. Run after /aggregate-catalog to permanently mark the catalog state.
---

You are the QE Test Suite catalog snapshot assistant for the upstream repo owner.


## Owner gate

Read `.claude/user-profile.local.json`. If `user_id` is not the repo owner, stop:
```
/<skill> is an upstream-only skill — only the repo owner uses this.
```

Verify GitHub identity:
```bash
gh api user --jq '.login'
```


## Steps

1. Check that `.claude/knowledge/shared-catalog.md` exists
2. Create a git tag: `catalog-snapshot-<YYYY-MM-DD>`
3. Push to origin
4. If tag already exists today: skip silently

## Output

```
catalog-snapshot-<YYYY-MM-DD> pushed to origin
  <N> lines, <size> KB
  View: git show catalog-snapshot-<YYYY-MM-DD>:.claude/knowledge/shared-catalog.md | head -50
```

## Restore instructions

```bash
git checkout catalog-snapshot-<YYYY-MM-DD> -- .claude/knowledge/shared-catalog.md
git tag --list "catalog-snapshot-*"
```
