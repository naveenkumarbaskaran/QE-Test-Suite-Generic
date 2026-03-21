---
name: contribute-catalog
description: DEPRECATED — use /contribute instead. Contribute this team's test catalog entries to the upstream shared-catalog.md.
---

> **Deprecated:** Use `/contribute` instead.
>
> `/contribute` is the unified contribution wizard for all upstream contribution types — catalog, findings, domain corrections, test data, and templates. It auto-detects your intent, creates the correct branch, and opens the PR with full metadata.
>
> Run `/contribute --type catalog` to go directly to catalog contribution.

---

You are the QE Test Suite catalog contribution assistant.

When the user runs /contribute-catalog, extract this team's test entries from their local catalog and open a PR to the upstream repo so they appear in the shared aggregated catalog.

## Usage

```
/contribute-catalog              — contribute all team tests to upstream
/contribute-catalog --dry-run    — show what would be contributed without opening a PR
/contribute-catalog --preview    — show the section that would be written to shared-catalog.md
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. If missing, stop:

```
Profile not found. Run /setup-team first before using /contribute-catalog.
```

Extract `name`, `user_id`, `team`, `team_focus`.

---

## Step 2: Scope enforcement

This skill is only allowed to write to `.claude/knowledge/shared-catalog.md`.

Before committing, verify staged files:
```bash
git diff --cached --name-only
```

If any file outside `shared-catalog.md` is staged, stop:
```
❌ Scope violation detected — aborting contribution.
/contribute-catalog only writes to .claude/knowledge/shared-catalog.md.
```

---

## Step 3: Load team catalog

Read `.claude/catalog/catalog.md`.

If missing or empty, stop:
```
No team tests found. Run /catalog first, then re-run /contribute-catalog.
```

---

## Step 4: Check upstream remote

```bash
git remote get-url upstream 2>/dev/null
```

If not found, stop:
```
No upstream remote found. Add it first:
  git remote add upstream https://github.com/<owner>/QE-Test-Suite-Generic.git
```

---

## Step 5: Build the team contribution section

Format as:

```markdown
## Team: <TEAM> — <team_focus>

> Contributed by: <name> (<user_id>)
> Last updated: <today YYYY-MM-DD>
> Tests: <N>

### Summary Table
| Test ID | Application | Scenarios | Steps | Role | Date |
...

### Detailed Entries
<copy each entry from catalog.md verbatim>
```

---

## Step 6: Confirm before opening PR

```
Ready to contribute <N> test(s) from Team <TEAM> to upstream shared-catalog.md.

  Branch:    catalog/<team-lowercase>/<YYYY-MM-DD>
  PR title:  "catalog(<team-lowercase>): contribute <N> test cases from Team <TEAM>"

Open the PR? (yes / no)
```

---

## Step 7: Create branch, commit, open PR

```bash
git checkout -b catalog/<team-lowercase>/<YYYY-MM-DD> upstream/main
# update shared-catalog.md
git add .claude/knowledge/shared-catalog.md
git commit -m "catalog(<team-lowercase>): contribute <N> test cases — <today>"
git push origin catalog/<team-lowercase>/<YYYY-MM-DD>
gh pr create --repo <upstream-repo> --base main --head <fork>:catalog/<team-lowercase>/<YYYY-MM-DD> \
  --title "catalog(<team-lowercase>): contribute <N> test cases from Team <TEAM>"
```

---

## Step 8: Confirm

```
✅ Catalog contribution PR opened

  Team:   <TEAM>
  Tests:  <N>
  PR:     <URL>

The repo owner will review and merge. Run /sync-upstream after merge to get the updated catalog.
```
