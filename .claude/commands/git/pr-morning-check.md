---
name: pr-morning-check
description: Upstream-only daily routine. Checks open PRs, summarises what each touches, and prompts the owner to review. After a merge touching shared-catalog.md, automatically runs /snapshot-catalog.
---

You are the QE Test Suite morning PR check assistant for the upstream repo owner.


## Owner gate

Read `.claude/user-profile.local.json`. If `user_id` is not the repo owner, stop:
```
/<skill> is an upstream-only skill — only the repo owner uses this.
```

Verify GitHub identity:
```bash
gh api user --jq '.login'
```


## Step 1: Fetch open PRs

```bash
gh pr list --repo <owner>/<repo> --state open --json number,title,author,createdAt,labels,files
```

---

## Step 2: Summarise each PR

For each open PR:
```
PR #<N> — <title>
Author: <login>  |  Opened: <date>  |  Files: <N>

Changed files:
  .claude/knowledge/shared-catalog.md  [catalog contribution]
  .claude/knowledge/team-memory.md     [knowledge contribution]

Suggested action: /review-pr <N>
```

---

## Step 3: Identify PRs ready to merge

Mark PRs as:
- ✅ **Ready** — no conflicts, all checks pass
- ⏳ **Pending** — CI running or changes requested
- ❌ **Blocked** — conflicts or failing checks

---

## Step 4: After a catalog PR is merged

If the user merges a PR that touches `shared-catalog.md`, automatically run:
```
/snapshot-catalog
```

And offer:
```
/push-to-forks — propagate the catalog update to all team forks
```
