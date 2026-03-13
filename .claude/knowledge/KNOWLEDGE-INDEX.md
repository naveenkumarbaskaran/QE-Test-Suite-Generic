# Knowledge Base Index

Track what's in each knowledge file, when it was last updated, and what source it came from.
Update this table whenever a file is added or refreshed.

---

## Staleness Check — Instructions for Claude

**Every time you read any knowledge file listed below, you MUST perform this check first:**

1. Read the **Last Updated** date from the table below for the file(s) you are about to use
2. Compare it to today's date (available in your context as `currentDate`)
3. If the gap is **> 30 days**, warn the user BEFORE using the knowledge:

```
⚠️  Knowledge staleness warning:
    .claude/knowledge/<file> was last updated on <date> (<N> days ago).
    Some details may have changed since then.
    Proceeding with cached data. Run /crawl-doc <url> to refresh, or reply "refresh" to do it now.
```

4. If the user replies **"refresh"**, stop the current task and run `/crawl-doc` with the relevant URL from the Source column
5. If the user says **"continue"** or ignores the warning, proceed using the cached data — do not repeat the warning
6. If **Last Updated** is `—` (unknown), treat it as stale and warn

**Stale threshold: 30 days.**

---

## Crawled Docs Cache (`docs/`)

*Content fetched from external documentation. Refresh with `/crawl-doc <url>`.*

| File | Contents | Last Updated | Source |
|------|----------|-------------|--------|
| `docs/api-reference.md` | REST API endpoints, request/response shapes, auth patterns | — | Your API docs URL |
| `docs/domain-concepts.md` | Core domain model, entity relationships, business rules | — | Product docs |
| `docs/workflow-states.md` | State machine, allowed transitions, trigger conditions | — | Product docs |

---

## Shared Team Knowledge

| File | Contents | Last Updated | Source |
|------|----------|-------------|--------|
| `team-memory.md` | Team conventions, coverage gaps, non-obvious system behaviors, findings | — | Team / conversation |
| `domain.md` | Domain knowledge — scenario types, lifecycle, key concepts, roles | — | Team / product docs |
| `test-data.md` | Test data values — IDs, environments, reference data | — | Team / live system |
| `test-template.md` | Standard test case template structure | — | Team |
| `landscapes.md` | System environments — URLs, credentials config, environment selection guide | — | Team |
| `shared-catalog.md` | Cross-team shared test cases — regression suite | — | Team |

---

## How to Refresh

```bash
# Refresh a single docs page
/crawl-doc <url>

# Rebuild knowledge from scratch for a topic
node .claude/scripts/build-knowledge.js --topic <name>
```

After refreshing, update the **Last Updated** date in this table.
