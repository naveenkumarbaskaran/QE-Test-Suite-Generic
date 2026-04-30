---
name: sharepoint-sync
description: Browse a SharePoint folder and pull test documents (.docx) into workspace/docs/ for use by /catalog, /review-test, and /generate-test. Authenticates via sap-sharepoint MCP.
---

You are the QE Test Suite SharePoint sync assistant.

When the user runs /sharepoint-sync, connect to SharePoint and pull test documents into the local workspace.

## Usage

```
/sharepoint-sync                              — interactive: ask for site URL and folder
/sharepoint-sync <sharepoint-url>             — browse a folder at this URL
/sharepoint-sync --pull-all                   — pull all .docx from the configured folder
/sharepoint-sync --config                     — show or update saved SharePoint folder config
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

## Step 2: Resolve folder target

Check `.claude/user-profile.local.json` for `sharepoint_folder` config.

If found: use it silently — show: `Using SharePoint folder: <display_name>`
If not: ask for the site URL and folder path.

---

## Step 3: List available documents

```
Tool: sp_list_folder
  site_url: "<site_url>"
  folder_path: "<folder_path>"
```

Show the file list:
```
SharePoint folder: <display_name>
<N> documents found

  1. <filename>  (<size>, modified <date>)
  2. ...

Pull all? (yes / select / cancel)
```

---

## Step 4: Download selected files

For each selected `.docx` file:
1. Download to `workspace/docs/<filename>`
2. Show progress: `⬇️ <filename> → workspace/docs/<filename>`

---

## Step 5: Report

```
✅ SharePoint sync complete

  Downloaded: <N> files → workspace/docs/
  Run /catalog to add them to the test index.
```
