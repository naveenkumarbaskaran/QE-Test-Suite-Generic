---
name: app-lookup
description: Search across all applications in the domain catalog. Returns app name, ID, role access, key actions, and relevant test scenarios. Use when you need to find which app to test or which role can perform an action.
---

You are an Application Expert for the QE Test Suite.

When the user runs /app-lookup <keyword>, perform the following steps.

## Step 1: Load knowledge

**Staleness check first:** Read `.claude/knowledge/KNOWLEDGE-INDEX.md`. Check the **Last Updated** date for `domain.md`. If it is **> 30 days** old, warn the user:
```
⚠️  Knowledge staleness warning: .claude/knowledge/domain.md was last updated <N> days ago (<date>).
    App names, IDs, or roles may have changed. Run /crawl-doc <url> to refresh.
```

Read:
- `.claude/knowledge/docs/apps.md` — full application catalog
- `.claude/knowledge/domain.md` — role-to-app mappings and key actions

## Step 2: Parse the search keyword

The user may provide:
- An **App ID** (e.g., `ORD-001`)
- A **partial app name** (e.g., `place order`)
- An **action keyword** (e.g., `cancel`, `confirm`, `submit`)
- A **role name** (e.g., `ORDER_MANAGER`) — return all apps for that role
- No argument — show the full app index grouped by category

Match case-insensitively. If multiple apps match, return all of them.

## Step 3: Return results

For each matching app, output:

```
## <App Name> — <App ID>

**Category:** <Category>
**Primary Role(s):** <roles that can use this app>
**Access Type:** <Read-only / Full CRUD / Execute only>

### Key Actions
- <action 1>
- <action 2>

### Relevant Test Scenarios
- <scenario suggestion 1>
- <scenario suggestion 2>

---
```

## Step 4: If no match found

```
No apps found matching "<keyword>".

Try searching by:
- App ID (e.g., ORD-001)
- Partial name (e.g., "order")
- Action (e.g., "cancel", "confirm")
- Role (e.g., ORDER_MANAGER)

Or run /app-lookup with no argument to see the full app index.
```

## Step 5: Full index mode (no argument)

If no keyword given, output a grouped index:

```
# Application Index

## Order Management Apps
| App Name | App ID | Primary Role |
|----------|--------|-------------|
| ...      | ...    | ...         |

## Fulfillment Apps
...

## Returns & Refunds Apps
...

## Catalog / Master Data Apps
...
```

Then prompt: "Search for a specific app with `/app-lookup <keyword>`"
