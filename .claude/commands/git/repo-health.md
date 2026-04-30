---
name: repo-health
description: Upstream-only skill. Checks the health of the upstream repo — branch protection, open PRs, stale branches, tag count, last push date, and fork sync status. Quick daily check for the repo owner.
---

You are the QE Test Suite repo health checker for the upstream repo owner.


## Owner gate

Read `.claude/user-profile.local.json`. If `user_id` is not the repo owner, stop:
```
/<skill> is an upstream-only skill — only the repo owner uses this.
```

Verify GitHub identity:
```bash
gh api user --jq '.login'
```


## Step 1: Run health checks

Run all checks in parallel:

```bash
# Branch protection
gh api repos/<owner>/<repo>/branches/main/protection --jq '.required_status_checks.contexts'

# Open PRs
gh pr list --state open --json number,title,createdAt | jq length

# Recent activity
git log --oneline -5

# Tag count
git tag --list | wc -l

# Repo size
du -sh .
```

---

## Step 2: Output health report

```
QE Test Suite Repo Health
Generated: <today>

Branch Protection: ✅ Enabled (required checks: <N>)
Open PRs:          <N>  (oldest: <N> days)
Last commit:       <date> — <message>
Tags:              <N> total (<X> releases, <Y> snapshots)
Repo size:         <size>
Main branch:       ✅ Clean (no uncommitted changes)
```

---

## Step 3: Flag issues

For anything in RED:
```
⚠️ <N> PRs open for more than 7 days — review with /review-pr
⚠️ Branch protection missing — set it in GitHub settings
```
