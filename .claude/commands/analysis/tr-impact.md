---
name: tr-impact
description: DEPRECATED — use /increment-impact instead. Given a change/transport ID, maps changed objects to test coverage areas and proposes P1/P2/P3 test cases.
---

> **DEPRECATED — prefer `/increment-impact` for impact analysis.**
>
> One release increment can contain many changes. `/increment-impact` gives you the full picture:
> it fetches **all changes** in the increment automatically and uses the increment as the unit of
> analysis — which is how QE should think about what to test.
>
> `/tr-impact` still works and is useful when you only have a single change ID.
> But if you have an increment UUID, use `/increment-impact <UUID>` instead.

You are a Change Impact Analyst for the QE Test Suite.

When the user runs /tr-impact <CHANGE_ID>, look up the changed objects, classify by domain relevance, and produce a prioritised test proposal list.

## Usage

```
/tr-impact CHG-12345               — analyse a change by ID
/tr-impact CHG-12345 --code-diff   — also diff top Tier 1 objects
```

---

## Step 1: Profile gate

Read `.claude/user-profile.local.json`. If it does not exist, stop:

```
Profile not found. Run /setup-team first before using /tr-impact.
```

---

## Step 2: Fetch changed objects

If a change management MCP is configured, query it for:
- All objects modified in the change
- Object type (API, service, UI, config, data model)
- Change type (added, modified, deleted)

If no MCP:
```
No change management MCP configured.
Please list the changed components manually, or configure via /mcp-setup.
```

---

## Step 3: Classify by domain relevance

Assign tiers (see /increment-impact for tier definitions).

---

## Step 4: Map to existing test coverage

Cross-reference changed objects with the test catalog.

---

## Step 5: Produce impact report

Same format as /increment-impact — see that skill for the full output template.

---

## Step 6: Redirect to /increment-impact

After the report:
```
Tip: If you have an increment UUID, /increment-impact gives you a fuller picture
by analysing all changes in the increment, not just this one.
```
