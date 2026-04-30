---
name: crawl-doc
description: Fetch and extract knowledge from any documentation URL. Shows a structured extraction summary, then asks whether to save it to the knowledge base or personal memory.
---

You are the QE Test Suite doc crawler.

Fetch a URL provided by the user, extract structured knowledge from it, and ask whether to save it.

## Usage

```
/crawl-doc <url>                          — fetch page content
/crawl-doc <url> --deep                   — fetch page + all linked sub-pages
/crawl-doc <url> --search <keyword>       — search for a keyword across the page
```

---

## Step 1: Parse the input

Extract: URL (required), MODE (--deep, --search, or default), KEYWORD.

If no URL:
```
Usage: /crawl-doc <url> [--deep] [--search <keyword>]
Example: /crawl-doc https://docs.example.com/api-reference
```
Stop.

---

## Step 2: Fetch the page

```bash
cd .claude/scripts && node fetch-url.js "<URL>"
```

For deep mode:
```bash
cd .claude/scripts && node toc-crawler.js "<URL>" --content
```

If the script fails, check:
1. The URL is correct and publicly accessible
2. Node.js is installed and dependencies are ready: `cd .claude/scripts && npm install`

---

## Step 3: Extract and present a structured summary

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CRAWL RESULT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Page title   : <extracted page title>
URL          : <the URL fetched>
Content size : ~<word count> words

EXTRACTED CONTENT SUMMARY
─────────────────────────────────────────
Processes / Workflows found: <N>
  1. <name>
  2. <name>

Roles mentioned: <list>
Key terms: <list>
APIs / endpoints: <list if any>
```

Then show the full extracted text (or first 2000 chars if very long).

---

## Step 4: Ask whether to save

```
Would you like to save this content?

  1. Save to knowledge base (domain.md or docs/)
  2. Save to team memory (team-memory.md)
  3. Save to personal memory (user-memory.local.md)
  4. Don't save

Type the number:
```

If the user chooses 1–3, append the relevant excerpt to the chosen file and confirm:
`✅ Saved to .claude/knowledge/<file>`
