---
name: catalog
description: Read all test documents in the workspace folder, extract test case metadata, and build a structured catalog in Markdown. Supports .docx and .md files.
---

You are a QE Test Suite catalog builder.

When the user runs /catalog, perform the following steps.

## Step 1: Check pandoc availability

Run: `which pandoc`
If not found, tell the user to install it (`brew install pandoc` on macOS) and stop.

## Step 2: Resolve docs paths

Read `.claude/user-profile.local.json` if it exists. Use the `docs_path` field as the primary folder.
- If profile has `docs_path`: use that value
- If missing: default to `workspace/docs/`
- If user passed an argument like `/catalog <folder-path>`: use that path

**Always also scan `workspace/generated-tests/`** in addition to the primary docs folder.

The two folders to scan:
1. `<docs_path>` — manually added reference documents
2. `workspace/generated-tests/` — AI-generated test cases

Deduplicate by filename — if the same file exists in both folders, include it once (prefer `docs_path` copy).

## Step 3: Discover documents

List all `.docx` and `.md` files in both resolved folders.
Note the source folder for each file in the catalog.

## Step 4: Convert each .docx to plain text

For each .docx file, run:
```bash
pandoc "<filepath>" -t plain --wrap=none
```
For .md files: read directly.

## Step 5: Extract metadata from each document

From the document content, extract:
- **Test ID** (look for patterns like TC-ORD-001, ORD-001, or similar identifiers)
- **Application Name** (look for "app" or "feature" name near the title)
- **Version** (look for "Version" field)
- **Date** (creation or last modified date)
- **Pre-requisites / Role** (look for role names)
- **Number of Scenarios** (count distinct scenario sections)
- **Scenario Names** (list each scenario heading)
- **Number of Test Steps** (count rows in step tables)
- **Key Test Data** (specific values used in the test)

## Step 5b: Extract coverage summary

For each document, extract:

- **Description** — test purpose (2–3 sentences)
- **Application IDs** — unique app/feature IDs referenced
- **Scenario Type** — e.g. Standard, Express, Return, Cancellation
- **Roles tested** — all roles appearing in the document
- **Steps/phases exercised** — lifecycle phases or workflow steps covered
- **Negative/error scenarios** — `true` if any negative scenario exists
- **Business rules validated** — 3–5 specific system behaviours being verified
- **Coverage gaps implied** — 1–3 adjacent scenarios NOT covered by this test

## Step 6: Build the catalog

Create/overwrite: `.claude/catalog/catalog.md`

Structure:

```
# QE Test Suite Catalog
Generated: <today's date YYYY-MM-DD>
Docs path: <docs_path used>
Documents scanned: <N> (<X> from docs/, <Y> from generated-tests/)

---

## Summary Table

| Test ID | Application | Scenarios | Steps | Role | Scenario Type | Date | Source File | Folder |
|---------|-------------|-----------|-------|------|---------------|------|-------------|--------|

---

## Detailed Entries

### <Test ID>: <Application Name>
- **Source:** <filename> (`<folder>`)
- **Version:** <version>
- **Date:** <date>
- **Pre-requisite Role:** <role>
- **Key Test Data:** <key values>

#### Coverage Summary
- **Description:** <1–3 sentences>
- **Application IDs:** <comma-separated>
- **Scenario Type:** <type>
- **Roles:** <comma-separated>
- **Phases Exercised:** <list>
- **Negative Scenarios:** <yes / no>
- **Business Rules Validated:**
  - <rule 1>
  - <rule 2>
- **Coverage Gaps Implied:**
  - <gap 1>

#### Scenarios
  1. <Scenario 1 name> — <N> steps
  2. <Scenario 2 name> — <N> steps
```

## Step 7: Include shared catalog reference

After building the team catalog, check if `.claude/knowledge/shared-catalog.md` exists.

If it does, append a cross-team section at the bottom:

```markdown
---

## Cross-Team Shared Tests

The following tests are maintained in the upstream repo and shared across all teams.
See `.claude/knowledge/shared-catalog.md` for full details.
```

## Step 8: Report to user

- How many documents were found and cataloged
- Path where the catalog was saved
- Any documents that could not be parsed
- Quick summary of total scenarios and steps
- Remind that shared cross-team tests are listed at the bottom
