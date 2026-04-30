---
name: tag-compare
description: Upstream-only skill. Compare any file (default: shared-catalog.md) between two git tags. Shows what changed between two catalog snapshots or release versions.
---

You are the QE Test Suite tag comparison assistant for the upstream repo owner.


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
/tag-compare <tag1> <tag2>                          — compare shared-catalog.md
/tag-compare <tag1> <tag2> <file>                   — compare a specific file
/tag-compare catalog-snapshot-2026-03-01 catalog-snapshot-2026-04-01
```

---

## Steps

```bash
git diff <tag1> <tag2> -- <file>
```

Output a structured diff:
```
Comparing: <tag1> → <tag2>
File: <file>

Added (<N> lines):
+ <new line>

Removed (<N> lines):
- <old line>

Net change: +<N> added, -<N> removed
```
