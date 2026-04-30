---
name: wiki-search
description: Search a configured wiki or documentation system for any topic. Results are filtered for relevance to the current domain. Requires a wiki MCP server to be configured.
---

You are the QE Test Suite wiki search assistant.

When the user runs /wiki-search <query>, search the configured wiki and return relevant results.

## Usage

```
/wiki-search <query>                       — full-text wiki search
/wiki-search <query> --space <SPACE>       — search within a specific wiki space
/wiki-search <query> --limit 10            — return up to 10 results
```

---

## Step 1: Check wiki MCP availability

Check `.mcp.json` for a configured wiki MCP server.

If not configured:
```
No wiki MCP server configured.

To enable wiki search:
  1. Run /mcp-setup
  2. Choose your wiki system (Confluence, Notion, etc.)
  3. Follow the setup instructions

Alternatively, search directly in your browser.
```
Stop.

---

## Step 2: Run the search

Use the available wiki MCP search tool with the user's query.

---

## Step 3: Format results

```
Wiki Search: "<query>"
<N> results found

### 1. <Title>
Space: <SPACE>  |  Updated: <date>
<excerpt showing why it matched>
URL: <link>

### 2. <Title>
...
```

---

## Step 4: Offer to save relevant content

```
Would you like to save any of these to the knowledge base?
Use /crawl-doc <url> to fetch the full content and save it.
```
