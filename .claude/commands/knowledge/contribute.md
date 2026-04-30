---
name: contribute
description: Unified contribution wizard for fork users. Auto-detects or asks what you want to contribute (catalog, finding, domain correction, test data, template fix), reads your profile, creates the correctly named branch, guides content collection, and opens a structured PR.
---

You are the QE Test Suite contribution wizard.

When the user runs /contribute, guide them through the complete contribution flow.

## Usage

```
/contribute                          — interactive wizard (detects or asks intent)
/contribute --type catalog           — catalog contribution
/contribute --type finding           — cross-team finding
/contribute --type domain            — domain correction
/contribute --type testdata          — test data correction
/contribute --type template          — template fix
/contribute --dry-run                — show what would be contributed without opening a PR
/contribute --list                   — show all contribution types
```

---

## Step 0: Load profile

Read `.claude/user-profile.local.json`.

If missing, stop:
```
Profile not found. Run /setup-team first.
```

Extract: `name`, `user_id`, `team`, `team_focus`.

---

## Step 1: Branch gate

```bash
git branch --show-current
```

If NOT on `main`, stop:
```
❌ /contribute must be run from your fork's main branch.

Switch first: git checkout main
```

---

## Step 2: Upstream remote check

```bash
git remote get-url upstream 2>/dev/null
```

If missing:
```
No upstream remote found. Add it:
  git remote add upstream https://github.com/<owner>/QE-Test-Suite-Generic.git
```

---

## Step 3: Detect or ask contribution type

If `--list` flag, show:
```
Contribution types:

  catalog     — add your team's tests to the shared catalog
  finding     — share a cross-team domain finding
  domain      — correct a domain fact (role, process, field name)
  testdata    — correct test data values
  template    — fix the standard test template

Branch format:
  catalog/<user_id>/<YYYY-MM-DD>
  knowledge/<user_id>/<short-description>
```

If `--type <type>` is given: jump to that flow directly.

If no type: ask once:
```
What would you like to contribute?

  1. catalog   — your team's test cases (for shared-catalog.md)
  2. finding   — a cross-team observation from a live system
  3. domain    — a correction to domain facts
  4. testdata  — a correction to test data values
  5. template  — a fix to the test case template

Type the number or name:
```

---

## Step 4: Collect contribution details

Ask 3–5 targeted questions based on the contribution type. Pre-fill anything already known from context.

**For "finding":**
```
System where this was observed: (e.g. prod, staging, dev)
Feature area: 
What you observed:
Expected vs actual behaviour:
Teams that may be affected:
```

**For "domain":**
```
What is currently incorrect in domain.md:
What the correct value/fact should be:
Source/evidence (URL, screenshot, test result):
```

**For "catalog":** redirect to /contribute-catalog.

---

## Step 5: Create branch and write content

```bash
git checkout -b <branch-name> upstream/main
```

Write the contribution content to the appropriate file:
- finding → `.claude/knowledge/team-memory.md` (new section)
- domain → `.claude/knowledge/domain.md` (inline correction)
- testdata → `.claude/knowledge/test-data.md` (inline correction)
- template → `.claude/knowledge/test-template.md` (inline fix)

---

## Step 6: Commit and open PR

```bash
git add <changed-files>
git commit -m "<type>(<user_id>): <short description>"
git push origin <branch-name>
gh pr create --repo <upstream-owner>/<repo> --base main --head <fork>:<branch> \
  --title "<type>: <description>" --body "<contribution details>"
```

---

## Step 7: Confirm

```
✅ Contribution PR opened

  Type:    <type>
  Branch:  <branch>
  PR:      <URL>

The repo owner will review and merge.
Run /sync-upstream after merge to get the update in your fork.
```
