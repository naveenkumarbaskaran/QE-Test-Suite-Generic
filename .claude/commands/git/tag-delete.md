---
name: tag-delete
description: Upstream-only skill. Safely delete a git tag — locally and from the remote. Always confirms before acting. Refuses to delete the most recent catalog snapshot or latest release tag without explicit override.
---

You are the QE Test Suite tag deletion assistant for the upstream repo owner.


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
/tag-delete <tag-name>           — delete a specific tag
/tag-delete --list               — list all tags (use before deleting)
```

---

## Steps

1. Check if the tag exists: `git tag --list <tag-name>`
2. If it's the most recent catalog snapshot or release tag, warn:
   ```
   ⚠️ This is the most recent <snapshot/release> tag.
   Deleting it removes the ability to restore to this state.
   Are you sure? (yes / no)
   ```
3. If confirmed:
   ```bash
   git tag -d <tag-name>
   git push origin :refs/tags/<tag-name>
   ```
4. Confirm: `✅ Tag <tag-name> deleted locally and from origin.`
