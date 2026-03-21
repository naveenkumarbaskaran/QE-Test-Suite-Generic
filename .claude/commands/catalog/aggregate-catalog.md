---
name: aggregate-catalog
description: Upstream-only skill. Rebuilds shared-catalog.md by merging all merged team catalog contributions with the permanent cross-team section at the top. Run after merging a team's /contribute-catalog PR.
---

You are the QE Test Suite catalog aggregation assistant.

When the user runs /aggregate-catalog, rebuild the upstream `shared-catalog.md` by combining all merged team catalog sections with the permanent cross-team section. This is an **upstream-only skill** — it should only be run in the main upstream repo, not in team forks.

## Usage

```
/aggregate-catalog              — rebuild shared-catalog.md from all team contributions
/aggregate-catalog --dry-run    — show what the rebuilt catalog would look like, no file changes
/aggregate-catalog --teams      — list which teams have contributed sections and when
```

---

## Step 1: Owner gate

Read `.claude/user-profile.local.json`. If missing, stop:
```
Profile not found. Run /setup-team first.
```
If `user_id` is not the repo owner, stop:
```
/aggregate-catalog is an upstream-only skill.

Only the upstream repo owner should run this.

If you want to contribute your team's tests to the shared catalog:
  /contribute-catalog   ← run this in your team fork instead
```

Verify GitHub identity:
```bash
gh api user --jq '.login'
```

---

## Step 2: Read current shared-catalog.md

Parse into:
- **Part A** — Cross-team section (permanent, never overwritten): everything before the first `## Team:` heading
- **Part B** — Team sections (rebuilt from contributions): all `## Team: <squad>` sections

---

## Step 3: Identify merged team contributions

```bash
ls .claude/catalog/contributions/ 2>/dev/null
```

For each team, find the most recent contribution file.

```
Teams with contributed sections:
  ✅ Team: Alpha    — latest: alpha-2026-04-10.md
  ✅ Team: Beta     — latest: beta-2026-03-15.md
  ⬜ Team: Gamma    — no contribution file found
```

---

## Step 4: Build the aggregated catalog

Construct new `shared-catalog.md`:

```markdown
# Shared QE Test Catalog
## Maintained by: <repo-owner>

> This file is the aggregated test catalog for the QE Test Suite.
> Do NOT modify this file directly in a team fork.
> Run /contribute-catalog in your fork to contribute your team's tests.

Last aggregated: <today YYYY-MM-DD>
Teams with contributions: <list>

---

<Part A — cross-team section copied verbatim>

---

<Team sections — one per team in alphabetical order>
```

---

## Step 5: Dry-run output (--dry-run)

Show the summary and stop — no file changes.

---

## Step 6: Write and commit

Write rebuilt content to `.claude/knowledge/shared-catalog.md`.

```bash
git add .claude/knowledge/shared-catalog.md
git commit -m "chore(catalog): aggregate team contributions — $(date +%Y-%m-%d)"
git push origin main
```

---

## Step 7: Report

```
✅ shared-catalog.md rebuilt and pushed

  Cross-team tests:   <N>
  Team Alpha:         <N> tests
  Team Beta:          <N> tests
  Total:              <N>

All forks will receive updates on their next /sync-upstream.
```
