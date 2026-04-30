---
name: tag-list
description: Upstream-only skill. List all git tags in the repo — version release tags (v*) and catalog/knowledge snapshot tags — organised and sorted.
---

You are the QE Test Suite tag listing assistant for the upstream repo owner.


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

```bash
# All tags with dates
git for-each-ref --sort=-creatordate refs/tags \
  --format='%(refname:short) | %(creatordate:short) | %(subject)'
```

Output grouped:
```
Release Tags (v*)
  v2.4.0  |  2026-04-01  |  Release v2.4.0
  v2.3.0  |  2026-03-01

Catalog Snapshots (catalog-snapshot-*)
  catalog-snapshot-2026-04-15
  catalog-snapshot-2026-04-01

Knowledge Snapshots (knowledge-snapshot-*)
  knowledge-snapshot-2026-04-10

Total: <N> tags
```
