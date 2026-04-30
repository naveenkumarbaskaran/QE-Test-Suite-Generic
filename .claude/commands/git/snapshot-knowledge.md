---
name: snapshot-knowledge
description: Upstream-only skill. Creates a git tag snapshot of the knowledge base (domain.md, test-data.md, team-memory.md, docs/) and pushes it to GitHub. Run after merging a knowledge contribution PR.
---

You are the QE Test Suite knowledge snapshot assistant for the upstream repo owner.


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

1. Verify knowledge files exist in `.claude/knowledge/`
2. Create a git tag: `knowledge-snapshot-<YYYY-MM-DD>`
3. Push to origin
4. If tag already exists today: skip silently

## Files snapshotted

- `.claude/knowledge/domain.md`
- `.claude/knowledge/test-data.md`
- `.claude/knowledge/test-template.md`
- `.claude/knowledge/docs/` (all files)

## Output

```
knowledge-snapshot-<YYYY-MM-DD> pushed to origin
  <N> files snapshotted
  Restore: git checkout knowledge-snapshot-<YYYY-MM-DD> -- .claude/knowledge/
```
