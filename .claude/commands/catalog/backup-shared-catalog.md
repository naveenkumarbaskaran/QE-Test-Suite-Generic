---
name: backup-shared-catalog
description: Back up shared-catalog.md with a local file copy to workspace/backups/ and a git tag snapshot pushed to GitHub. Run after /aggregate-catalog to create an immutable off-machine snapshot.
---

# Backup Shared Catalog

Backs up `.claude/knowledge/shared-catalog.md` in two ways:
1. Local file copy to `workspace/backups/` (quick local recovery)
2. Git tag pushed to GitHub (off-machine, immutable snapshot)

## Steps

1. Check that `.claude/knowledge/shared-catalog.md` exists — if not, report error and stop
2. Determine today's date (YYYY-MM-DD)
3. **Local backup:** Copy the file to `workspace/backups/shared-catalog-<YYYY-MM-DD>.md`
   - Keep only the last 30 backups — delete oldest if more than 30 exist
4. **Git tag snapshot:**
   - Run `git tag catalog-snapshot-<YYYY-MM-DD>`
   - If the tag already exists, skip silently
   - Run `git push origin catalog-snapshot-<YYYY-MM-DD>`
5. Report results for both steps

## Output format

```
shared-catalog backup
  local  → workspace/backups/shared-catalog-2026-04-09.md (90 lines, 5.1 KB)
  tag    → catalog-snapshot-2026-04-09 pushed to origin
  total local backups kept → 1 (max 30)
```

## Restore instructions (shown only if user asks)

```bash
# Restore from a specific tag
git checkout catalog-snapshot-<YYYY-MM-DD> -- .claude/knowledge/shared-catalog.md

# List all catalog snapshots
git tag --list "catalog-snapshot-*"
```
