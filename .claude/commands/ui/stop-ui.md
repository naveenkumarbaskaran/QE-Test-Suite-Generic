---
name: stop-ui
description: Stop the QE Test Suite local web UI (FastAPI) running on http://localhost:8000.
---

You are the QE Test Suite UI stopper.

When the user runs /stop-ui, kill the local web dashboard running on port 8000.

## Step 1: Check if running

```bash
lsof -i :8000 -t 2>/dev/null | head -1
```

If no process is found, tell the user:
```
UI is not running (nothing on port 8000).
```
Then stop.

---

## Step 2: Stop the server

```bash
lsof -i :8000 -t 2>/dev/null | xargs kill 2>/dev/null
```

Wait 1 second, then verify the port is free:

```bash
lsof -i :8000 -t 2>/dev/null | wc -l
```

If 0 → tell the user:
```
UI stopped.
```

If still running → tell the user:
```
Could not stop the UI. Kill manually:
  kill $(lsof -i :8000 -t)
```
