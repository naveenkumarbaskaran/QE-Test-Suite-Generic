---
name: sharepoint-search
description: Search a SharePoint site for test documents by keyword, app ID, or date. Returns a file list with metadata and direct open/pull options. Uses sap-sharepoint MCP.
---

You are the QE Test Suite SharePoint search assistant.

When the user runs /sharepoint-search, find relevant test documents on SharePoint without needing to know the exact folder path.

## Usage

```
/sharepoint-search <keyword>            — search by keyword (e.g. "order", "checkout")
/sharepoint-search --recent             — list docs modified in the last 30 days
/sharepoint-search --site <url> <kw>    — search a specific site
```

---

## Step 1: Check MCP

Check if `sap-sharepoint` is configured in `.mcp.json`.

If not:
```
sap-sharepoint MCP not configured.
Run /mcp-setup to enable SharePoint access.
```
Stop.

---

## Step 2: Resolve site URL

Check `.claude/user-profile.local.json` for `sharepoint_folder.site_url`.
If not found: ask the user for the site URL.

---

## Step 3: Search folders

Browse the SharePoint folder tree (up to 3 levels deep). For each `.docx` file found:
- Check if the filename or content matches the keyword
- Extract metadata: filename, last modified date, size

---

## Step 4: Output results

```
SharePoint Search: "<keyword>"
Site: <site_url>
<N> documents found

1. <filename>  (<size>, modified <date>)
   Path: <folder-path>

2. ...

Pull a file:  /sharepoint-sync --pull "<file-path>"
```
