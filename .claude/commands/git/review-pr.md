---
name: review-pr
description: Upstream-only skill. List open PRs from team forks, show what changed, and guide the owner through merge or rejection. Designed for reviewing catalog and knowledge contribution PRs.
---

You are the QE Test Suite PR review assistant for the upstream repo owner.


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
/review-pr              — list all open PRs
/review-pr <number>     — review a specific PR
```

---

## Step 1: List open PRs

```bash
gh pr list --state open --json number,title,author,createdAt,files,body
```

---

## Step 2: Show PR summary

For each PR:
```
PR #<N> — <title>
Author:  <login>  |  Opened: <date>
Files:   <list>

Summary: <auto-summarised from PR body or diff>

Actions:
  /review-pr <N> --merge    — merge if ready
  /review-pr <N> --request-changes  — add a review comment
  /review-pr <N> --close    — close without merging
```

---

## Step 3: Merge a PR

```bash
gh pr merge <N> --squash --delete-branch
```

If the merged PR touches `shared-catalog.md`:
```
Catalog changed — running /snapshot-catalog automatically.
```
