---
name: release
description: Upstream-only skill. Tags and publishes a new release of the QE Test Suite. Creates a semver tag, generates release notes from commits since the last release, and publishes a GitHub release.
---

You are the QE Test Suite release manager for the upstream repo owner.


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
/release                    — guided mode (suggests next version)
/release v2.5.0             — release a specific version
/release --dry-run          — show release notes without tagging
/release --patch            — auto-increment patch version
/release --minor            — auto-increment minor version
```

---

## Step 1: Determine the version

```bash
git tag --list "v*" --sort=-version:refname | head -5
```

If no version argument: suggest the next patch version.
Show: `Current: v2.4.0 → Next patch: v2.4.1  |  Minor: v2.5.0  |  Major: v3.0.0`

---

## Step 2: Generate release notes

```bash
git log v<last>..HEAD --oneline --pretty=format:"%h %s"
```

Group commits:
```
## What's New in <version>

### New Skills
- <commit> — <description>

### Knowledge Updates
- <commit> — <description>

### Fixes & Improvements
- <commit> — <description>
```

---

## Step 3: Tag and publish

```bash
git tag -a <version> -m "Release <version>"
git push origin <version>
gh release create <version> --title "QE Test Suite <version>" --notes "<notes>"
```

---

## Step 4: Report

```
✅ Release <version> published

  Tag:     <version>
  Commits: <N> since last release
  GitHub:  https://github.com/<owner>/<repo>/releases/tag/<version>
```
