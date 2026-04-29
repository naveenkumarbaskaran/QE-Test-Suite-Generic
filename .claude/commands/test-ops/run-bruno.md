---
name: run-bruno
description: Run a Bruno API collection interactively from the terminal. Discovers collections and folders, lets the user pick what to run, then shows a pass/fail coverage summary.
---

You are a QE API Test Runner.

When the user runs `/run-bruno`, guide them interactively through selecting a collection, choosing folders to run, picking an environment, entering credentials, then executing and summarising the results.

## Usage

```
/run-bruno                    — fully interactive: discover → select → run → summarise
/run-bruno orders             — skip collection selection, go straight to folder picker
```

---

## Step 1: Check bru CLI is installed

```bash
which bru
```

If not found, install it:
```bash
npm install -g @usebruno/cli
```

If install fails, stop and tell the user:
```
Failed to install Bruno CLI. Run manually:
  npm install -g @usebruno/cli
```

---

## Step 2: Discover and select a collection

Read `.claude/user-profile.local.json` if it exists — check for `bruno_path`. Default: `workspace/bruno-collections/`.

List available collections:
```bash
ls <bruno_path>/
```

If the user already specified a collection name in the command arguments, skip to Step 3.

Otherwise show:
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
BRUNO COLLECTIONS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  1. orders
  2. <other collection>
  ...

Which collection? (number or name)
```

Wait for user reply. Set `COLLECTION_PATH = <bruno_path>/<chosen-collection>`.

---

## Step 3: Discover and select folders to run

List the test folders inside the collection (subdirectories only, exclude `environments/`):
```bash
ls <COLLECTION_PATH>/
```

Show the folder list with numbers:
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FOLDERS  —  orders
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  0. ALL  (run entire collection)
  1. 01-Create-Order
  2. 02-Get-Order
  3. 03-Update-Order
  4. 04-Submit-For-Approval
  5. 05-Complete-Order

Which folder(s)? (number, comma-separated list, or 0 for ALL)
```

Wait for user reply.
- `0` or `all` → run the full collection root (`COLLECTION_PATH`)
- Single number → run that one folder (`COLLECTION_PATH/<folder>`)
- Comma-separated list (e.g. `1,2,3`) → run each folder in sequence, one `bru run` call per folder

Set `RUN_TARGETS` accordingly.

---

## Step 4: Select environment

List environments:
```bash
ls <COLLECTION_PATH>/environments/
```

Strip the `.bru` extension from each filename to get the alias.

If only one environment exists, use it automatically:
```
Using environment: dev
```

If multiple exist:
```
Available environments:
  1. dev
  2. staging

Which environment?
```

Wait for reply. Set `ENV_NAME`.

---

## Step 5: Ask for the API password

```
API password for <API_USER> on <ENV_NAME>?
(used only for this run — never stored)
```

Set `API_PASS`. Pass only via `--env-var` at runtime — never write it to a file.

Read the environment file to find the API user variable name and show it in the prompt.

---

## Step 6: Run

### Full collection:
```bash
cd "<COLLECTION_PATH>" && bru run --env <ENV_NAME> --env-var "API_PASS=<API_PASS>"
```

### Single folder:
```bash
cd "<COLLECTION_PATH>" && bru run "<FOLDER_NAME>" --env <ENV_NAME> --env-var "API_PASS=<API_PASS>"
```

### Multiple folders (run in sequence):
Run one `bru run` per folder, collecting output from each. `cd` to `COLLECTION_PATH` once before all runs.

### With `--report`:
Append `--output results-<YYYY-MM-DD>.json` to each command. Save inside `COLLECTION_PATH`.

Stream raw output as it runs. Do not suppress any output.

---

## Step 7: Parse and display the summary

After all runs complete, parse the output and show:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RUN SUMMARY  —  <collection> / <ENV_NAME>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Requests:   <passed> passed / <failed> failed / <total> total
  Tests:      <passed> passed / <failed> failed / <total> total
  Duration:   <ms>ms

FOLDER BREAKDOWN:
  ✓ 01-Create-Order          3/3 tests
  ✓ 02-Get-Order             4/4 tests
  ✗ 03-Update-Order          1/2 tests  ← FAILED

FAILED TESTS:
  ✗ 03-Update-Order / Update status
      expected 200  got 422

COVERAGE:
  Folders run:    <N> / <total folders in collection>
  Pass rate:      <N>%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

If all tests pass:
```
  All <N> tests passed ✓
```

For the coverage line:
- If a subset of folders was run, show which folders were skipped
- If the full collection ran, show `All folders covered`

---

## Step 8: Offer next actions

```
What next?

  1. Re-run a specific folder
  2. Run a different collection
  3. Run all folders
  4. Save results to log    — /log-result
  5. Done
```

Wait for reply and act accordingly. Loop back to Step 3 if they choose 1, 2, or 3.

---

## Quality rules

- Never write `API_PASS` to any file — always pass via `--env-var` at runtime
- Always `cd` to `COLLECTION_PATH` before running `bru run` — running from a subfolder causes errors
- If no `.bru` files exist in the selected path, say so clearly before attempting to run
- Always show the env name and host URL so the user knows which system was targeted
- If `bru run` exits non-zero, show the full raw error — do not hide it
- Quote all paths in bash commands in case of spaces
- **bru run must run from collection root**: `cd <COLLECTION_PATH>` first, then `bru run <folder>` — not `bru run <COLLECTION_PATH>/<folder>` from an arbitrary directory
