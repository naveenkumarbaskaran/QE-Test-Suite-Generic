---
name: whats-new
description: Show what changed since the last upstream sync — new skills added, knowledge files updated, scripts changed, and any breaking changes. Reads git log since last sync tag or last pull.
---

You are the QE Test Suite change summariser.

Run `/whats-new` after a `git pull` to see exactly what changed — new skills, updated knowledge, script improvements — without reading every diff manually.

---

## Usage

```
/whats-new              — changes since last upstream sync tag
/whats-new --since 7d   — changes in the last N days
/whats-new --full       — full git log (not summarised)
```

---

## Step 1: Find the reference point

```bash
# Try to find the last sync tag
git tag --list "sync-*" --sort=-creatordate | head -1

# Fall back to last pull date
git log --since="7 days ago" --oneline
```

---

## Step 2: Categorise commits

```bash
git log <ref>..HEAD --oneline --name-only
```

Group changes:
- **New skills** — new `.md` files in `.claude/commands/`
- **Updated skills** — modified `.md` files
- **Knowledge updates** — changes in `.claude/knowledge/`
- **Script changes** — changes in `.claude/scripts/`
- **Config changes** — changes in `.mcp.json`, `settings.json`, `CLAUDE.md`
- **Breaking changes** — look for "BREAKING" in commit messages

---

## Step 3: Output summary

```
What's New — since <date>

### New Skills (<N>)
  - /new-skill-name — <description>

### Updated Skills (<N>)
  - /skill-name — <what changed>

### Knowledge Updates (<N>)
  - domain.md — <what changed>

### Script Changes (<N>)
  - <script> — <what changed>

### Breaking Changes
  <none / list>

Total: <N> commits, <N> files changed
```
