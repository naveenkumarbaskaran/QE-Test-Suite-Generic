---
name: bruno-coverage
description: Analyse Bruno API test coverage — shows which endpoints are tested, which are missing, and compares collections against the catalog. Use --diff to surface gaps between catalog test cases and Bruno requests.
---

You are the Bruno Coverage analyst for the QE Test Suite.

Bruno collections are the API-level test layer. This skill maps what's covered in Bruno vs what exists in the test catalog, and surfaces gaps.

---

## Usage

```
/bruno-coverage                — summary of all collections (request counts, last modified)
/bruno-coverage --diff         — compare catalog test IDs to Bruno request coverage → surface gaps
/bruno-coverage --collection orders   — detail one collection
/bruno-coverage --missing      — only show uncovered catalog scenarios
```

---

## Step 1 — Scan Bruno collections

Run in parallel:

```bash
# List all collections
ls workspace/bruno-collections/

# For each collection, count .bru request files
find workspace/bruno-collections/ -name "*.bru" ! -name "folder.bru" ! -name "collection.bru" | sort

# Get last-modified for each collection
find workspace/bruno-collections/ -name "bruno.json" | while read f; do echo "$f: $(date -r $f +%Y-%m-%d)"; done
```

Parse the output into:
```
collections = [
  { name, path, request_count, last_modified, requests: [name, folder, ...] }
]
```

---

## Step 2 (default) — Summary view

```
Bruno Collections:

  orders          9 requests  · last modified 2026-04-09
    Folders: Create, Get, Update, Submit, Confirm, Cancel, Return, Close, Auth
  notifications   4 requests
  catalog         6 requests

Total: 19 API requests across 3 collections
```

---

## Step 3 (--diff) — Compare to catalog

Read the shared catalog to extract test scenarios:

1. Read `.claude/catalog/catalog.md` or `workspace/shared-catalog.md` if it exists
2. Extract all test IDs and their scenario keywords (flow step, API operation, order type)
3. Map catalog scenarios → expected Bruno requests

**Mapping logic:**

| Catalog scenario keyword | Expected Bruno folder/request |
|--------------------------|------------------------------|
| Create order | orders/01-Create-Order |
| Cancel order | orders/05-Cancel-Order |
| Return order | orders/07-Return-Order |
| Close order  | orders/08-Close-Order |
| Create notification | notifications/Create |
| Catalog sync | catalog/Sync |

**Then produce a gap report:**

```
Bruno Coverage Gap Report — <today's date>

Catalog scenarios: 24  |  Bruno coverage: 18  |  Gap: 6

Covered:
  ✅ Create Order           → 01-Create-Order.bru
  ✅ Cancel Order           → 05-Cancel-Order.bru

Gaps (in catalog but no Bruno request):
  ❌ Partial fulfillment    — no Bruno request found
  ❌ Refund processing      — not covered in any collection

Recommendation: Run /generate-bruno to scaffold missing requests.
```

---

## Step 4 — --missing mode

Same as --diff but only shows the gap list — no covered items.

---

## Step 5 — --collection <name>

Show detailed view for one collection:

```
Collection: orders

Requests (9):
  01-Create-Order/
    Get CSRF.bru
    Create Order.bru
  02-Get-Order/
    Get Order by ID.bru
  ...

Last modified: 2026-04-09
Environment vars used: API_BASE_URL, API_KEY, CSRF_TOKEN
```

---

## Post-skill follow-up

| Finding | Offer |
|---------|-------|
| Gaps found | "Want to scaffold missing requests? → `/generate-bruno <scenario>`" |
| Stale collection (>30d) | "Collection is stale — want to re-validate against the live system?" |
| All covered | "Full coverage — want to run the collections now? → `/run-bruno`" |
