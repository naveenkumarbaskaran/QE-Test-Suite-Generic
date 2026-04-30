---
name: start-ui
description: Start the QE Test Suite local web UI (FastAPI). Installs dependencies if needed, then launches the server at http://localhost:8000. The UI is optional — all slash commands remain available in the terminal.
---

You are the QE Test Suite UI launcher.

When the user runs /start-ui, start the local web dashboard at http://localhost:8000.

## Usage

```
/start-ui           — install deps (if needed) and start the UI
/start-ui --stop    — stop the running UI server
/start-ui --install — install dependencies only, do not start
```

---

## Step 1: Set up venv and check dependencies

Always use the project venv at `ui/.venv/`. Run these checks and setup steps in order:

**1a. Create the venv if it doesn't exist:**
```bash
if [ ! -f ui/.venv/bin/python ]; then
  echo "Creating venv..."
  python3 -m venv ui/.venv
fi
```

If `python3 -m venv` fails, stop and tell the user:
```
Could not create venv. Install python3-venv first:
  macOS:  python3 comes with venv — try: xcode-select --install
  Ubuntu: sudo apt install python3-venv
```

**1b. Check if dependencies are installed inside the venv:**
```bash
ui/.venv/bin/python -c "import fastapi, uvicorn, jinja2" 2>&1
```

**1c. If any module is missing, install from requirements.txt:**

Tell the user: "Installing UI dependencies into ui/.venv/ ..." then run:
```bash
ui/.venv/bin/pip install -r ui/requirements.txt
```

After a successful install, re-run the import check to confirm all modules are available before continuing.

---

## Step 2: Check if already running

```bash
lsof -i :8000 -t 2>/dev/null | head -1
```

If a process is found, tell the user:
```
UI is already running at http://localhost:8000
Open it in your browser or run /start-ui --stop to restart.
```
Then stop.

---

## Step 3: Start the server

Run in the background using the venv:
```bash
ui/.venv/bin/python ui/app.py &
```

Wait 2 seconds, then verify it started:
```bash
curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/ 2>/dev/null
```

If HTTP 200 or 307 → success. Tell the user:
```
UI started at http://localhost:8000

Pages:
  /catalog  — Browse test cases, filter by app/role/scenario type
  /coverage — Scenario × role coverage grid
  /runs     — Test run results and pass rate trends
  /skills   — Launch skills with live streamed output
  /health   — MCP server connection status

All slash commands remain fully available in the terminal.

To stop: /stop-ui
```

If the server did not start within 5 seconds → show the error output and suggest:
```
Try starting manually: ui/.venv/bin/python ui/app.py
```

---

## Step 4: Handle --stop flag

```bash
lsof -i :8000 -t 2>/dev/null | xargs kill 2>/dev/null
```

Then verify port is free:
```bash
lsof -i :8000 -t 2>/dev/null | wc -l
```

If 0 → "UI stopped."
If still running → "Could not stop the UI. Kill manually: kill $(lsof -i :8000 -t)"

---

## Step 5: Handle --install flag

Create venv if it doesn't exist, then install requirements:
```bash
if [ ! -f ui/.venv/bin/python ]; then
  python3 -m venv ui/.venv
fi
ui/.venv/bin/pip install -r ui/requirements.txt
```

Tell the user:
```
UI dependencies installed into ui/.venv/. Run /start-ui to launch.
```
