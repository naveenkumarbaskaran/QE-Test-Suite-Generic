"""
Intelligent QE Test Suite — Local Web UI
Run: python ui/app.py
"""
from __future__ import annotations
import asyncio
import datetime
import json
import os
import re
import shutil
import threading
import uuid
import webbrowser
from pathlib import Path
from typing import Optional

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

# ── Paths ─────────────────────────────────────────────────────────────────────
REPO_ROOT    = Path(__file__).parent.parent.resolve()
UI_DIR       = Path(__file__).parent
UI_MCP_JSON  = Path("/tmp/.eam_pm_ui_cfg.json")
COMMANDS_DIR = REPO_ROOT / ".claude" / "commands"
NOTES_FILE   = REPO_ROOT / "workspace" / "notes.local.md"
FOCUS_FILE   = REPO_ROOT / "workspace" / "focus.local.json"
PROFILE_FILE = REPO_ROOT / ".claude" / "user-profile.local.json"

# ── Agentic OS imports ─────────────────────────────────────────────────────────
import sys as _sys
_sys.path.insert(0, str(REPO_ROOT))

try:
    from agents.memory.store import MemoryStore
    from agents.core.react_agent import ReACTAgent
    _AGENT_AVAILABLE = True
except ImportError:
    _AGENT_AVAILABLE = False

try:
    from agents.mcp_gateway.server import start_gateway_server as _start_gateway
    _GATEWAY_AVAILABLE = True
except ImportError:
    _GATEWAY_AVAILABLE = False

_MEMORY_STORE: Optional["MemoryStore"] = None
_REACT_AGENT:  Optional["ReACTAgent"]  = None

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(title="Intelligent QE Test Suite")
app.mount("/static", StaticFiles(directory=UI_DIR / "static"), name="static")
templates = Jinja2Templates(directory=UI_DIR / "templates")

# ── Write UI MCP config to /tmp at startup (excludes mcp-abap-adt — anyOf schema issue) ──
def _write_ui_mcp_json() -> None:
    src = REPO_ROOT / ".mcp.json"
    if not src.exists():
        return
    try:
        cfg = json.loads(src.read_text(encoding="utf-8"))
        servers = cfg.get("mcpServers", {})
        # mcp-abap-adt: anyOf in tool inputSchema → Anthropic API 400 error
        servers.pop("mcp-abap-adt", None)
        # analytics-mcp: uses Puppeteer browser for every API call — keep it
        # included but set SILENT_FAILURE=true so when the browser can't complete
        # auth in a subprocess context it fails with an error instead of opening
        # a visible window.
        if "analytics-mcp" in servers:
            env = servers["analytics-mcp"].setdefault("env", {})
            env["SILENT_FAILURE"] = "true"
        UI_MCP_JSON.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except Exception:
        pass

_write_ui_mcp_json()

# ── Run registry — keeps subprocess output alive across client navigations ───
# Extended schema: agent_trace, plan, memory_updates are new (backward-compat)
# { "events": [...], "done": bool, "waiters": [...],
#   "agent_trace": [...], "plan": [...], "memory_updates": [...] }
_RUNS: dict[str, dict] = {}
_RUNS_LOCK = asyncio.Lock()


def _make_run_entry() -> dict:
    return {
        "events":         [],
        "done":           False,
        "waiters":        [],
        "agent_trace":    [],
        "plan":           [],
        "memory_updates": [],
    }


async def _init_agent() -> None:
    """Initialize the agentic OS at startup. Safe to call even if agents/ deps missing."""
    global _MEMORY_STORE, _REACT_AGENT
    if not _AGENT_AVAILABLE:
        return
    try:
        _MEMORY_STORE = MemoryStore(REPO_ROOT / "workspace" / ".agent_memory.db")
        _REACT_AGENT  = ReACTAgent(REPO_ROOT, _MEMORY_STORE, _RUNS, _RUNS_LOCK)
        await _REACT_AGENT.initialize()
    except Exception:
        pass  # agent init failure must not crash the UI


@app.on_event("startup")
async def startup_event() -> None:
    await _init_agent()
    # Start the MCP Gateway on port 8003 as a background task
    if _GATEWAY_AVAILABLE:
        asyncio.create_task(
            _start_gateway(REPO_ROOT, mcp_config_path=UI_MCP_JSON),
            name="mcp-gateway",
        )

async def _spawn_run(run_id: str, prompt: str) -> None:
    """Spawn claude subprocess, buffer all events under run_id."""
    claude_bin = shutil.which("claude") or "claude"
    run = _RUNS[run_id]
    try:
        proc = await asyncio.create_subprocess_exec(
            claude_bin,
            "-p",
            "--dangerously-skip-permissions",
            "--output-format", "stream-json",
            "--verbose",
            "--include-partial-messages",
            "--mcp-config", str(UI_MCP_JSON), "--strict-mcp-config",
            prompt,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=str(REPO_ROOT),
        )
        async for raw in proc.stdout:
            line = raw.decode("utf-8", errors="replace").rstrip()
            if not line:
                continue
            event = None
            try:
                obj = json.loads(line)
                t = obj.get("type", "")
                if t == "content_block_delta":
                    chunk = obj.get("delta", {}).get("text", "")
                    if chunk:
                        event = {"type": "text", "text": chunk}
                elif t == "message_stop":
                    break
                elif t in ("result", "error"):
                    msg = obj.get("result") or obj.get("error") or str(obj)
                    event = {"type": "text", "text": str(msg) + "\n"}
            except json.JSONDecodeError:
                event = {"type": "text", "text": line + "\n"}
            if event:
                run["events"].append(event)
                for w in run["waiters"]:
                    w.set()
        await proc.wait()
        run["events"].append({"type": "done", "exit_code": proc.returncode})
    except Exception as exc:
        run["events"].append({"type": "error", "message": str(exc)})
    finally:
        run["done"] = True
        for w in run["waiters"]:
            w.set()


SKILLS_ALLOWED = {
    # Generate
    "generate-test", "generate-variants", "generate-e2e", "generate-test-matrix",
    "generate-bruno", "generate-ppt",
    # Analysis
    "review-test", "suggest-tests", "coverage-gap", "pre-release-audit",
    "increment-impact", "tr-impact", "whats-next", "app-lookup", "app-coverage",
    "role-matrix", "step-library", "diff-test",
    # Catalog
    "catalog", "coverage-gap", "export-catalog",
    # Test Ops
    "log-result", "raise-defect", "smoke-test", "assign-tests", "run-bruno",
    "standup-prep", "end-of-day", "end-of-week", "my-stats", "reopen-last",
    "notify-teams", "quick-note", "test-run-report", "bruno-coverage",
    # Team
    "quality-status", "takt-quality-status", "roster",
    # SAP
    "sap-query", "validate-test-data", "create-test-data",
    "fetch-release-notes", "release-calendar", "sirius-delivery", "fix-rap-cc",
    # Knowledge
    "ask", "wiki-search", "save-knowledge", "contribute", "crawl-doc",
    # SharePoint
    "sharepoint-sync", "sharepoint-search",
    # Setup & Utilities
    "focus-mode", "session-context", "my-routines", "initialize",
    "setup-team", "setup-roster", "mcp-setup", "sync-upstream",
    "health", "cron-jobs",
    # Test Ops (new)
    "test-trends",
    # Analysis (new)
    "bruno-coverage",
    "nudge",
    # Git
    "whats-new",
    # Knowledge (new)
    "memory",
}

SKILL_CATEGORIES = {
    "Generate": [
        "generate-test", "generate-variants", "generate-e2e",
        "generate-test-matrix", "generate-bruno", "generate-ppt",
    ],
    "Analysis": [
        "review-test", "suggest-tests", "coverage-gap", "pre-release-audit",
        "increment-impact", "tr-impact", "whats-next", "app-lookup",
        "app-coverage", "role-matrix", "step-library", "diff-test",
    ],
    "Test Ops": [
        "log-result", "raise-defect", "smoke-test", "assign-tests", "run-bruno",
        "standup-prep", "end-of-day", "end-of-week", "my-stats", "reopen-last",
        "notify-teams", "quick-note", "test-run-report", "test-trends",
    ],
    "Analysis": [
        "review-test", "suggest-tests", "coverage-gap", "pre-release-audit",
        "increment-impact", "tr-impact", "whats-next", "app-lookup",
        "app-coverage", "role-matrix", "step-library", "diff-test",
        "bruno-coverage", "nudge",
    ],
    "Catalog": [
        "catalog", "coverage-gap", "export-catalog",
    ],
    "Team": [
        "quality-status", "takt-quality-status", "roster",
    ],
    "SAP Systems": [
        "sap-query", "validate-test-data", "create-test-data",
        "fetch-release-notes", "release-calendar", "sirius-delivery", "fix-rap-cc",
    ],
    "Knowledge": [
        "ask", "wiki-search", "save-knowledge", "contribute", "crawl-doc", "memory",
    ],
    "SharePoint": [
        "sharepoint-sync", "sharepoint-search",
    ],
    "Setup": [
        "focus-mode", "session-context", "my-routines", "initialize",
        "setup-team", "setup-roster", "mcp-setup", "sync-upstream",
        "health", "cron-jobs",
    ],
    "Git": [
        "whats-new",
    ],
}

SKILL_HINTS = {
    # Generate
    "generate-test":         "scenario or order type, e.g. standard order lifecycle",
    "generate-variants":     "test ID or description to create variants from",
    "generate-e2e":          "scenario description, e.g. notification to order closure",
    "generate-test-matrix":  "order type and scope, e.g. standard full lifecycle",
    "generate-bruno":        "API name or endpoint, e.g. MaintenanceOrder",
    "generate-ppt":          "topic, e.g. release-readiness or coverage-summary",
    # Analysis
    "review-test":           "test ID, file path, or paste SharePoint URL",
    "suggest-tests":         "app, field, or scenario, e.g. standard order partial fulfillment",
    "coverage-gap":          "(no args — scans catalog for gaps)",
    "pre-release-audit":     "release version, e.g. 2608",
    "increment-impact":      "TR number or increment ID, e.g. EAMK900123",
    "tr-impact":             "TR number, e.g. EAMK900123",
    "whats-next":            "(no args — personalised recommendation)",
    "app-lookup":            "app ID or name, e.g. ORD-LIST or Order List",
    "app-coverage":          "optional: app ID to filter, e.g. ORD-LIST",
    "role-matrix":           "(no args — full app × role matrix)",
    "step-library":          "action keyword, e.g. release order or TECO",
    "diff-test":             "two test file paths or IDs to compare",
    # Test Ops
    "log-result":            "test ID, e.g. TC-ORD-001",
    "raise-defect":          "test ID and step, e.g. TC-ORD-001 step 5",
    "smoke-test":            "(no args — selects top P1 tests)",
    "assign-tests":          "optional: sprint name or blank for current",
    "run-bruno":             "collection name, e.g. maintenance-order",
    "standup-prep":          "(no args — auto-builds from today's data)",
    "end-of-day":            "(no args needed)",
    "end-of-week":           "(no args needed)",
    "my-stats":              "optional: --trend",
    "reopen-last":           "optional: report type, e.g. standup, eod",
    "notify-teams":          "optional: message or blank for auto-summary",
    "quick-note":            "note text, e.g. ORD-LIST filter bug — recheck after patch",
    "test-run-report":       "optional: sprint name or date range",
    "bruno-coverage":        "(no args — scans Bruno collections)",
    "nudge":                 "optional: --why, --dismiss <id>",
    # Test Ops (new)
    "test-trends":           "optional: --days 14, --test TC-ORD-001, --failures",
    # Team
    "quality-status": "(no args — fetches quality metrics)",
    "takt-quality-status":      "optional: --release CE2608 --takt Takt09",
    "roster":                "(no args — view team roster)",
    # SAP Systems
    "sap-query":             "SQL SELECT, e.g. SELECT TOP 5 * FROM AUFK",
    "validate-test-data":    "(no args — checks test-data.md against live system)",
    "create-test-data":      "order type, e.g. standard",
    "fetch-release-notes":   "version, e.g. 2602 or 2608",
    "release-calendar":      "(no args — refresh release calendar)",
    "sirius-delivery":       "delivery name or GUID",
    "fix-rap-cc":            "BDEF name or contract check error",
    # Knowledge
    "ask":                   "any question about QE or this repo",
    "wiki-search":           "search query, e.g. maintenance order phases",
    "save-knowledge":        "what to save, e.g. standard orders require base product in stock",
    "contribute":            "(no args — guided contribution wizard)",
    "crawl-doc":             "Documentation URL to fetch",
    # SharePoint
    "sharepoint-sync":       "SharePoint folder URL or path",
    "sharepoint-search":     "search query, e.g. EAM test regression 2602",
    # Setup
    "focus-mode":            "scenario type + context, e.g. standard non-stock",
    "session-context":       "(no args — snapshot of current session)",
    "my-routines":           "optional: --run-all or --reports",
    "initialize":            "(first-time setup)",
    "setup-team":            "(no args — onboard a new team member)",
    "setup-roster":          "(no args — create or update team roster)",
    "mcp-setup":             "(no args — configure MCP connections)",
    "sync-upstream":         "(no args — pull latest from upstream)",
    # Setup (new)
    "health":                "optional: --fix to attempt auth repair",
    "cron-jobs":             "optional: --add, --list, --pause <id>",
    # Git
    "whats-new":             "optional: --since 7d or --full",
    # Knowledge (new)
    "memory":                "optional: --add 'fact', --clear, --edit",
}

# ── Skill namespace map (bare-name → namespace:name for claude -p invocation) ─
SKILL_NAMESPACE: dict[str, str] = {
    # analysis
    "app-coverage":           "analysis:app-coverage",
    "app-lookup":             "analysis:app-lookup",
    "bruno-coverage":         "analysis:bruno-coverage",
    "diff-test":              "analysis:diff-test",
    "increment-impact":       "analysis:increment-impact",
    "pre-release-audit":      "analysis:pre-release-audit",
    "review-test":            "analysis:review-test",
    "role-matrix":            "analysis:role-matrix",
    "step-library":           "analysis:step-library",
    "suggest-tests":          "analysis:suggest-tests",
    "tr-impact":              "analysis:tr-impact",
    "whats-next":             "analysis:whats-next",
    # catalog
    "aggregate-catalog":      "catalog:aggregate-catalog",
    "backup-shared-catalog":  "catalog:backup-shared-catalog",
    "catalog":                "catalog:catalog",
    "contribute-catalog":     "catalog:contribute-catalog",
    "coverage-gap":           "catalog:coverage-gap",
    "export-catalog":         "catalog:export-catalog",
    # generate
    "generate-bruno":         "generate:generate-bruno",
    "generate-e2e":           "generate:generate-e2e",
    "generate-ppt":           "generate:generate-ppt",
    "generate-test":          "generate:generate-test",
    "generate-test-matrix":   "generate:generate-test-matrix",
    "generate-variants":      "generate:generate-variants",
    # knowledge
    "ask":                    "knowledge:ask",
    "contribute":             "knowledge:contribute",
    "contribute-knowledge":   "knowledge:contribute-knowledge",
    "crawl-doc":              "knowledge:crawl-doc",
    "memory":                 "knowledge:memory",
    "save-knowledge":         "knowledge:save-knowledge",
    "wiki-search":            "knowledge:wiki-search",
    # sap
    "create-test-data":       "sap:create-test-data",
    "fetch-release-notes":    "sap:fetch-release-notes",
    "fix-rap-cc":             "sap:fix-rap-cc",
    "release-calendar":       "sap:release-calendar",
    "sap-query":              "sap:sap-query",
    "sirius-delivery":        "sap:sirius-delivery",
    "validate-test-data":     "sap:validate-test-data",
    # setup
    "cron-jobs":             "setup:cron-jobs",
    "focus-mode":             "setup:focus-mode",
    "health":                 "setup:health",
    "initialize":             "setup:initialize",
    "mcp-setup":              "setup:mcp-setup",
    "my-routines":            "setup:my-routines",
    "session-context":        "setup:session-context",
    "setup-roster":           "setup:setup-roster",
    "setup-team":             "setup:setup-team",
    "sync-upstream":          "setup:sync-upstream",
    "nudge":                  "analysis:nudge",
    # git
    "whats-new":              "git:whats-new",
    "branch-cleanup":         "git:branch-cleanup",
    "pr-morning-check":       "git:pr-morning-check",
    "push-to-forks":          "git:push-to-forks",
    "release":                "git:release",
    "repo-cleanup":           "git:repo-cleanup",
    "repo-health":            "git:repo-health",
    "review-pr":              "git:review-pr",
    "snapshot-catalog":       "git:snapshot-catalog",
    "snapshot-knowledge":     "git:snapshot-knowledge",
    "tag-compare":            "git:tag-compare",
    "tag-delete":             "git:tag-delete",
    "tag-list":               "git:tag-list",
    # setup (additional)
    "recap":                  "setup:recap",
    # ui
    "start-ui":               "ui:start-ui",
    "stop-ui":                "ui:stop-ui",
    # sharepoint
    "sharepoint-search":      "sharepoint:sharepoint-search",
    "sharepoint-sync":        "sharepoint:sharepoint-sync",
    # team
    "roster":                 "team:roster",
    "takt-quality-status":    "team:takt-quality-status",
    "quality-status": "team:quality-status",
    # test-ops
    "assign-tests":           "test-ops:assign-tests",
    "end-of-day":             "test-ops:end-of-day",
    "end-of-week":            "test-ops:end-of-week",
    "log-result":             "test-ops:log-result",
    "my-stats":               "test-ops:my-stats",
    "notify-teams":           "test-ops:notify-teams",
    "quick-note":             "test-ops:quick-note",
    "raise-defect":           "test-ops:raise-defect",
    "reopen-last":            "test-ops:reopen-last",
    "run-bruno":              "test-ops:run-bruno",
    "smoke-test":             "test-ops:smoke-test",
    "standup-prep":           "test-ops:standup-prep",
    "test-run-report":        "test-ops:test-run-report",
    "test-trends":            "test-ops:test-trends",
}


# ── Frontmatter helpers ───────────────────────────────────────────────────────
FM_RE   = re.compile(r'^---\s*\n(.+?)\n---', re.DOTALL)
NAME_RE = re.compile(r'^name:\s*(.+)$', re.MULTILINE)
DESC_RE = re.compile(r'^description:\s*(.+?)(?=\n[a-z]|\Z)', re.DOTALL | re.MULTILINE)

NOTE_RE = re.compile(
    r'^- \[([ x])\] (\d{4}-\d{2}-\d{2})(?: (\d{2}:\d{2}))?(?: due:(\S+))? — (.+)$'
)

# ── Skills metadata ───────────────────────────────────────────────────────────
def load_skills() -> list[dict]:
    skills = []
    if not COMMANDS_DIR.exists():
        return skills
    for md in sorted(COMMANDS_DIR.rglob("*.md")):
        try:
            text = md.read_text(encoding="utf-8")
        except Exception:
            continue
        fm = FM_RE.match(text)
        if not fm:
            continue
        fm_text = fm.group(1)
        nm = NAME_RE.search(fm_text)
        dm = DESC_RE.search(fm_text)
        if not nm:
            continue
        name = nm.group(1).strip().lstrip("/")
        desc = " ".join(dm.group(1).strip().split()) if dm else ""
        skills.append({
            "name": name,
            "description": desc,
            "featured": name in SKILLS_ALLOWED,
        })
    return sorted(skills, key=lambda s: (not s["featured"], s["name"]))


# ── Profile / focus / notes helpers ──────────────────────────────────────────
def load_profile() -> dict:
    if PROFILE_FILE.exists():
        try:
            p = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
            if "first_name" not in p and p.get("name"):
                p["first_name"] = p["name"].split()[0]
            return p
        except Exception:
            pass
    return {}


def load_focus() -> dict:
    if FOCUS_FILE.exists():
        try:
            return json.loads(FOCUS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def load_notes() -> list[dict]:
    if not NOTES_FILE.exists():
        return []
    notes = []
    for line in NOTES_FILE.read_text(encoding="utf-8").splitlines():
        m = NOTE_RE.match(line.strip())
        if m:
            notes.append({
                "done":  m.group(1) == "x",
                "date":  m.group(2),
                "time":  m.group(3) or "",
                "due":   m.group(4) or "",
                "text":  m.group(5).strip(),
                "raw":   line,
            })
        elif line.strip().startswith("- [ ]") or line.strip().startswith("- [x]"):
            done = line.strip()[3] == "x"
            text = line.strip()[6:].strip()
            notes.append({"done": done, "date": "", "time": "", "due": "", "text": text, "raw": line})
    return notes


# ── Routines helpers ──────────────────────────────────────────────────────────
ROUTINES_FILE = REPO_ROOT / ".claude" / "routines.local.json"


def load_routines() -> list[dict]:
    if not ROUTINES_FILE.exists():
        return []
    try:
        return json.loads(ROUTINES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_routines(routines: list[dict]) -> None:
    ROUTINES_FILE.parent.mkdir(parents=True, exist_ok=True)
    ROUTINES_FILE.write_text(json.dumps(routines, indent=2), encoding="utf-8")


def _enrich_routines(routines: list[dict]) -> list[dict]:
    """Compute streak, due_today, last 7-day heatmap for each routine."""
    from datetime import date as _date, timedelta as _td
    today = _date.today().isoformat()
    # Build last-7 days list
    days_7 = [(_date.today() - _td(days=i)).isoformat() for i in range(6, -1, -1)]

    out = []
    for r in routines:
        r = dict(r)  # don't mutate original
        history = set(r.get("run_history", []))

        # Due today?
        schedule = r.get("schedule", "daily")
        last_run = r.get("last_run") or ""
        r["due_today"] = r.get("enabled", True) and (not last_run or last_run < today)

        # 7-day heatmap (boolean list, Mon→Sun order)
        r["heatmap_7"] = [d in history for d in days_7]
        r["heatmap_dates"] = days_7

        # Current streak (consecutive days ending today or yesterday)
        streak = 0
        check = _date.today()
        while True:
            if check.isoformat() in history:
                streak += 1
                check -= _td(days=1)
            else:
                # Allow one-day gap (missed yesterday but ran today still counts)
                break
        r["streak"] = streak

        # Run count
        r.setdefault("run_count", len(history))

        # Last run report — scan workspace/reports/<last_run>/
        last_report = None
        report_exists = False
        if last_run:
            rdir = REPO_ROOT / "workspace" / "reports" / last_run
            skill = r.get("skill", "")
            if rdir.exists():
                matches = sorted(rdir.glob(f"{skill.replace('/', '-').replace(' ', '_')}*"))
                if matches:
                    last_report = str(matches[-1].relative_to(REPO_ROOT))
                    report_exists = True
        r["last_report"] = last_report
        r["report_exists"] = report_exists

        out.append(r)
    return out


# ── Catalog / coverage / run helpers for dashboard ───────────────────────────
CATALOG_FILE = REPO_ROOT / ".claude" / "catalog" / "catalog.md"

# Order types and roles used for the mini coverage grid
_ORDER_TYPES: dict[str, str] = {
    "STD": "Standard",
    "EXP": "Express",
    "RET": "Return",
    "PM01": "Corrective",
    "PM02": "Preventive",
}
_ROLES: list[str] = [
    "ORDER_MANAGER",
    "WAREHOUSE_OPS",
    "APPROVER",
]
_ROLE_LABELS: dict[str, str] = {
    "ORDER_MANAGER":    "Planner",
    "WAREHOUSE_OPS": "Tech.",
    "APPROVER": "Supvsr",
}


class _CovGrid:
    """Simple object so templates can use cov.grid[ot][r]."""
    def __init__(self, grid: dict):
        self.grid = grid


def _home_stats() -> dict:
    """Compute catalog / coverage / run KPIs for the dashboard home page."""
    # ── Catalog ──────────────────────────────────────────────────────────────
    total_tests = 0
    if CATALOG_FILE.exists():
        text = CATALOG_FILE.read_text(encoding="utf-8", errors="ignore")
        # Count rows in the summary table (lines starting with | that aren't header/separator)
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("|") and not stripped.startswith("| Test ID") and not stripped.startswith("|---"):
                total_tests += 1

    # ── Coverage grid ─────────────────────────────────────────────────────────
    # Build a simple grid from catalog test IDs that mention order types
    grid: dict[str, dict[str, list[str]]] = {
        ot: {r: [] for r in _ROLES} for ot in _ORDER_TYPES
    }
    if CATALOG_FILE.exists():
        text = CATALOG_FILE.read_text(encoding="utf-8", errors="ignore")
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped.startswith("|") or stripped.startswith("| Test ID") or stripped.startswith("|---"):
                continue
            cols = [c.strip() for c in stripped.split("|") if c.strip()]
            if not cols:
                continue
            test_id = cols[0] if cols else ""
            role_col = cols[4] if len(cols) > 4 else ""
            for ot in _ORDER_TYPES:
                if ot in test_id or ot.lower() in test_id.lower():
                    for r in _ROLES:
                        if r in role_col or not role_col or role_col == "TBD":
                            grid[ot][r].append(test_id)
                            break
                    break

    green_cells = sum(1 for ot in _ORDER_TYPES for r in _ROLES if grid[ot][r])
    total_cells = len(_ORDER_TYPES) * len(_ROLES)
    open_gaps   = total_cells - green_cells

    # ── Test runs ─────────────────────────────────────────────────────────────
    results_dir = REPO_ROOT / "workspace" / "test-results"
    recent_runs: list[dict] = []
    overall_pass: int | None = None
    last_run_date = "—"

    if results_dir.exists():
        run_files = sorted(results_dir.rglob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
        pass_totals, step_totals = 0, 0
        for jf in run_files[:20]:
            try:
                data = json.loads(jf.read_text(encoding="utf-8"))
                steps = data.get("steps", [])
                passed = sum(1 for s in steps if s.get("result") == "PASS")
                total  = len(steps)
                pct    = round(passed / total * 100) if total else 0
                data["pass_rate"] = pct
                recent_runs.append(data)
                pass_totals  += passed
                step_totals  += total
            except Exception:
                continue
        if step_totals:
            overall_pass = round(pass_totals / step_totals * 100)
        if recent_runs:
            last_run_date = recent_runs[0].get("run_date", "—")

    return {
        "total_tests":  total_tests,
        "green_cells":  green_cells,
        "total_cells":  total_cells,
        "open_gaps":    open_gaps,
        "overall_pass": overall_pass,
        "last_run_date": last_run_date,
        "roles":        _ROLES,
        "role_labels":  _ROLE_LABELS,
        "order_types":  _ORDER_TYPES,
        "cov":          _CovGrid(grid),
        "recent_runs":  recent_runs[:8],
    }


# ── Routes — core pages ───────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
def page_home(request: Request):
    from datetime import date
    profile    = load_profile()
    focus      = load_focus()
    open_notes = [n for n in load_notes() if not n["done"]]
    stats      = _home_stats()
    return templates.TemplateResponse("home.html", {
        "request":      request,
        "active":       "home",
        "profile":      profile,
        "focus":        focus,
        "open_notes":   open_notes[:5],
        "total_skills": len(SKILLS_ALLOWED),
        "today":        date.today().isoformat(),
        **stats,
    })


@app.get("/chat", response_class=HTMLResponse)
def page_chat(request: Request):
    profile    = load_profile()
    focus      = load_focus()
    skills     = load_skills()
    skill_names = sorted(s["name"] for s in skills)
    return templates.TemplateResponse("chat.html", {
        "request":     request,
        "active":      "chat",
        "profile":     profile,
        "focus":       focus,
        "skill_names": skill_names,
    })


@app.get("/api/skills")
def api_skills_list():
    """Return skills list as JSON for autocomplete."""
    return [{"name": s["name"], "description": s["description"]} for s in load_skills()]


@app.get("/skills", response_class=HTMLResponse)
def page_skills(request: Request):
    skills = load_skills()
    skills_by_name = {s["name"]: s for s in skills}
    return templates.TemplateResponse("skills.html", {
        "request":        request,
        "active":         "skills",
        "skills":         skills,
        "skills_by_name": skills_by_name,
        "categories":     SKILL_CATEGORIES,
        "hints":          SKILL_HINTS,
    })


@app.get("/notes", response_class=HTMLResponse)
def page_notes(request: Request):
    from datetime import date
    profile = load_profile()
    notes   = load_notes()
    return templates.TemplateResponse("notes.html", {
        "request": request,
        "active":  "notes",
        "profile": profile,
        "notes":   notes,
        "today":   date.today().isoformat(),
    })


@app.get("/routines", response_class=HTMLResponse)
def page_routines(request: Request):
    from datetime import date as _date
    profile  = load_profile()
    routines = _enrich_routines(load_routines())
    return templates.TemplateResponse("routines.html", {
        "request":  request,
        "active":   "routines",
        "profile":  profile,
        "routines": routines,
        "today":    _date.today().isoformat(),
    })


@app.get("/workspace", response_class=HTMLResponse)
def page_workspace(request: Request, folder: str = ""):
    profile   = load_profile()
    workspace = REPO_ROOT / "workspace"
    from datetime import datetime as _dt

    _SECTION_META = {
        "reports":           ("📊", "Routine & cron run reports",        None),
        "generated-tests":   ("📝", "AI-generated test case documents",   "/runs"),
        "docs":              ("📂", "Imported test docs from SharePoint",  None),
        "bruno-collections": ("🔌", "Bruno API test collections",          "/bruno"),
        "test-results":      ("🧪", "Logged test run results (JSON)",      "/runs"),
        "backups":           ("💾", "Catalog and knowledge backups",        None),
        "cron-output":       ("⏱", "Scheduled job output files",           None),
    }

    def _fmt_size(n: int) -> str:
        if n < 1024:      return f"{n} B"
        if n < 1048576:   return f"{n//1024} KB"
        return f"{n/1048576:.1f} MB"

    def _fmt_time(ts: float) -> str:
        try:
            return _dt.fromtimestamp(ts).strftime("%b %d, %H:%M")
        except Exception:
            return ""

    def _ext_badge(ext: str):
        palette = {
            "md":   ("#f0fdf4", "#166534"),
            "json": ("#fef9c3", "#854d0e"),
            "docx": ("#e8f0fe", "#1a56db"),
            "bru":  ("#fdf2f8", "#9d174d"),
            "xlsx": ("#ecfdf5", "#065f46"),
            "pdf":  ("#fff7ed", "#9a3412"),
            "txt":  ("var(--surface-2)", "var(--text-3)"),
        }
        bg, col = palette.get(ext, ("var(--surface-2)", "var(--text-3)"))
        return bg, col

    def _file_icon(ext: str, is_dir: bool = False) -> str:
        if is_dir: return "📁"
        return {"md": "📝", "json": "📋", "docx": "📄", "bru": "🔧",
                "xlsx": "📊", "pdf": "📕", "txt": "📎"}.get(ext, "📎")

    def _is_previewable(ext: str) -> bool:
        return ext in ("md", "json", "txt", "log", "bru", "docx", "pdf")

    def _is_downloadable(ext: str) -> bool:
        return ext in ("docx", "pdf", "xlsx", "bru", "json", "md", "txt")

    if not folder:
        # ── ROOT VIEW ──
        sections = []
        if workspace.exists():
            for item in sorted(workspace.iterdir()):
                if item.name.startswith(".") or not item.is_dir():
                    continue
                files_in = [f for f in item.rglob("*") if f.is_file() and not f.name.startswith(".")]
                count  = len(files_in)
                latest = ""
                if files_in:
                    newest = max(files_in, key=lambda f: f.stat().st_mtime)
                    latest = _fmt_time(newest.stat().st_mtime)
                icon, desc, _ = _SECTION_META.get(item.name, ("📁", item.name, None))
                sections.append({
                    "folder": item.name,
                    "name":   item.name.replace("-", " ").title(),
                    "icon":   icon,
                    "desc":   desc,
                    "count":  count,
                    "latest": latest,
                })

        # Recent files across all workspace (newest 8)
        recent_files = []
        if workspace.exists():
            all_files = []
            for f in workspace.rglob("*"):
                if f.is_file() and not f.name.startswith("."):
                    try:
                        all_files.append((f.stat().st_mtime, f))
                    except OSError:
                        pass
            all_files.sort(reverse=True)
            for _, f in all_files[:8]:
                rel   = f.relative_to(workspace)
                parts = rel.parts
                ext   = f.suffix.lstrip(".").lower()
                recent_files.append({
                    "name":         f.name,
                    "path":         str(rel),
                    "folder":       parts[0] if len(parts) > 1 else "",
                    "folder_label": parts[0].replace("-", " ").title() if len(parts) > 1 else "workspace",
                    "icon":         _file_icon(ext),
                    "size":         _fmt_size(f.stat().st_size),
                    "mtime":        _fmt_time(f.stat().st_mtime),
                    "downloadable": _is_downloadable(ext),
                    "preview":      _is_previewable(ext),
                })

        total_files = sum(s["count"] for s in sections)
        total_bytes = 0
        if workspace.exists():
            for f in workspace.rglob("*"):
                if f.is_file():
                    try: total_bytes += f.stat().st_size
                    except OSError: pass

        return templates.TemplateResponse("workspace.html", {
            "request":      request,
            "active":       "workspace",
            "profile":      profile,
            "folder":       "",
            "sections":     sections,
            "recent_files": recent_files,
            "breadcrumbs":  [],
            "entries":      [],
            "total_files":  total_files,
            "total_size":   _fmt_size(total_bytes),
        })

    # ── FOLDER VIEW ──
    current_path = (workspace / folder).resolve()
    if not str(current_path).startswith(str(workspace.resolve())) or not current_path.is_dir():
        current_path = workspace
        folder = ""

    entries = []
    for item in sorted(current_path.iterdir(), key=lambda x: (x.is_file(), x.name.lower())):
        if item.name.startswith("."):
            continue
        if item.is_dir():
            count = sum(1 for _ in item.rglob("*") if _.is_file())
            rel   = str(item.relative_to(workspace))
            entries.append({
                "type": "dir",
                "name": item.name,
                "href": rel,
                "icon": "📁",
                "ext":  "",
                "size": f"{count} items",
                "mtime": _fmt_time(item.stat().st_mtime),
                "badge_bg": "var(--surface-2)",
                "badge_color": "var(--accent)",
                "downloadable": False,
                "preview": False,
                "path": "",
                "desc": "",
            })
        else:
            ext  = item.suffix.lstrip(".").lower()
            rel  = str(item.relative_to(workspace))
            stat = item.stat()
            bg, col = _ext_badge(ext)
            entries.append({
                "type": "file",
                "name": item.name,
                "href": rel,
                "path": rel,
                "icon": _file_icon(ext),
                "ext":  ext or "file",
                "size": _fmt_size(stat.st_size),
                "mtime": _fmt_time(stat.st_mtime),
                "badge_bg": bg,
                "badge_color": col,
                "downloadable": _is_downloadable(ext),
                "preview": _is_previewable(ext),
                "desc": "",
            })

    # Build breadcrumbs
    parts = folder.split("/")
    breadcrumbs = []
    for i, p in enumerate(parts):
        breadcrumbs.append({"label": p.replace("-", " ").title(), "path": "/".join(parts[:i+1])})

    total_files = sum(1 for e in entries if e["type"] == "file")
    total_bytes = sum(
        item.stat().st_size
        for item in current_path.iterdir()
        if item.is_file() and not item.name.startswith(".")
    )

    return templates.TemplateResponse("workspace.html", {
        "request":      request,
        "active":       "workspace",
        "profile":      profile,
        "folder":       folder,
        "sections":     [],
        "recent_files": [],
        "breadcrumbs":  breadcrumbs,
        "entries":      entries,
        "total_files":  total_files,
        "total_size":   _fmt_size(total_bytes),
    })


# ── Placeholder routes — Planning & Reporting ─────────────────────────────────
def _placeholder(request: Request, title: str, active: str, skill: str, description: str) -> HTMLResponse:
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><title>{title} — QE Test Suite</title>
<link rel="stylesheet" href="/static/style.css"></head>
<body><div style="display:flex;align-items:center;justify-content:center;min-height:100vh;background:var(--bg)">
<div class="card" style="max-width:480px;width:100%;text-align:center;padding:40px 32px">
  <div style="font-size:40px;margin-bottom:16px">🚧</div>
  <h2 style="margin:0 0 8px;font-size:20px">{title}</h2>
  <p style="color:var(--text-2);font-size:13px;margin:0 0 20px">{description}</p>
  <a href="/chat?msg=%2F{skill}" class="btn btn-primary">Run /{skill}</a>
  <a href="/" class="btn btn-secondary" style="margin-left:8px">← Dashboard</a>
</div>
</div></body></html>"""
    return HTMLResponse(content=html)




@app.get("/settings", response_class=HTMLResponse)
def page_settings(request: Request):
    profile = load_profile()
    return templates.TemplateResponse("settings.html", {
        "request": request, "active": "settings", "profile": profile
    })


@app.get("/mcp-health", response_class=HTMLResponse)
def page_mcp_health(request: Request):
    return templates.TemplateResponse("mcp_health.html", {
        "request": request, "active": "mcp-health",
    })


# ── QE-specific routes ────────────────────────────────────────────────────────

def _load_last_runs() -> dict[str, dict]:
    """Return {test_id: latest_run_dict} from workspace/test-results/."""
    results_dir = REPO_ROOT / "workspace" / "test-results"
    latest: dict[str, dict] = {}
    if not results_dir.exists():
        return latest
    for jf in sorted(results_dir.rglob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            tid = data.get("test_id", "")
            if not tid or tid in latest:
                continue
            steps = data.get("steps", [])
            passed  = sum(1 for s in steps if s.get("result") == "PASS")
            failed  = sum(1 for s in steps if s.get("result") == "FAIL")
            total   = len(steps)
            overall = "PASS" if total and failed == 0 else ("FAIL" if failed else "")
            data["pass_rate"] = round(passed / total * 100) if total else 0
            data["overall"]   = overall
            latest[tid] = data
        except Exception:
            continue
    return latest


def _load_catalog_entries() -> list[dict]:
    """Parse shared-catalog.md summary table into a list of entry dicts."""
    catalog_file = REPO_ROOT / ".claude" / "catalog" / "catalog.md"
    if not catalog_file.exists():
        return []
    last_runs = _load_last_runs()
    entries = []
    in_table = False
    for line in catalog_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if s.startswith("| Test ID"):
            in_table = True
            continue
        if in_table and s.startswith("|---"):
            continue
        if in_table and s.startswith("|"):
            cols = [c.strip() for c in s.split("|") if c.strip()]
            if len(cols) < 5:
                continue
            test_id     = cols[0]
            app         = cols[1]
            scenarios   = cols[2]
            steps       = cols[3]
            role        = cols[4]
            date        = cols[5] if len(cols) > 5 else ""
            source_file = cols[6] if len(cols) > 6 else ""
            folder      = cols[7] if len(cols) > 7 else ""
            doc_folder  = folder.rstrip("/") if folder else "docs"
            # resolve doc_exists
            ws_subdir = "generated-tests" if doc_folder == "generated-tests" else "docs"
            doc_path  = REPO_ROOT / "workspace" / ws_subdir / source_file
            # derive order types from test_id
            ots = [ot for ot in _ORDER_TYPES if ot in test_id]
            entries.append({
                "test_id":         test_id,
                "app":             app,
                "scenarios":       scenarios,
                "steps":           steps,
                "role_normalized": role,
                "order_types":     ots,
                "date":            date,
                "source_file":     source_file,
                "doc_folder":      doc_folder,
                "doc_exists":      bool(source_file and doc_path.exists()),
                "scenario_list":   [],
                "last_run":        last_runs.get(test_id, {}),
            })
        elif in_table and not s.startswith("|"):
            in_table = False
    return entries


def _load_run_data() -> dict:
    """Load all test run JSON files and compute stats."""
    results_dir = REPO_ROOT / "workspace" / "test-results"
    runs: list[dict] = []
    if results_dir.exists():
        for jf in sorted(results_dir.rglob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
            try:
                data = json.loads(jf.read_text(encoding="utf-8"))
                steps = data.get("steps", [])
                passed = sum(1 for s in steps if s.get("result") == "PASS")
                failed = sum(1 for s in steps if s.get("result") == "FAIL")
                skipped = sum(1 for s in steps if s.get("result") not in ("PASS", "FAIL"))
                total = len(steps)
                data["pass_rate"] = round(passed / total * 100) if total else 0
                data["s"] = {"pass": passed, "fail": failed, "skip": skipped}
                runs.append(data)
            except Exception:
                continue

    total_runs = len(runs)
    overall_pass = 0
    if runs:
        overall_pass = round(sum(r["pass_rate"] for r in runs) / total_runs)

    # Top failures: steps that failed across runs
    top_failures: list[dict] = []
    seen: set[str] = set()
    for r in runs:
        for s in r.get("steps", []):
            if s.get("result") == "FAIL":
                key = f"{r.get('test_id','?')}-{s.get('step_num','?')}"
                if key not in seen:
                    seen.add(key)
                    top_failures.append({"test_id": r.get("test_id", "?"), "step": s.get("description", "?")})

    # Trend: last 30 runs as (date, pass_rate) for sparkline
    trend = [{"date": r.get("run_date", ""), "pass_rate": r["pass_rate"]} for r in runs[:30]][::-1]

    return {
        "runs": runs,
        "stats": {
            "total_runs":   total_runs,
            "pass_rate":    overall_pass,
            "top_failures": top_failures[:10],
        },
        "trend": trend,
    }


def _load_defects() -> list[dict]:
    """Load defect JSON files from workspace/test-results/defects/.

    Supports the new structured format (defect_id, run_id, step_num, ii_id, ii_status)
    and falls back gracefully for older draft files with minimal fields.
    """
    defects_dir = REPO_ROOT / "workspace" / "test-results" / "defects"
    defects: list[dict] = []
    if not defects_dir.exists():
        return defects
    today = datetime.date.today()
    for jf in sorted(defects_dir.rglob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            d = json.loads(jf.read_text(encoding="utf-8"))
            # Normalise field names — old files may use 'step' instead of 'step_num'
            if "step_num" not in d and "step" in d:
                d["step_num"] = d["step"]
            # Ensure II fields exist for template rendering
            d.setdefault("ii_id", "")
            d.setdefault("ii_status", "")
            d.setdefault("run_id", "")
            d.setdefault("jira_key", "")
            d.setdefault("status", "open")
            # Compute age
            raw_date = d.get("date", "")
            age_days = 0
            try:
                if raw_date:
                    if "-" in raw_date:
                        dt = datetime.date.fromisoformat(raw_date[:10])
                    else:
                        parts = raw_date.split(".")
                        dt = datetime.date(int(parts[2]), int(parts[1]), int(parts[0]))
                    age_days = (today - dt).days
            except Exception:
                pass
            d["age_days"] = age_days
            d["age_status"] = "critical" if age_days > 5 else ("stale" if age_days >= 2 else "fresh")
            defects.append(d)
        except Exception:
            continue
    # Sort: critical first, then stale, then fresh; within group by age desc
    order = {"critical": 0, "stale": 1, "fresh": 2}
    defects.sort(key=lambda x: (order.get(x.get("age_status", "fresh"), 2), -x.get("age_days", 0)))
    return defects


def _load_fail_index() -> dict[str, int]:
    """Return mapping of test_id → count of runs with any FAIL step."""
    results_dir = REPO_ROOT / "workspace" / "test-results"
    index: dict[str, int] = {}
    if not results_dir.exists():
        return index
    for jf in results_dir.rglob("*.json"):
        # Skip defects sub-dir
        if "defects" in jf.parts:
            continue
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            tid = data.get("test_id", "")
            if not tid:
                continue
            has_fail = any(s.get("result") == "FAIL" for s in data.get("steps", []))
            if has_fail:
                index[tid] = index.get(tid, 0) + 1
        except Exception:
            continue
    return index


def _run_by_id(run_id: str) -> dict | None:
    """Find a test run by run_id field or filename stem."""
    results_dir = REPO_ROOT / "workspace" / "test-results"
    if not results_dir.exists():
        return None
    for jf in results_dir.rglob("*.json"):
        if "defects" in jf.parts:
            continue
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            if data.get("run_id") == run_id or jf.stem == run_id:
                steps = data.get("steps", [])
                passed  = sum(1 for s in steps if s.get("result") == "PASS")
                failed  = sum(1 for s in steps if s.get("result") == "FAIL")
                total   = len(steps)
                data["pass_rate"] = round(passed / total * 100) if total else 0
                data["s"] = {"pass": passed, "fail": failed}
                return data
        except Exception:
            continue
    return None


def _find_bru() -> str | None:
    """Locate the bru CLI — shutil.which misses npm-global bins when server PATH is minimal."""
    found = shutil.which("bru")
    if found:
        return found
    candidates = [
        "/opt/homebrew/bin/bru",
        "/usr/local/bin/bru",
        os.path.expanduser("~/.npm-global/bin/bru"),
        os.path.expanduser("~/node_modules/.bin/bru"),
        "/usr/local/lib/node_modules/@usebruno/cli/bin/bru.js",
    ]
    # Also try npm prefix
    try:
        import subprocess as _sp
        prefix = _sp.check_output(["npm", "prefix", "-g"], text=True, timeout=5).strip()
        candidates.append(os.path.join(prefix, "bin", "bru"))
    except Exception:
        pass
    for c in candidates:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def _load_bruno_collections() -> list[dict]:
    """Scan workspace/bruno-collections/ and return collection metadata."""
    bruno_dir = REPO_ROOT / "workspace" / "bruno-collections"
    collections: list[dict] = []
    if not bruno_dir.exists():
        return collections
    for cdir in sorted(bruno_dir.iterdir()):
        if not cdir.is_dir():
            continue
        folders = sorted(d.name for d in cdir.iterdir() if d.is_dir() and d.name != "environments")
        envs_dir = cdir / "environments"
        envs: list[str] = []
        if envs_dir.exists():
            envs = sorted(
                f.stem for f in envs_dir.iterdir()
                if f.suffix == ".bru" and not f.name.startswith(".")
            )
        # Count request .bru files (exclude folder.bru, collection.bru, env files)
        req_count = sum(
            1 for f in cdir.rglob("*.bru")
            if f.name not in ("folder.bru", "collection.bru")
            and "environments" not in f.parts
        )
        collections.append({"name": cdir.name, "folders": folders, "envs": envs, "req_count": req_count})
    return collections


@app.get("/catalog", response_class=HTMLResponse)
def page_catalog(request: Request):
    entries = _load_catalog_entries()
    return templates.TemplateResponse("catalog.html", {
        "request": request, "active": "catalog",
        "profile": load_profile(),
        "entries": entries,
        "order_types": _ORDER_TYPES,
        "roles": _ROLES,
        "role_labels": _ROLE_LABELS,
    })


@app.get("/catalog/{test_id}", response_class=HTMLResponse)
def page_catalog_detail(request: Request, test_id: str):
    entries = _load_catalog_entries()
    entry = next((e for e in entries if e["test_id"] == test_id), None)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"Test case '{test_id}' not found in catalog")
    role_label = _ROLE_LABELS.get(entry["role_normalized"], entry["role_normalized"])
    return templates.TemplateResponse("catalog_detail.html", {
        "request":    request,
        "active":     "catalog",
        "profile":    load_profile(),
        "entry":      entry,
        "role_label": role_label,
        "ot_labels":  _ORDER_TYPES,
    })


@app.get("/coverage", response_class=HTMLResponse)
def page_coverage(request: Request):
    stats = _home_stats()
    cov = stats["cov"]
    # Enrich cov object with extra attrs the coverage template needs
    cov.roles       = _ROLES
    cov.role_labels = _ROLE_LABELS
    cov.order_types = _ORDER_TYPES
    cov.phases      = ["Create", "Release", "Execute", "Confirm", "TECO", "Close"]
    ot_covered   = sum(1 for ot in _ORDER_TYPES if any(cov.grid[ot][r] for r in _ROLES))
    role_covered = sum(1 for r in _ROLES if any(cov.grid[ot][r] for ot in _ORDER_TYPES))
    cov.summary = {
        "ot_covered":   ot_covered,
        "ot_total":     len(_ORDER_TYPES),
        "role_covered": role_covered,
        "role_total":   len(_ROLES),
    }
    # Overlay fail counts per cell
    fail_idx = _load_fail_index()
    cov.fail_counts = {
        ot: {
            role: sum(fail_idx.get(tid, 0) for tid in cov.grid[ot][role])
            for role in _ROLES
        }
        for ot in _ORDER_TYPES
    }
    return templates.TemplateResponse("coverage.html", {
        "request": request, "active": "coverage",
        "profile": load_profile(),
        "cov":     cov,
    })


@app.get("/runs", response_class=HTMLResponse)
def page_runs(request: Request):
    data = _load_run_data()
    return templates.TemplateResponse("runs.html", {
        "request": request, "active": "runs",
        "profile": load_profile(),
        "data":    data,
    })


@app.get("/defects", response_class=HTMLResponse)
def page_defects(request: Request):
    defects = _load_defects()
    return templates.TemplateResponse("defects.html", {
        "request": request, "active": "defects",
        "profile": load_profile(),
        "defects": defects,
    })


@app.get("/bruno", response_class=HTMLResponse)
def page_bruno(request: Request):
    collections = _load_bruno_collections()
    return templates.TemplateResponse("bruno.html", {
        "request":     request, "active": "bruno",
        "profile":     load_profile(),
        "collections": collections,
    })


@app.get("/api/bruno/env")
async def api_bruno_env(collection: str, env: str):
    """Return environment variables for a Bruno collection/env (masks secrets)."""
    col_path = REPO_ROOT / "workspace" / "bruno-collections" / collection / "environments"
    env_file = col_path / f"{env}.bru"
    if not env_file.exists():
        raise HTTPException(404, f"Env file not found: {env}.bru")
    content = env_file.read_text(errors="replace")
    vars_out = {}
    secret_keys = set()
    import re as _re
    # Parse vars:secret [...] list
    secret_block = _re.search(r'vars:secret\s*\[(.*?)\]', content, _re.DOTALL)
    if secret_block:
        for k in _re.findall(r'\b(\w+)\b', secret_block.group(1)):
            secret_keys.add(k)
    # Parse vars { } or vars:env { } block (Bruno uses both formats)
    vars_block = _re.search(r'\bvars(?::[\w\-]+)?\s*\{(.*?)\}', content, _re.DOTALL)
    if vars_block:
        for line in vars_block.group(1).splitlines():
            m = _re.match(r'\s*([A-Za-z0-9_\-]+)\s*:\s*(.*)', line)
            if m:
                key, val = m.group(1), m.group(2).strip()
                vars_out[key] = "••••••••" if key in secret_keys else (val or "(empty)")
    # Add secrets with masked value
    for k in secret_keys:
        if k not in vars_out:
            vars_out[k] = "••••••••"
    return {"collection": collection, "env": env, "vars": vars_out, "secrets": list(secret_keys)}


@app.post("/api/bruno/start")
async def api_bruno_start(
    collection: str,
    folder: str = "",
    env: str = "",
    password: str = "",
):
    """Start a Bruno run and return run_id immediately. Stream via /api/bruno/stream?run_id=..."""
    bruno_dir = REPO_ROOT / "workspace" / "bruno-collections"
    col_path  = bruno_dir / collection
    if not col_path.is_dir():
        raise HTTPException(404, f"Collection '{collection}' not found")

    run_id = str(uuid.uuid4())
    async with _RUNS_LOCK:
        _RUNS[run_id] = _make_run_entry()

    async def _run_bru():
        bru_bin = _find_bru()
        if not bru_bin:
            _RUNS[run_id]["events"].append({
                "type": "error", "message": "bru CLI not found — run: npm install -g @usebruno/cli  (then restart the UI)"
            })
            _RUNS[run_id]["done"] = True
            return

        import tempfile as _tempfile
        json_report = _tempfile.mktemp(suffix=".json", prefix=f"bru_{run_id}_")

        cmd = [bru_bin, "run"]
        if folder and folder != "ALL":
            cmd += [folder]
        if env:
            cmd += ["--env", env]
        if password:
            cmd += ["--env-var", f"API_COM_PWD_0397={password}"]
        cmd += ["--reporter-json", json_report]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=str(col_path),
        )

        def _notify():
            for w in list(_RUNS[run_id]["waiters"]):
                try: w.set()
                except Exception: pass

        async for raw in proc.stdout:
            line = raw.decode("utf-8", errors="replace")
            if line:
                _RUNS[run_id]["events"].append({"type": "text", "text": line})
                _notify()
        await proc.wait()

        # Emit structured JSON report if bru wrote it
        try:
            import json as _json
            with open(json_report) as _f:
                report_data = _json.load(_f)
            _RUNS[run_id]["events"].append({"type": "report", "data": report_data})
            __import__("os").unlink(json_report)
        except Exception:
            pass

        _RUNS[run_id]["events"].append({"type": "done", "exit_code": proc.returncode})
        _RUNS[run_id]["done"] = True
        _notify()

    asyncio.create_task(_run_bru())
    return {"run_id": run_id}


@app.get("/api/bruno/stream")
async def api_bruno_stream(run_id: str, after: int = 0):
    """SSE stream for a Bruno run. Reconnect-safe: pass after=N to replay from event N."""
    if run_id not in _RUNS:
        raise HTTPException(404, "Run not found")

    async def event_stream():
        run = _RUNS[run_id]
        idx = after
        while True:
            while idx < len(run["events"]):
                yield f"data: {json.dumps(run['events'][idx])}\n\n"
                idx += 1
            if run["done"]:
                break
            ev = asyncio.Event()
            run["waiters"].append(ev)
            try:
                await asyncio.wait_for(ev.wait(), timeout=30)
            except asyncio.TimeoutError:
                pass
            finally:
                try: run["waiters"].remove(ev)
                except ValueError: pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/bruno/run")
async def api_bruno_run(
    collection: str,
    folder: str = "",
    env: str = "",
    password: str = "",
):
    """SSE endpoint — streams bru CLI output for a Bruno collection run."""
    bruno_dir = REPO_ROOT / "workspace" / "bruno-collections"
    col_path  = bruno_dir / collection
    if not col_path.is_dir():
        raise HTTPException(404, f"Collection '{collection}' not found")

    run_id = str(uuid.uuid4())
    async with _RUNS_LOCK:
        _RUNS[run_id] = _make_run_entry()

    async def _run_bru():
        bru_bin = _find_bru()
        if not bru_bin:
            _RUNS[run_id]["events"].append({
                "type": "error", "message": "bru CLI not found — run: npm install -g @usebruno/cli  (then restart the UI)"
            })
            _RUNS[run_id]["done"] = True
            return

        cmd = [bru_bin, "run"]
        if folder and folder != "ALL":
            cmd += [folder]
        if env:
            cmd += ["--env", env]
        if password:
            cmd += ["--env-var", f"API_COM_PWD_0397={password}"]
        cmd += ["--reporter-json"]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=str(col_path),
        )
        async for raw in proc.stdout:
            line = raw.decode("utf-8", errors="replace")
            if line:
                _RUNS[run_id]["events"].append({"type": "text", "text": line})
                for w in _RUNS[run_id]["waiters"]:
                    try: w.set()
                    except Exception: pass
        await proc.wait()
        _RUNS[run_id]["events"].append({"type": "done", "exit_code": proc.returncode})
        _RUNS[run_id]["done"] = True

    asyncio.create_task(_run_bru())

    async def event_stream():
        run = _RUNS[run_id]
        idx = 0
        while True:
            while idx < len(run["events"]):
                yield f"data: {json.dumps(run['events'][idx])}\n\n"
                idx += 1
            if run["done"]:
                break
            ev = asyncio.Event()
            run["waiters"].append(ev)
            try:
                await asyncio.wait_for(ev.wait(), timeout=30)
            except asyncio.TimeoutError:
                pass
            finally:
                try: run["waiters"].remove(ev)
                except ValueError: pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/generate", response_class=HTMLResponse)
def page_generate(request: Request):
    return templates.TemplateResponse("generate.html", {
        "request":     request, "active": "generate",
        "profile":     load_profile(),
        "order_types": _ORDER_TYPES,
        "roles":       _ROLES,
        "role_labels": _ROLE_LABELS,
    })


@app.get("/e2e", response_class=HTMLResponse)
def page_e2e(request: Request):
    return templates.TemplateResponse("e2e.html", {
        "request":     request, "active": "e2e",
        "profile":     load_profile(),
        "order_types": _ORDER_TYPES,
        "roles":       _ROLES,
        "role_labels": _ROLE_LABELS,
    })


@app.get("/log", response_class=HTMLResponse)
def page_log(request: Request):
    entries = _load_catalog_entries()
    return templates.TemplateResponse("log.html", {
        "request": request, "active": "log",
        "profile": load_profile(),
        "entries": entries,
    })


@app.post("/api/profile/update")
async def api_profile_update(body: dict):
    """Update editable profile fields."""
    current = load_profile()
    for k, v in body.items():
        if v is not None:
            current[k] = v
    # Auto-derive first_name from name whenever name is updated
    if "name" in body and body["name"]:
        current["first_name"] = body["name"].split()[0]
    PROFILE_FILE.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True}


def _teams_token_dir() -> Path:
    """Resolve the token store directory used by teams-mcp / auth-mcp.
    Reads AUTH_COOKIE_DIR from the teams-mcp MCP config in ~/.claude/settings.json.
    Falls back to ~/.auth-mcp if not configured.
    """
    settings_file = Path.home() / ".claude" / "settings.json"
    try:
        cfg = json.loads(settings_file.read_text())
        teams_env = cfg.get("mcpServers", {}).get("teams-mcp", {}).get("env", {})
        if "AUTH_COOKIE_DIR" in teams_env:
            return Path(teams_env["AUTH_COOKIE_DIR"])
    except Exception:
        pass
    return Path.home() / ".auth-mcp"


def _graph_token(token_dir: Path):
    """Return a valid Graph API access token string, or None."""
    import time
    tokens_file = token_dir / "sap_tokens.json"
    if not tokens_file.exists():
        return None
    try:
        data = json.loads(tokens_file.read_text())
        now = time.time()
        for t in data.get("tokens", []):
            if t.get("audience", "").lower() == "https://graph.microsoft.com":
                if t.get("expiresAt", 0) > now + 300:
                    return t.get("token") or t.get("accessToken")
    except Exception:
        pass
    return None


@app.get("/api/profile/validate-identity")
async def api_validate_identity():
    """Validate identity via Microsoft Graph /me. Caches result in profile. Always returns 200."""
    current = load_profile()

    # Return cached verified state — skip Graph call
    if current.get("identity_verified") and current.get("identity_verified_at"):
        return {
            "verified": True, "cached": True,
            "name":     current.get("name", ""),
            "user_id": current.get("user_id", ""),
            "email":    current.get("email", ""),
        }

    token_dir   = _teams_token_dir()
    graph_token = _graph_token(token_dir)

    if not graph_token:
        reason = "no_token_file" if not (token_dir / "sap_tokens.json").exists() else "token_expired"
        return {"verified": False, "reason": reason}

    try:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.get(
                "https://graph.microsoft.com/v1.0/me"
                "?$select=displayName,givenName,mail,userPrincipalName,mailNickname,jobTitle,department",
                headers={"Authorization": f"Bearer {graph_token}"},
            )
            resp.raise_for_status()
            me = resp.json()
    except Exception:
        return {"verified": False, "reason": "graph_unreachable"}

    mail_nickname = me.get("mailNickname", "")
    user_id = mail_nickname if re.match(r"^[Ii]\d{6}", mail_nickname) else current.get("user_id", "")

    result = {
        "verified":   True,
        "cached":     False,
        "name":       me.get("displayName", "") or current.get("name", ""),
        "first_name": me.get("givenName", "") or current.get("first_name", ""),
        "user_id":   user_id,
        "email":      me.get("mail") or me.get("userPrincipalName", "") or current.get("email", ""),
        "job_title":  me.get("jobTitle", ""),
        "department": me.get("department", ""),
    }

    # Persist verification state + identity to profile
    from datetime import date
    current.update({
        "identity_verified":    True,
        "identity_verified_at": str(date.today()),
        "name":       result["name"],
        "first_name": result["first_name"],
        "user_id":   result["user_id"],
        "email":      result["email"],
    })
    PROFILE_FILE.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


@app.post("/api/profile/clear-verification")
async def api_clear_verification():
    """Clear cached identity verification so next GET /validate-identity re-checks Graph."""
    current = load_profile()
    current.pop("identity_verified", None)
    current.pop("identity_verified_at", None)
    PROFILE_FILE.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True}


@app.post("/api/profile/auth-teams")
async def api_auth_teams():
    """
    Trigger SAP SSO authentication for Teams via auth-mcp.
    Opens a browser window for SAP SSO, polls until a valid Graph token lands.
    Always returns 200: {"ok": true} on success, {"ok": false, "reason": ...} otherwise.
    """
    import shutil

    settings_file = Path.home() / ".claude" / "settings.json"
    auth_mcp_bin  = None

    # Resolve auth-mcp bin/dist path from settings.json
    try:
        cfg = json.loads(settings_file.read_text())
        args = cfg.get("mcpServers", {}).get("auth-mcp", {}).get("args", [])
        if args:
            auth_mcp_bin = Path(args[0])
    except Exception:
        pass

    # Fallback: well-known path
    if not auth_mcp_bin or not auth_mcp_bin.exists():
        fallback = Path("/Users/owner/Documents/Area/WorkSpace/VScode/MCP/auth-mcp/bin/auth-mcp.js")
        if fallback.exists():
            auth_mcp_bin = fallback

    if not auth_mcp_bin or not auth_mcp_bin.exists():
        return {"ok": False, "reason": "auth-mcp not found — run /mcp-setup first"}

    node = shutil.which("node")
    if not node:
        return {"ok": False, "reason": "node not found in PATH"}

    token_dir  = _teams_token_dir()
    token_dir.mkdir(parents=True, exist_ok=True)
    tokens_file = token_dir / "sap_tokens.json"
    pre_mtime   = tokens_file.stat().st_mtime if tokens_file.exists() else 0

    # browser-hybrid-auth.js sits in dist/ next to the bin's parent dist/index.js
    # bin/ is sibling of dist/, so: bin/../dist/browser-hybrid-auth.js
    browser_auth_js = auth_mcp_bin.parent.parent / "dist" / "browser-hybrid-auth.js"
    if not browser_auth_js.exists():
        return {"ok": False, "reason": f"browser-hybrid-auth.js not found at {browser_auth_js}"}

    auth_script = f"""
import {{ SAP_BrowserHybridAuth }} from '{browser_auth_js}';
const auth = new SAP_BrowserHybridAuth(
  'https://teams.cloud.microsoft/v2/',
  '{str(token_dir)}'
);
await auth.initialize();
const ok = await auth.authenticateWithHybridMode();
process.exit(ok ? 0 : 1);
"""
    tmp_script = Path("/tmp/_eam_teams_auth.mjs")
    tmp_script.write_text(auth_script)

    try:
        proc = await asyncio.create_subprocess_exec(
            node, str(tmp_script),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            await asyncio.wait_for(proc.wait(), timeout=120)
        except asyncio.TimeoutError:
            proc.kill()
            return {"ok": False, "reason": "Authentication timed out (120 s)"}

        if proc.returncode != 0:
            stderr = (await proc.stderr.read()).decode(errors="replace")
            return {"ok": False, "reason": f"Auth failed: {stderr[:300]}"}

    except Exception as e:
        return {"ok": False, "reason": str(e)}
    finally:
        tmp_script.unlink(missing_ok=True)

    # Poll up to 10 s for a fresh Graph token
    import time as _t
    for _ in range(10):
        if tokens_file.exists() and tokens_file.stat().st_mtime > pre_mtime:
            token = _graph_token(token_dir)
            if token:
                return {"ok": True}
        await asyncio.sleep(1)

    return {"ok": False, "reason": "Tokens not written after authentication"}


# ── Profile completeness guard ────────────────────────────────────────────────
_PROFILE_REQUIRED = {"name", "user_id", "email", "team"}

def _profile_ready() -> bool:
    """Return True if the minimum required profile fields are set."""
    p = load_profile()
    return all(p.get(k) for k in _PROFILE_REQUIRED)


# ── Chat API — run-registry based (subprocess survives navigation) ────────────
@app.post("/api/chat/start")
async def api_chat_start(body: dict):
    """Start a Claude run. Returns run_id immediately; subprocess runs in background."""
    if not _profile_ready():
        return {
            "run_id": None,
            "blocked": True,
            "message": "Profile not set up. Please complete /setup-team or visit Settings before running skills.",
        }

    message = (body.get("message") or "").strip()
    if not message:
        raise HTTPException(400, "message required")

    def _qualify(m: re.Match) -> str:
        name = m.group(1)
        return f"/{SKILL_NAMESPACE.get(name, name)}"

    prompt = re.sub(r'^/([a-z][a-z0-9-]*)', _qualify, message)

    run_id = str(uuid.uuid4())
    async with _RUNS_LOCK:
        _RUNS[run_id] = _make_run_entry()

    asyncio.create_task(_spawn_run(run_id, prompt))
    return {"run_id": run_id}


@app.get("/api/chat/stream")
async def api_chat_stream(run_id: str, after: int = 0):
    """SSE stream for a run. ?after=N replays from event N (for reconnect)."""
    if run_id not in _RUNS:
        raise HTTPException(404, "run not found")

    async def event_stream():
        run = _RUNS[run_id]
        idx = after
        yield f"data: {json.dumps({'type': 'start', 'run_id': run_id})}\n\n"
        while True:
            # Emit all buffered events from idx onward
            while idx < len(run["events"]):
                evt = run["events"][idx]
                yield f"id: {idx}\ndata: {json.dumps(evt)}\n\n"
                idx += 1
                if evt.get("type") in ("done", "error"):
                    return
            if run["done"]:
                return
            # Wait for new events
            waiter = asyncio.Event()
            run["waiters"].append(waiter)
            try:
                await asyncio.wait_for(waiter.wait(), timeout=30)
            except asyncio.TimeoutError:
                yield f"data: {json.dumps({'type': 'ping'})}\n\n"
            finally:
                try:
                    run["waiters"].remove(waiter)
                except ValueError:
                    pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Skill runner — also run-registry based ────────────────────────────────────
@app.post("/api/skill/start")
async def skill_start(body: dict):
    """Start a skill run. Returns run_id immediately."""
    if not _profile_ready():
        return {
            "run_id": None,
            "blocked": True,
            "message": "Profile not set up. Please complete /setup-team or visit Settings before running skills.",
        }

    skill = (body.get("skill") or "").strip()
    args  = (body.get("args")  or "").strip()
    if skill not in SKILLS_ALLOWED:
        raise HTTPException(400, f"Skill '{skill}' not in allowed list")

    qualified = SKILL_NAMESPACE.get(skill, skill)
    prompt = f"/{qualified} {args}".strip()

    run_id = str(uuid.uuid4())
    async with _RUNS_LOCK:
        _RUNS[run_id] = _make_run_entry()

    asyncio.create_task(_spawn_run(run_id, prompt))
    return {"run_id": run_id}


# ── Legacy SSE endpoints (kept for skills page compatibility) ─────────────────
@app.get("/api/skill/run")
async def skill_run(skill: str, args: str = ""):
    if skill not in SKILLS_ALLOWED:
        raise HTTPException(400, f"Skill '{skill}' not in allowed list")
    qualified = SKILL_NAMESPACE.get(skill, skill)
    prompt = f"/{qualified} {args}".strip()
    run_id = str(uuid.uuid4())
    async with _RUNS_LOCK:
        _RUNS[run_id] = _make_run_entry()
    asyncio.create_task(_spawn_run(run_id, prompt))

    async def event_stream():
        run = _RUNS[run_id]
        idx = 0
        yield f"data: {json.dumps({'type': 'start', 'skill': skill})}\n\n"
        while True:
            while idx < len(run["events"]):
                evt = run["events"][idx]; idx += 1
                yield f"data: {json.dumps(evt)}\n\n"
                if evt.get("type") in ("done", "error"):
                    return
            if run["done"]: return
            waiter = asyncio.Event()
            run["waiters"].append(waiter)
            try:
                await asyncio.wait_for(waiter.wait(), timeout=30)
            except asyncio.TimeoutError:
                yield f"data: {json.dumps({'type': 'ping'})}\n\n"
            finally:
                try: run["waiters"].remove(waiter)
                except ValueError: pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Profile / Focus / Notes APIs ─────────────────────────────────────────────
@app.get("/api/profile")
def api_profile():
    return load_profile()


@app.get("/api/focus")
def api_focus():
    return load_focus()


@app.delete("/api/focus")
def api_focus_clear():
    """Clear the active session focus."""
    if FOCUS_FILE.exists():
        FOCUS_FILE.unlink()
    return {"cleared": True}


NOTES_HTML_FILE = REPO_ROOT / "workspace" / "notes-html.local.json"


def _load_notes_html() -> dict:
    if NOTES_HTML_FILE.exists():
        try:
            return json.loads(NOTES_HTML_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_notes_html(store: dict):
    NOTES_HTML_FILE.parent.mkdir(parents=True, exist_ok=True)
    NOTES_HTML_FILE.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")


@app.get("/api/notes")
def api_notes():
    notes = load_notes()
    html_store = _load_notes_html()
    for n in notes:
        key = f"{n['date']} {n['time']} — {n['text'][:40]}"
        n["html"] = html_store.get(key, "")
    return notes


@app.post("/api/notes")
async def api_notes_add(request: Request):
    from datetime import datetime
    body = await request.json()
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text required")
    html = (body.get("html") or "").strip()
    due  = (body.get("due") or "").strip()
    now  = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H:%M")
    due_part = f" due:{due}" if due else ""
    # Flatten multiline text to single line for the .md format
    flat_text = " ".join(text.splitlines())
    line = f"- [ ] {date_str} {time_str}{due_part} — {flat_text}\n"
    NOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with NOTES_FILE.open("a", encoding="utf-8") as f:
        f.write(line)
    # Store rich HTML in sidecar
    if html:
        store = _load_notes_html()
        key = f"{date_str} {time_str} — {flat_text[:40]}"
        store[key] = html
        _save_notes_html(store)
    return {"ok": True}


@app.patch("/api/notes/{index}")
async def api_notes_toggle(index: int, request: Request):
    body = await request.json()
    done = bool(body.get("done", False))
    notes = load_notes()
    if index < 0 or index >= len(notes):
        raise HTTPException(status_code=404, detail="note not found")
    lines = NOTES_FILE.read_text(encoding="utf-8").splitlines(keepends=True)
    target_raw = notes[index]["raw"]
    for i, line in enumerate(lines):
        if line.rstrip("\n") == target_raw.rstrip("\n"):
            lines[i] = line.replace("- [ ]", "- [x]", 1) if done else line.replace("- [x]", "- [ ]", 1)
            break
    NOTES_FILE.write_text("".join(lines), encoding="utf-8")
    return {"ok": True}


@app.delete("/api/notes/{index}")
def api_notes_delete(index: int):
    notes = load_notes()
    if index < 0 or index >= len(notes):
        raise HTTPException(status_code=404, detail="note not found")
    target_raw = notes[index]["raw"]
    lines = NOTES_FILE.read_text(encoding="utf-8").splitlines(keepends=True)
    lines = [l for l in lines if l.rstrip("\n") != target_raw.rstrip("\n")]
    NOTES_FILE.write_text("".join(lines), encoding="utf-8")
    return {"ok": True}



# ── MCP health API ────────────────────────────────────────────────────────────
# Probe each MCP server with a minimal one-shot claude -p call.
# Each probe runs a trivial tool invocation; we treat any non-error JSON
# response as "live". Connection closed / timeout → "down".
_MCP_PROBE_PROMPTS: dict[str, str] = {
    "abap-mcp":     "Call abap_quick_search with search_term='AUFK' and max_results=1. Reply with only the word OK.",
    "analytics-mcp":  "Call appedia_search with search='ping' and top=1. Reply with only the word OK.",
    "teams-mcp":      "Call teams_web_my_profile. Reply with only the word OK.",
    "wiki-mcp":     "Call general_search with keyword='ping' and limit=1. Reply with only the word OK.",
    "delivery-mcp":   "Call sirius_get_recent with limit=1. Reply with only the word OK.",
    "auth-mcp":     "Call sap_get_cookie_info. Reply with only the word OK.",
    "jira-mcp":         "Call mcp__jira-mcp__authenticate if needed, otherwise reply OK.",
    "sharepoint-mcp":   "Call sp_list_folder with site_url='https://sap.sharepoint.com' and folder_path='/'. Reply OK.",
    "project-mcp":    "Call cilts_search_items with query='' and limit=1. Reply with only the word OK.",
    "email-scheduler":  "Call list_scheduled_emails and return the count.",
    "figma":            "Return the string 'figma-ok' without calling any tool.",
    "github":           "Return the string 'github-ok' without calling any tool.",
}

async def _probe_server(name: str, timeout: float = 12.0) -> dict:
    """
    Fire a one-shot claude -p probe against a single MCP server.
    Returns {"live": bool, "latency_ms": int|None, "error": str|None}.
    """
    prompt = _MCP_PROBE_PROMPTS.get(name)
    if not prompt:
        return {"live": None, "latency_ms": None, "error": "no probe defined"}

    claude_bin = shutil.which("claude") or "claude"
    start = asyncio.get_event_loop().time()
    try:
        proc = await asyncio.create_subprocess_exec(
            claude_bin,
            "-p",
            "--dangerously-skip-permissions",
            "--output-format", "text",
            "--mcp-config", str(UI_MCP_JSON), "--strict-mcp-config",
            prompt,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(REPO_ROOT),
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        elapsed_ms = int((asyncio.get_event_loop().time() - start) * 1000)
        out = stdout.decode("utf-8", errors="replace").strip()
        err = stderr.decode("utf-8", errors="replace").strip()

        # "Connection closed" in stderr → server not running
        combined = (out + err).lower()
        if "connection closed" in combined or "spawn error" in combined or "enoent" in combined:
            return {"live": False, "latency_ms": elapsed_ms, "error": "Connection closed"}
        if proc.returncode != 0 and not out:
            short_err = err[:120] if err else f"exit {proc.returncode}"
            return {"live": False, "latency_ms": elapsed_ms, "error": short_err}

        return {"live": True, "latency_ms": elapsed_ms, "error": None}
    except asyncio.TimeoutError:
        elapsed_ms = int(timeout * 1000)
        return {"live": False, "latency_ms": elapsed_ms, "error": f"Timeout ({int(timeout)}s)"}
    except Exception as exc:
        return {"live": False, "latency_ms": None, "error": str(exc)[:120]}


@app.get("/api/mcp/health")
async def api_mcp_health(probe: bool = False):
    """
    Return MCP server health.
    ?probe=true  → actually call each server (slow, ~10-15s for all)
    ?probe=false → registered-only check via claude mcp list (fast, default)
    Returns { servers: [{name, configured, registered, live, latency_ms, error}],
              overall: "ok"|"degraded"|"down" }
    """
    mcp_json = REPO_ROOT / ".mcp.json"
    configured: list[str] = []
    if mcp_json.exists():
        try:
            cfg = json.loads(mcp_json.read_text(encoding="utf-8"))
            configured = list(cfg.get("mcpServers", {}).keys())
        except Exception:
            pass

    # Run `claude mcp list` to see registered servers
    try:
        proc = await asyncio.create_subprocess_exec(
            shutil.which("claude") or "claude",
            "mcp", "list",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(REPO_ROOT),
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=8)
        list_output = stdout.decode("utf-8", errors="replace")
    except Exception:
        list_output = ""

    key_servers = {"analytics-mcp", "teams-mcp", "wiki-mcp", "delivery-mcp", "auth-mcp"}
    # Show all configured servers (including figma, github, etc.)
    all_names = sorted(set(configured) | key_servers)

    # Optional: probe each server in parallel
    probe_results: dict[str, dict] = {}
    if probe:
        tasks = {name: _probe_server(name) for name in all_names if name in configured}
        results = await asyncio.gather(*tasks.values(), return_exceptions=True)
        for name, result in zip(tasks.keys(), results):
            if isinstance(result, Exception):
                probe_results[name] = {"live": False, "latency_ms": None, "error": str(result)}
            else:
                probe_results[name] = result

    servers = []
    import time as _time
    now = _time.time()
    for name in all_names:
        in_config  = name in configured
        in_list    = name in list_output
        pr = probe_results.get(name) or _mcp_probe_cache.get(name, {})
        probed_at  = pr.get("probed_at")
        age_s      = int(now - probed_at) if probed_at else None
        rs = _mcp_reconnect.get(name, {})
        servers.append({
            "name":           name,
            "configured":     in_config,
            "registered":     in_list,
            "key":            name in key_servers,
            "live":           pr.get("live"),
            "latency_ms":     pr.get("latency_ms"),
            "error":          pr.get("error"),
            "age_s":          age_s,
            "reconnecting":   pr.get("reconnecting", False),   # connection retry in progress
            "reauthing":      pr.get("reauthing", False),      # auth refresh in progress
            "retry_attempts": rs.get("attempts", 0),
        })

    # Use live probe data if available, fall back to registered count
    any_live_data = any(s["live"] is not None for s in servers if s["key"])
    if any_live_data:
        key_live  = sum(1 for s in servers if s["key"] and s["live"] is True)
    else:
        key_live  = sum(1 for s in servers if s["key"] and s["registered"])
    key_total = sum(1 for s in servers if s["key"])
    overall   = "ok" if key_live == key_total else ("degraded" if key_live > 0 else "down")

    # Enrich server entries with gateway circuit state (if gateway is running)
    gateway_states: dict = {}
    try:
        import httpx as _httpx
        resp = await asyncio.wait_for(
            asyncio.get_event_loop().run_in_executor(
                None, lambda: _httpx.get("http://localhost:8003/health", timeout=1.0)
            ), timeout=2.0,
        )
        if resp.status_code == 200:
            gateway_states = resp.json().get("servers", {})
    except Exception:
        pass

    for s in servers:
        gs = gateway_states.get(s["name"])
        if gs:
            s["circuit"] = gs.get("state", "unknown")
            s["circuit_failures"] = gs.get("failures_in_window", 0)
            s["circuit_open_since"] = gs.get("open_since")

    import time as _time2
    total    = len(servers)
    healthy  = sum(1 for s in servers if s.get("live") is True)
    degraded = sum(1 for s in servers if s.get("live") is False and not s.get("reconnecting"))
    unknown  = sum(1 for s in servers if s.get("live") is None)
    open_cb  = 0  # circuit-open count (gateway enriched)
    retrying = sum(1 for s in servers if s.get("reconnecting"))

    # Normalise overall to DM-Suite shape (HEALTHY/DEGRADED/PARTIAL/UNKNOWN)
    if any_live_data:
        dm_overall = "HEALTHY" if healthy == total else ("DEGRADED" if (degraded + open_cb) > 0 else "PARTIAL")
    else:
        dm_overall = "UNKNOWN"

    # Normalise server state field to DM-Suite shape
    for s in servers:
        if s.get("live") is True:
            s["state"] = "HEALTHY"
        elif s.get("reconnecting"):
            s["state"] = "RETRYING"
            s["retry_attempt"] = s.pop("retry_attempts", 0)
            s["retrying"] = True
        elif s.get("live") is False:
            s["state"] = "DEGRADED"
            s["retrying"] = False
        else:
            s["state"] = "UNKNOWN"
            s["retrying"] = False
        # last_probe as unix timestamp for age calc
        if s.get("age_s") is not None:
            s["last_probe"] = _time2.time() - s["age_s"]

    return {
        "servers":            servers,
        "overall":            dm_overall,
        "total":              total,
        "healthy":            healthy,
        "degraded":           degraded,
        "open":               open_cb,
        "unknown":            unknown,
        "retrying":           retrying,
        "keepalive_interval": MCP_KEEPALIVE_INTERVAL,
        "ts":                 _time2.time(),
        "list_output":        list_output.strip(),
        "probed":             probe,
        "gateway_active":     bool(gateway_states),
    }


@app.post("/api/mcp/retry")
async def api_mcp_retry(body: dict):
    """
    Probe a single MCP server on demand and update the cache.
    Body: { "server": "analytics-mcp" }
    Returns the probe result immediately.
    """
    name = (body.get("server") or "").strip()
    if not name:
        raise HTTPException(400, "server name required")
    result = await _probe_server(name, timeout=15.0)
    import time as _time
    _mcp_probe_cache[name] = {**result, "probed_at": _time.time()}
    return {"server": name, **result}



@app.get("/api/dashboard")
def api_dashboard():
    """Fast dashboard KPI endpoint — scans local workspace files, no Claude call needed."""
    from datetime import date as _date
    import re as _re

    today = _date.today().isoformat()
    reports_dir = REPO_ROOT / "workspace" / "reports"

    # ── Reports today ────────────────────────────────────────────────────────
    reports_today = 0
    today_dir = reports_dir / today
    if today_dir.exists():
        reports_today = len(list(today_dir.glob("*.md"))) + len(list(today_dir.glob("*.txt")))

    # ── Recent reports (last 7 days) ─────────────────────────────────────────
    recent_reports: list[dict] = []
    if reports_dir.exists():
        for d in sorted(reports_dir.iterdir(), reverse=True)[:7]:
            if d.is_dir():
                for f in sorted(d.iterdir(), reverse=True)[:3]:
                    if f.suffix in (".md", ".txt"):
                        recent_reports.append({"date": d.name, "name": f.name, "path": str(f.relative_to(REPO_ROOT))})

    # ── Notes ────────────────────────────────────────────────────────────────
    notes = load_notes()
    open_notes = [n for n in notes if not n.get("done")]
    overdue_notes = [n for n in open_notes if n.get("due") and n["due"] < today]

    # ── Routines ─────────────────────────────────────────────────────────────
    routines = load_routines()
    due_routines = []
    for r in routines:
        schedule = r.get("schedule", "")
        last_run = r.get("last_run", "")
        if not last_run or last_run < today:
            if schedule in ("daily", today) or schedule == "":
                due_routines.append(r.get("label", r.get("skill", "?")))

    # ── Skills ───────────────────────────────────────────────────────────────
    total_skills = len(SKILLS_ALLOWED)

    # ── Workspace files (check for roadmap, backlog, sprint data) ─────────────
    workspace = REPO_ROOT / "workspace"
    roadmap_summary: str | None = None
    backlog_summary: str | None = None
    sprint_summary: str | None = None

    for fname in ("roadmap.md", "roadmap.local.md"):
        f = workspace / fname
        if f.exists():
            lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
            roadmap_summary = next((l.strip() for l in lines if l.strip() and not l.startswith("#")), None)
            break

    for fname in ("backlog.md", "backlog.local.md"):
        f = workspace / fname
        if f.exists():
            text = f.read_text(encoding="utf-8", errors="ignore")
            items = len(_re.findall(r"^[-*]\s+\[.\]", text, _re.M))
            open_items = len(_re.findall(r"^[-*]\s+\[ \]", text, _re.M))
            backlog_summary = f"{open_items} open" if items else None
            break

    for fname in ("sprint.md", "sprint.local.md"):
        f = workspace / fname
        if f.exists():
            lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
            sprint_summary = next((l.strip() for l in lines if l.strip() and not l.startswith("#")), None)
            break

    # ── Focus ─────────────────────────────────────────────────────────────────
    focus = load_focus()

    return {
        "today": today,
        "total_skills": total_skills,
        "reports_today": reports_today,
        "recent_reports": recent_reports[:6],
        "open_notes": len(open_notes),
        "overdue_notes": len(overdue_notes),
        "due_routines": due_routines,
        "roadmap_summary": roadmap_summary,
        "backlog_summary": backlog_summary,
        "sprint_summary": sprint_summary,
        "focus": focus,
        "notes_preview": [{"text": n["text"][:60], "due": n.get("due"), "date": n.get("date")} for n in open_notes[:5]],
    }


@app.get("/api/routines")
def api_routines():
    return _enrich_routines(load_routines())


@app.patch("/api/routines/{routine_id}")
async def api_routine_patch(routine_id: str, body: dict):
    """Update a routine's fields or add a new one."""
    routines = load_routines()
    from datetime import date as _date
    today = _date.today().isoformat()

    if routine_id == "__new__" and "add" in body:
        data = body["add"]
        import uuid as _uuid
        data.setdefault("id", _uuid.uuid4().hex[:8])
        data.setdefault("schedule", "daily")
        data.setdefault("time", "morning")
        data.setdefault("enabled", True)
        data.setdefault("args", "")
        data.setdefault("run_history", [])
        data.setdefault("last_run", None)
        routines.append(data)
        save_routines(routines)
        return {"ok": True, "id": data["id"]}

    idx = next((i for i, r in enumerate(routines) if str(r.get("id","")) == routine_id), None)
    if idx is None:
        raise HTTPException(404, "Routine not found")

    for k, v in body.items():
        routines[idx][k] = v
    save_routines(routines)
    return {"ok": True}


@app.delete("/api/routines/{routine_id}")
def api_routine_delete(routine_id: str):
    routines = load_routines()
    before = len(routines)
    routines = [r for r in routines if str(r.get("id","")) != routine_id]
    if len(routines) == before:
        raise HTTPException(404, "Routine not found")
    save_routines(routines)
    return {"ok": True}


@app.get("/api/routines/{routine_id}/run")
async def api_routine_run(routine_id: str):
    """SSE — run a routine via cron-manager.js --run-now and stream status back."""
    from datetime import date as _date

    routines = load_routines()
    idx = next((i for i, r in enumerate(routines) if str(r.get("id","")) == routine_id), None)
    if idx is None:
        raise HTTPException(404, "Routine not found")
    routine = routines[idx]
    label   = routine.get("label", routine.get("skill", routine_id))
    today   = _date.today().isoformat()

    # First check if this routine has a matching cron job by id
    cron_manager = REPO_ROOT / ".claude" / "scripts" / "cron-manager.js"
    use_cron = cron_manager.exists()

    async def event_stream():
        yield f"data: {json.dumps({'type':'status','text':'Starting ' + label + '…'})}\n\n"

        # Determine if this routine ID exists in cron jobs.json
        # Profile routines (routine-001 etc.) are not in cron jobs — fall through to Path B
        cron_job_ids: set[str] = set()
        if use_cron:
            try:
                cron_jobs_file = REPO_ROOT / ".claude" / "scripts" / "cron" / "jobs.json"
                if cron_jobs_file.exists():
                    cron_jobs_data = json.loads(cron_jobs_file.read_text(encoding="utf-8"))
                    cron_job_ids = {j.get("id","") for j in cron_jobs_data.get("jobs", [])}
            except Exception:
                pass

        if use_cron and routine_id in cron_job_ids:
            # Path A — cron-manager.js --run-now (shared engine + output folder)
            proc = await asyncio.create_subprocess_exec(
                "node", str(cron_manager), "--run-now", routine_id,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=str(REPO_ROOT),
            )
            report_file = None
            async for raw in proc.stdout:
                line = raw.decode("utf-8", errors="replace").rstrip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    t = obj.get("type", "")
                    if t == "done":
                        report_file = obj.get("file")
                        # Update UI routine last_run + run_count from profile side too
                        now_routines = load_routines()
                        now_idx = next((i for i, r in enumerate(now_routines) if str(r.get("id","")) == routine_id), None)
                        if now_idx is not None:
                            history = now_routines[now_idx].get("run_history", [])
                            if today not in history:
                                history.append(today)
                            now_routines[now_idx]["run_history"] = sorted(history)[-30:]
                            now_routines[now_idx]["last_run"] = today
                            now_routines[now_idx]["run_count"] = now_routines[now_idx].get("run_count", 0) + 1
                            save_routines(now_routines)
                        payload = {"type": "done"}
                        if report_file:
                            payload["report"] = report_file
                        yield f"data: {json.dumps(payload)}\n\n"
                    elif t == "error":
                        yield f"data: {json.dumps({'type':'error','message':obj.get('message','Run failed')})}\n\n"
                    else:
                        text = obj.get("text", line)
                        if text.strip():
                            yield f"data: {json.dumps({'type':'status','text':text.strip()[:80]})}\n\n"
                except json.JSONDecodeError:
                    if line.strip():
                        yield f"data: {json.dumps({'type':'status','text':line.strip()[:80]})}\n\n"
                await asyncio.sleep(0)
            await proc.wait()
            if proc.returncode not in (0, None) and report_file is None:
                yield f"data: {json.dumps({'type':'error','message':'Routine exited with code ' + str(proc.returncode)})}\n\n"
        else:
            # Path B — profile routine: invoke via natural language so claude resolves the skill.
            # IMPORTANT: never pass "/skill-name" as a slash command — claude --print rejects it
            # with "Unknown command". Pass the skill name as plain text; CLAUDE.md mapping resolves it.
            skill_name = routine.get("skill", "")
            args       = routine.get("args", "") or ""
            import subprocess as _sp, uuid as _uuid
            run_id = _uuid.uuid4().hex
            msg = f"Run {skill_name}" + (f" {args}" if args else "")
            proc = _sp.Popen(
                ["claude", "--print", "--dangerously-skip-permissions", msg],
                cwd=str(REPO_ROOT),
                stdout=_sp.PIPE, stderr=_sp.PIPE, text=True,
            )
            full_output = []
            for line in proc.stdout:
                full_output.append(line)
                if line.strip():
                    yield f"data: {json.dumps({'type':'status','text':line.strip()[:80]})}\n\n"
                    await asyncio.sleep(0)
            proc.wait()
            if proc.returncode == 0:
                now_routines = load_routines()
                now_idx = next((i for i, r in enumerate(now_routines) if str(r.get("id","")) == routine_id), None)
                if now_idx is not None:
                    history = now_routines[now_idx].get("run_history", [])
                    if today not in history:
                        history.append(today)
                    now_routines[now_idx]["run_history"] = sorted(history)[-30:]
                    now_routines[now_idx]["last_run"] = today
                    now_routines[now_idx]["run_count"] = now_routines[now_idx].get("run_count", 0) + 1
                    save_routines(now_routines)
                output_text = "".join(full_output)
                if output_text.strip():
                    report_dir = REPO_ROOT / "workspace" / "reports" / today
                    report_dir.mkdir(parents=True, exist_ok=True)
                    fname = f"{skill_name.replace('/', '-').replace(' ', '_')}_{run_id[:6]}.md"
                    (report_dir / fname).write_text(output_text, encoding="utf-8")
                    yield f"data: {json.dumps({'type':'done','report':str(report_dir.relative_to(REPO_ROOT)/fname)})}\n\n"
                else:
                    yield f"data: {json.dumps({'type':'done'})}\n\n"
            else:
                err = (proc.stderr.read() or "").strip()[:200]
                yield f"data: {json.dumps({'type':'error','message':err or 'Run failed'})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── /api/run-skill — invoke any allowed skill via SSE ─────────────────────────

# MCP servers required by each skill category (used for pre-check)
_SKILL_MCP_DEPS: dict[str, list[str]] = {
    "sap-query":           ["mcp-abap-adt"],
    "validate-test-data":  ["mcp-abap-adt"],
    "create-test-data":    ["mcp-abap-adt"],
    "sirius-delivery":     ["delivery-mcp"],
    "release-calendar":    ["delivery-mcp"],
    "wiki-search":         ["wiki-mcp"],
    "sharepoint-sync":     ["sharepoint-mcp"],
    "sharepoint-search":   ["sharepoint-mcp"],
    "notify-teams":        ["teams-mcp"],
}

from pydantic import BaseModel

class RunSkillRequest(BaseModel):
    skill: str
    args: str = ""


@app.post("/api/run-skill")
async def api_run_skill(req: RunSkillRequest):
    """
    Invoke a skill and return a run_id for SSE streaming via /api/chat/{run_id}/stream.
    Performs an MCP health pre-check for skills with known server dependencies.
    """
    skill = req.skill.strip()
    if skill not in SKILLS_ALLOWED:
        raise HTTPException(400, f"Skill '{skill}' is not allowed via the UI")

    # MCP pre-check for skills with known server dependencies
    deps = _SKILL_MCP_DEPS.get(skill, [])
    if deps:
        try:
            mcp_health_js = REPO_ROOT / ".claude" / "scripts" / "mcp-health.js"
            if mcp_health_js.exists():
                proc = await asyncio.create_subprocess_exec(
                    "node", str(mcp_health_js),
                    "--ready-all", ",".join(deps),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                    cwd=str(REPO_ROOT),
                )
                stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=8.0)
                if proc.returncode == 2:
                    result = json.loads(stdout.decode()) if stdout else {}
                    raise HTTPException(503, result.get("message", f"MCP servers not ready: {', '.join(deps)}"))
        except HTTPException:
            raise
        except Exception:
            pass  # health check failure is non-blocking — let the skill try

    namespace = SKILL_NAMESPACE.get(skill, skill)
    prompt = f"/{namespace}"
    if req.args.strip():
        prompt = f"{prompt} {req.args.strip()}"

    run_id = uuid.uuid4().hex
    async with _RUNS_LOCK:
        _RUNS[run_id] = _make_run_entry()

    asyncio.create_task(_spawn_run(run_id, prompt))
    return {"run_id": run_id, "skill": skill, "namespace": namespace}


@app.get("/api/mcp/ready")
async def api_mcp_ready():
    """Return MCP health status from mcp-health.js --json. Used by the UI health indicator."""
    mcp_health_js = REPO_ROOT / ".claude" / "scripts" / "mcp-health.js"
    if not mcp_health_js.exists():
        return {"available": False, "reason": "mcp-health.js not found"}
    try:
        proc = await asyncio.create_subprocess_exec(
            "node", str(mcp_health_js), "--json",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            cwd=str(REPO_ROOT),
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10.0)
        data = json.loads(stdout.decode())
        return {"available": True, "report": data}
    except Exception as exc:
        return {"available": False, "reason": str(exc)}


@app.get("/api/workspace/file/{filepath:path}")
def api_workspace_file(filepath: str):
    """Return the text content of a workspace file."""
    target = (REPO_ROOT / "workspace" / filepath).resolve()
    workspace = (REPO_ROOT / "workspace").resolve()
    if not str(target).startswith(str(workspace)):
        raise HTTPException(403, "Access denied")
    if not target.exists() or not target.is_file():
        raise HTTPException(404, "File not found")
    try:
        return {"content": target.read_text(encoding="utf-8"), "name": target.name}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/workspace/preview")
async def api_workspace_preview(url: str, request: Request):
    """Convert a workspace .docx to sanitised HTML for the preview modal."""
    import html as _html
    # url is a /api/workspace/file/... path — resolve to filesystem
    prefix = "/api/workspace/file/"
    if not url.startswith(prefix):
        raise HTTPException(400, "Only /api/workspace/file/ URLs supported")
    filepath = url[len(prefix):]
    target = (REPO_ROOT / "workspace" / filepath).resolve()
    workspace = (REPO_ROOT / "workspace").resolve()
    if not str(target).startswith(str(workspace)):
        raise HTTPException(403, "Access denied")
    if not target.exists():
        raise HTTPException(404, "File not found")
    suffix = target.suffix.lower()
    if suffix == ".docx":
        try:
            import mammoth as _mammoth
            style_map = "\n".join([
                "p[style-name='Heading 1'] => h1:fresh",
                "p[style-name='Heading 2'] => h2:fresh",
                "p[style-name='Heading 3'] => h3:fresh",
                "p[style-name='Heading 4'] => h4:fresh",
                "r[style-name='Strong'] => strong",
                "p[style-name='Table Heading'] => th:fresh",
            ])
            with open(target, "rb") as f:
                result = _mammoth.convert_to_html(f, style_map=style_map)
            return {"html": result.value}
        except ImportError:
            # mammoth not installed — return plain text extraction fallback
            try:
                from docx import Document as _Doc
                doc = _Doc(str(target))
                text = "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())
                return {"html": "<pre style='white-space:pre-wrap'>" + _html.escape(text) + "</pre>"}
            except Exception:
                return {"html": None}
        except Exception as e:
            return {"html": None}
    # For non-docx fall back to content
    try:
        return {"html": None, "content": target.read_text(encoding="utf-8")}
    except Exception:
        raise HTTPException(500, "Could not read file")



def api_workspace_download(filepath: str):
    """Serve a workspace file as a download with proper Content-Disposition."""
    from fastapi.responses import FileResponse
    target    = (REPO_ROOT / "workspace" / filepath).resolve()
    workspace = (REPO_ROOT / "workspace").resolve()
    if not str(target).startswith(str(workspace)):
        raise HTTPException(403, "Access denied")
    if not target.exists() or not target.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(
        path=str(target),
        filename=target.name,
        media_type="application/octet-stream",
    )


# ── Entry point ───────────────────────────────────────────────────────────────

# ── MCP keepalive background task ────────────────────────────────────────────
# Pings each configured MCP server every MCP_KEEPALIVE_INTERVAL seconds so
# that idle server processes don't drop their stdio connection.
MCP_KEEPALIVE_INTERVAL = 4 * 60  # 4 minutes — well within typical idle timeout

# Shared last-probe cache so /api/mcp/health can return live data instantly
# without waiting for a fresh probe every page load.
_mcp_probe_cache: dict[str, dict] = {}  # name → {live, latency_ms, error, probed_at}

# ── MCP keepalive background task ────────────────────────────────────────────
# Pings each configured MCP server every MCP_KEEPALIVE_INTERVAL seconds.
# On failure, classifies the error and either:
#   - connection issue → retries with backoff (30s, 60s, 120s)
#   - auth issue       → triggers sap_authenticate / sp_authenticate automatically
MCP_KEEPALIVE_INTERVAL = 4 * 60  # 4 minutes — well within typical idle timeout

# Shared last-probe cache so /api/mcp/health can return live data instantly
_mcp_probe_cache: dict[str, dict] = {}  # name → {live, latency_ms, error, probed_at}

# Reconnect state per server: tracks retry attempts and next-retry time
_mcp_reconnect: dict[str, dict] = {}  # name → {attempts, next_retry_at, in_reauth}

_AUTH_ERROR_PATTERNS = (
    "auth", "401", "403", "unauthorized", "forbidden",
    "session expired", "cookie", "token expired", "login required",
    "saml", "sso", "unauthenticated", "not logged in",
)
_CONN_ERROR_PATTERNS = (
    "connection closed", "spawn error", "enoent", "timeout",
    "epipe", "broken pipe", "eof", "process exited",
)
_RECONNECT_BACKOFFS = [30, 60, 120]  # seconds between retries


def _classify_probe_error(error: str) -> str:
    """Returns 'auth', 'connection', or 'unknown'."""
    if not error:
        return "unknown"
    el = error.lower()
    if any(p in el for p in _AUTH_ERROR_PATTERNS):
        return "auth"
    if any(p in el for p in _CONN_ERROR_PATTERNS):
        return "connection"
    return "unknown"


async def _attempt_auto_reauth(name: str) -> bool:
    """
    Try to re-authenticate a SAP MCP server automatically.

    Strategy:
    - sharepoint-mcp       → invoke sp_authenticate via claude -p (headless Chrome)
    - all other SAP servers → invoke sap_authenticate via claude -p (headless Chrome)
    - non-SAP (github, figma) → cannot auto-reauth, return False

    The auth-mcp and sharepoint-mcp tools open a headless Chromium window,
    complete SSO automatically if cookies are just expired (common case), and
    write fresh cookies to disk. This works without user interaction in ~80% of
    cases. If SSO requires 2FA or a new password, the visible fallback Chrome
    window opens and the user completes it — the server then retries the probe.
    Returns True if re-auth succeeded (probe passed after), False otherwise.
    """
    import time as _time

    state = _mcp_reconnect.setdefault(name, {"attempts": 0, "next_retry_at": 0, "in_reauth": False})
    if state.get("in_reauth"):
        return False  # already in progress for this server
    state["in_reauth"] = True

    claude_bin = shutil.which("claude") or "claude"

    if name == "sharepoint-mcp":
        prompt = (
            "Call the sp_authenticate tool to refresh the SharePoint session. "
            "Use the default parameters (no extra_urls needed). "
            "Reply with OK when done."
        )
    elif name.startswith("sap-") or name in ("jira-mcp",):
        prompt = (
            "Call the sap_authenticate tool with entry_url='<your-jira-url>' "
            "and store_path='/tmp'. This will refresh expired SAP SSO cookies. "
            "Reply with OK when done."
        )
    else:
        # Non-SAP server — cannot auto-reauth
        state["in_reauth"] = False
        return False

    try:
        proc = await asyncio.create_subprocess_exec(
            claude_bin, "-p",
            "--dangerously-skip-permissions",
            "--output-format", "text",
            "--mcp-config", str(UI_MCP_JSON), "--strict-mcp-config",
            prompt,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(REPO_ROOT),
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=120)
        out = stdout.decode("utf-8", errors="replace").strip().lower()
        # If the tool ran and returned something (even an error), try probing again
        probe = await _probe_server(name, timeout=12.0)
        _mcp_probe_cache[name] = {**probe, "probed_at": _time.time(), "reauthed": True}
        state["in_reauth"] = False
        return probe.get("live", False)
    except Exception:
        state["in_reauth"] = False
        return False


async def _mcp_keepalive_loop() -> None:
    """
    Background loop: probe all configured MCP servers every 4 minutes.
    On failure:
      - connection error → retry with 30s/60s/120s backoff (up to 3 attempts)
      - auth error       → trigger auto-reauth via sap_authenticate / sp_authenticate
    """
    import time as _time
    await asyncio.sleep(10)  # let the server finish startup first

    while True:
        mcp_json = REPO_ROOT / ".mcp.json"
        configured: list[str] = []
        if mcp_json.exists():
            try:
                cfg = json.loads(mcp_json.read_text(encoding="utf-8"))
                configured = list(cfg.get("mcpServers", {}).keys())
            except Exception:
                pass

        if configured:
            probe_names = [n for n in configured if n in _MCP_PROBE_PROMPTS]
            tasks = {name: _probe_server(name, timeout=10.0) for name in probe_names}
            results = await asyncio.gather(*tasks.values(), return_exceptions=True)
            now = _time.time()

            for name, result in zip(tasks.keys(), results):
                prev = _mcp_probe_cache.get(name, {})
                was_live = prev.get("live")

                if isinstance(result, Exception):
                    result = {"live": False, "latency_ms": None, "error": str(result)}

                _mcp_probe_cache[name] = {**result, "probed_at": now}
                is_live = result.get("live", False)
                error   = result.get("error") or ""

                if is_live:
                    # Recovered — clear reconnect state
                    if name in _mcp_reconnect:
                        _mcp_reconnect[name] = {"attempts": 0, "next_retry_at": 0, "in_reauth": False}
                    continue

                # Server is down — classify and respond
                state   = _mcp_reconnect.setdefault(name, {"attempts": 0, "next_retry_at": 0, "in_reauth": False})
                err_cls = _classify_probe_error(error)

                if err_cls == "auth":
                    # Only attempt reauth once per failure cycle (not on every keepalive tick)
                    if not state.get("in_reauth") and state.get("attempts", 0) == 0:
                        state["attempts"] = 1
                        asyncio.create_task(_attempt_auto_reauth(name))

                elif err_cls == "connection":
                    attempts = state.get("attempts", 0)
                    next_retry = state.get("next_retry_at", 0)

                    if attempts < len(_RECONNECT_BACKOFFS) and now >= next_retry:
                        backoff = _RECONNECT_BACKOFFS[attempts]
                        state["attempts"] = attempts + 1
                        state["next_retry_at"] = now + backoff
                        # Fire a retry probe after the backoff delay
                        asyncio.create_task(_retry_after(name, backoff))

                # If was_live → now dead: emit a session warning into the UI
                if was_live is True and not is_live:
                    _mcp_probe_cache[name]["reconnecting"] = (err_cls == "connection")
                    _mcp_probe_cache[name]["reauthing"]    = (err_cls == "auth")

        await asyncio.sleep(MCP_KEEPALIVE_INTERVAL)


async def _retry_after(name: str, delay_s: float) -> None:
    """Wait delay_s seconds then re-probe a server, updating the cache."""
    import time as _time
    await asyncio.sleep(delay_s)
    result = await _probe_server(name, timeout=12.0)
    now = _time.time()
    _mcp_probe_cache[name] = {**result, "probed_at": now}
    if result.get("live"):
        _mcp_reconnect[name] = {"attempts": 0, "next_retry_at": 0, "in_reauth": False}


@app.on_event("startup")
async def _start_keepalive():
    asyncio.create_task(_mcp_keepalive_loop())


# ═══════════════════════════════════════════════════════════════════════════════
# AGENTIC OS ROUTES — ReACT agent, memory panel, audit log
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/agent", response_class=HTMLResponse)
async def agent_page(request: Request):
    """Companion page — natural language input, ReACT trace panel, memory chip."""
    profile = load_profile()
    return templates.TemplateResponse("agent.html", {
        "request": request,
        "active": "agent",
        "profile": profile,
        "agent_available": _AGENT_AVAILABLE and _REACT_AGENT is not None,
    })


@app.post("/api/agent/run")
async def agent_run(request: Request):
    """
    Accept natural language input and route it through the ReACT agent.
    Returns {run_id} — use /api/chat/stream?run_id=X to receive events.
    """
    body = await request.json()
    message = (body.get("message") or "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="message is required")

    profile = load_profile()
    run_id  = str(uuid.uuid4())

    async with _RUNS_LOCK:
        _RUNS[run_id] = _make_run_entry()

    if _AGENT_AVAILABLE and _REACT_AGENT and ReACTAgent.should_use_agent(message):
        # Multi-step / NL task → agent graph
        asyncio.create_task(_REACT_AGENT.run(run_id, message, profile))
    else:
        # Direct skill or short input → existing subprocess path
        asyncio.create_task(_spawn_run(run_id, message))

    return {"run_id": run_id}


@app.post("/api/agent/hitl")
async def agent_hitl(request: Request):
    """
    Resume a paused HITL run by injecting the user's answer.
    Body: {run_id, answer}
    The run's graph state is updated with hitl_answer so execute_node can continue.
    """
    body   = await request.json()
    run_id = (body.get("run_id") or "").strip()
    answer = (body.get("answer") or "").strip()
    if not run_id or not answer:
        raise HTTPException(status_code=400, detail="run_id and answer are required")

    async with _RUNS_LOCK:
        run = _RUNS.get(run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
        if not run.get("hitl_pending"):
            raise HTTPException(status_code=409, detail="Run is not paused waiting for HITL input")
        run["hitl_answer"] = answer
        run["hitl_pending"] = False

    # Signal the agent to resume with the injected answer
    if _AGENT_AVAILABLE and _REACT_AGENT:
        asyncio.create_task(_REACT_AGENT.resume_hitl(run_id, answer))

    return {"ok": True, "run_id": run_id}


@app.get("/api/agent/trace/{run_id}")
async def agent_trace(run_id: str):
    """Return the ReACT trace (Thought/Action/Observation steps) for a run."""
    run = _RUNS.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return {
        "run_id":         run_id,
        "done":           run.get("done", False),
        "plan":           run.get("plan", []),
        "agent_trace":    run.get("agent_trace", []),
        "memory_updates": run.get("memory_updates", []),
    }


@app.get("/api/memory/{user_id}")
async def memory_view(user_id: str):
    """Return the cross-session memory for a user (observations, preferences, patterns)."""
    if not _AGENT_AVAILABLE or _MEMORY_STORE is None:
        return {"user_id": user_id, "observations": [], "preferences": {}, "patterns": []}
    try:
        export = await _MEMORY_STORE.export_user_memory(user_id)
        return export
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/audit")
async def audit_log(limit: int = 100, security_only: bool = False):
    """Return recent audit log entries."""
    if not _AGENT_AVAILABLE or _REACT_AGENT is None:
        return {"entries": []}
    if security_only:
        entries = _REACT_AGENT.get_security_events(limit)
    else:
        entries = _REACT_AGENT.get_audit_tail(limit)
    return {"entries": entries}


# ── Nudge API ─────────────────────────────────────────────────────────────────

@app.get("/api/nudge")
async def api_nudge(intent: str = ""):
    """
    Run nudge-engine.js and return ranked nudges as JSON.
    Optional ?intent=<keyword> — passes intent context to the engine for
    personalised filtering (e.g. 'coverage', 'defect', 'standup').
    """
    nudge_script = REPO_ROOT / ".claude" / "scripts" / "nudge-engine.js"
    if not nudge_script.exists():
        return {"nudges": []}

    cmd = ["node", str(nudge_script), "--json"]
    if intent:
        cmd += ["--intent", intent]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(REPO_ROOT),
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10)
        data = json.loads(stdout.decode("utf-8", errors="replace"))
        return {"nudges": data.get("nudges", [])}
    except Exception as exc:
        return {"nudges": [], "error": str(exc)}


@app.post("/api/nudge/dismiss")
async def api_nudge_dismiss(request: Request):
    """Dismiss a nudge by ID for 24h."""
    body   = await request.json()
    nudge_id = (body.get("id") or "").strip()
    if not nudge_id:
        raise HTTPException(400, "id required")

    nudge_script = REPO_ROOT / ".claude" / "scripts" / "nudge-engine.js"
    if not nudge_script.exists():
        return {"ok": True}

    try:
        proc = await asyncio.create_subprocess_exec(
            "node", str(nudge_script), "--dismiss", nudge_id,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(REPO_ROOT),
        )
        await asyncio.wait_for(proc.communicate(), timeout=5)
    except Exception:
        pass
    return {"ok": True}


# ── Learning API ─────────────────────────────────────────────────────────────

@app.get("/api/learning")
async def api_learning(action: str = "summary"):
    """
    Proxy for struggle-monitor.js.

    ?action=summary  — human-readable stats (default)
    ?action=patterns — full pattern list as JSON
    ?action=contribute-ready — patterns flagged for upstream
    """
    monitor = REPO_ROOT / ".claude" / "scripts" / "struggle-monitor.js"
    if not monitor.exists():
        return {"ok": False, "error": "struggle-monitor.js not found"}

    flag_map = {
        "summary":          ["--summary"],
        "patterns":         ["--patterns"],
        "contribute-ready": ["--contribute-ready"],
    }
    flags = flag_map.get(action, ["--summary"])

    try:
        proc = await asyncio.create_subprocess_exec(
            "node", str(monitor), *flags,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(REPO_ROOT),
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10)
        text = stdout.decode("utf-8", errors="replace").strip()

        if action in ("patterns", "contribute-ready"):
            try:
                return json.loads(text)
            except Exception:
                return {"raw": text}
        return {"text": text}
    except Exception as exc:
        return {"error": str(exc)}


@app.post("/api/learning/good-run")
async def api_learning_good_run(request: Request):
    """Record a confirmed-good run for a skill (promotes learned patterns)."""
    body  = await request.json()
    skill = (body.get("skill") or "").strip()
    hint  = (body.get("hint") or "").strip()
    if not skill:
        raise HTTPException(400, "skill required")

    monitor = REPO_ROOT / ".claude" / "scripts" / "struggle-monitor.js"
    cmd = ["node", str(monitor), "--good-run", skill]
    if hint:
        cmd += ["--hint", hint]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(REPO_ROOT),
        )
        await asyncio.wait_for(proc.communicate(), timeout=5)
    except Exception:
        pass
    return {"ok": True}


# ── Run Diff / Regression Detector ───────────────────────────────────────────

@app.get("/api/runs/diff")
async def api_runs_diff(a: str = "", b: str = ""):
    """
    Compare two test runs by run_id or filename stem.
    Returns regressions, fixes, and unchanged counts.
    """
    if not a or not b:
        raise HTTPException(400, "Both a and b run IDs required")
    run_a = _run_by_id(a)
    run_b = _run_by_id(b)
    if run_a is None:
        raise HTTPException(404, f"Run not found: {a}")
    if run_b is None:
        raise HTTPException(404, f"Run not found: {b}")

    # Build step maps: (test_id, step_num) → result
    def _step_map(run: dict) -> dict[tuple, dict]:
        tid = run.get("test_id", "?")
        return {
            (tid, s.get("step_num", i)): s
            for i, s in enumerate(run.get("steps", []))
        }

    map_a = _step_map(run_a)
    map_b = _step_map(run_b)

    regressions, fixes, added, removed = [], [], [], []
    unchanged_pass = unchanged_fail = 0

    all_keys = set(map_a) | set(map_b)
    for key in sorted(all_keys, key=lambda x: (str(x[0]), int(x[1]) if str(x[1]).isdigit() else 0)):
        tid, snum = key
        s_a = map_a.get(key)
        s_b = map_b.get(key)
        if s_a is None:
            added.append({"test_id": tid, "step_num": snum, "description": s_b.get("description",""), "result": s_b.get("result","")})
            continue
        if s_b is None:
            removed.append({"test_id": tid, "step_num": snum, "description": s_a.get("description",""), "result": s_a.get("result","")})
            continue
        ra, rb = s_a.get("result",""), s_b.get("result","")
        if ra == "PASS" and rb == "FAIL":
            regressions.append({"test_id": tid, "step_num": snum, "description": s_b.get("description",""), "was": ra, "now": rb})
        elif ra == "FAIL" and rb == "PASS":
            fixes.append({"test_id": tid, "step_num": snum, "description": s_b.get("description",""), "was": ra, "now": rb})
        elif rb == "PASS":
            unchanged_pass += 1
        elif rb == "FAIL":
            unchanged_fail += 1

    return {
        "run_a": {"id": a, "test_id": run_a.get("test_id"), "date": run_a.get("run_date"), "pass_rate": run_a.get("pass_rate", 0)},
        "run_b": {"id": b, "test_id": run_b.get("test_id"), "date": run_b.get("run_date"), "pass_rate": run_b.get("pass_rate", 0)},
        "regressions":    regressions,
        "fixes":          fixes,
        "added":          added,
        "removed":        removed,
        "unchanged_pass": unchanged_pass,
        "unchanged_fail": unchanged_fail,
    }


# ── Defect Aging ──────────────────────────────────────────────────────────────

@app.get("/api/defects/aging")
async def api_defects_aging():
    """Return defect aging summary: critical/stale/fresh breakdown."""
    defects = _load_defects()
    critical = [d for d in defects if d.get("age_status") == "critical"]
    stale    = [d for d in defects if d.get("age_status") == "stale"]
    fresh    = [d for d in defects if d.get("age_status") == "fresh"]
    oldest   = max((d.get("age_days", 0) for d in defects), default=0)
    return {
        "total":    len(defects),
        "critical": len(critical),
        "stale":    len(stale),
        "fresh":    len(fresh),
        "oldest_days": oldest,
        "items":    defects,
    }


# ── Defect ↔ Run Linkage ─────────────────────────────────────────────────────

@app.get("/api/defects/linked-failures")
async def api_defects_linked_failures():
    """Cross-reference test runs that have failures with raised defects.

    Returns per-(test_id, run_date) summary: how many steps failed, how many
    defects have been raised for that run.
    """
    runs    = _load_run_data()
    defects = _load_defects()

    # Index defects by (test_id, run_id) — run_id may be empty for old drafts
    defect_run_index: dict[str, set[int]] = {}   # run_id → set of step_nums
    defect_test_index: dict[str, int] = {}        # test_id → count (fallback when no run_id)
    for d in defects:
        rid  = d.get("run_id", "")
        tid  = d.get("test_id", "")
        snum = d.get("step_num", d.get("step", 0))
        if rid:
            defect_run_index.setdefault(rid, set()).add(snum)
        elif tid:
            defect_test_index[tid] = defect_test_index.get(tid, 0) + 1

    items = []
    for run in runs:
        steps = run.get("steps", [])
        fail_steps = [s for s in steps if s.get("result", s.get("status", "")) == "FAIL"]
        if not fail_steps:
            continue
        rid  = run.get("run_id", "")
        tid  = run.get("test_id", "")
        if rid and rid in defect_run_index:
            raised = len(defect_run_index[rid])
        else:
            raised = defect_test_index.get(tid, 0)
        items.append({
            "test_id":        tid,
            "run_id":         rid,
            "run_date":       run.get("run_date", ""),
            "fail_steps":     len(fail_steps),
            "defects_raised": raised,
        })

    # Sort by unraised failures descending
    items.sort(key=lambda x: (x["fail_steps"] - x["defects_raised"]), reverse=True)
    return {"items": items}

@app.get("/api/coverage/hotspots")
async def api_coverage_hotspots():
    """Return top coverage cells by fail count — the intersection of covered+failing."""
    stats = _home_stats()
    cov   = stats["cov"]
    fail_idx = _load_fail_index()

    hotspots = []
    for ot in _ORDER_TYPES:
        for role in _ROLES:
            test_ids = cov.grid[ot][role]
            if not test_ids:
                continue
            fail_count = sum(fail_idx.get(tid, 0) for tid in test_ids)
            if fail_count:
                hotspots.append({
                    "order_type": ot,
                    "role": role,
                    "test_ids": test_ids,
                    "fail_count": fail_count,
                    "test_count": len(test_ids),
                })
    hotspots.sort(key=lambda x: -x["fail_count"])
    return {"hotspots": hotspots[:10]}


# ── Sprint Stats ──────────────────────────────────────────────────────────────

@app.get("/api/stats/sprint")
async def api_stats_sprint(
    from_date: str = "",
    to_date: str = "",
):
    """
    Aggregate QE metrics for a date window.
    ?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD  (default: last 7 days)
    """
    today = datetime.date.today()
    try:
        dt_to   = datetime.date.fromisoformat(to_date)   if to_date   else today
        dt_from = datetime.date.fromisoformat(from_date) if from_date else today - datetime.timedelta(days=6)
    except ValueError:
        raise HTTPException(400, "Invalid date format — use YYYY-MM-DD")

    all_runs = _load_run_data()["runs"]

    def _in_window(run: dict, d_from: datetime.date, d_to: datetime.date) -> bool:
        rd = run.get("run_date", "")
        try:
            d = datetime.date.fromisoformat(rd[:10])
            return d_from <= d <= d_to
        except Exception:
            return False

    window_runs = [r for r in all_runs if _in_window(r, dt_from, dt_to)]

    # Prior window for coverage_delta
    prior_from = dt_from - (dt_to - dt_from + datetime.timedelta(days=1))
    prior_runs = [r for r in all_runs if _in_window(r, prior_from, dt_from - datetime.timedelta(days=1))]
    prior_ids  = {r.get("test_id") for r in prior_runs}
    current_ids = {r.get("test_id") for r in window_runs}
    coverage_delta = len(current_ids - prior_ids)

    total_pass = sum(r["s"].get("pass", 0) for r in window_runs)
    total_fail = sum(r["s"].get("fail", 0) for r in window_runs)
    total_steps = total_pass + total_fail
    pass_rate = round(total_pass / total_steps * 100, 1) if total_steps else 0.0

    defects = _load_defects()
    defects_in_window = [
        d for d in defects
        if _in_window({"run_date": d.get("date", "")}, dt_from, dt_to)
    ]

    # Daily breakdown
    daily: dict[str, dict] = {}
    for r in window_runs:
        rd = r.get("run_date", "")[:10]
        if rd not in daily:
            daily[rd] = {"date": rd, "runs": 0, "pass": 0, "fail": 0}
        daily[rd]["runs"] += 1
        daily[rd]["pass"] += r["s"].get("pass", 0)
        daily[rd]["fail"] += r["s"].get("fail", 0)

    for day in daily.values():
        tot = day["pass"] + day["fail"]
        day["pass_rate"] = round(day["pass"] / tot * 100) if tot else 0

    daily_list = sorted(daily.values(), key=lambda x: x["date"])

    return {
        "period":         {"from": str(dt_from), "to": str(dt_to)},
        "tests_run":      len(window_runs),
        "unique_test_ids": len(current_ids),
        "pass_rate":      pass_rate,
        "total_pass":     total_pass,
        "total_fail":     total_fail,
        "defects_raised": len(defects_in_window),
        "coverage_delta": coverage_delta,
        "daily":          daily_list,
    }


# ── Bug Report ───────────────────────────────────────────────────────────────

@app.post("/api/bug-report")
async def api_bug_report(request: Request):
    """
    Accept a bug report payload, build a zip bundle, and return it as a download.

    Payload (JSON):
      page            str   — current page/URL
      description     str   — user's description of the problem
      console_errors  list  — JS console errors captured in browser
      sse_trace       list  — last agent run's SSE events (optional)
      screenshot      str   — base64-encoded PNG (optional)
      reporter_name   str   — display name of user
      reporter_id     str   — I-number of user
    """
    import base64 as _b64
    import io
    import zipfile
    import datetime as _dt
    import textwrap

    body = await request.json()
    page           = (body.get("page") or "unknown").strip()
    description    = (body.get("description") or "").strip()
    console_errors = body.get("console_errors") or []
    sse_trace      = body.get("sse_trace") or []
    screenshot_b64 = body.get("screenshot") or ""
    reporter_name  = (body.get("reporter_name") or "Unknown").strip()
    reporter_id    = (body.get("reporter_id") or "").strip()

    if not description:
        raise HTTPException(status_code=400, detail="description is required")

    ts      = _dt.datetime.now()
    ts_str  = ts.strftime("%Y-%m-%d %H:%M:%S")
    slug    = ts.strftime("%Y%m%d-%H%M%S")
    folder  = f"bug-report-{slug}"

    # ── Server log (last 100 lines) ─────────────────────────────
    log_text = ""
    for log_path in ["/tmp/eam-ui.log", "/tmp/eam-ui-2.log"]:
        try:
            lines = Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()
            log_text = "\n".join(lines[-100:])
            break
        except Exception:
            pass
    if not log_text:
        log_text = "(no server log found)"

    # ── summary.md ──────────────────────────────────────────────
    console_section = ""
    if console_errors:
        console_section = "\n### Browser Console Errors\n```\n"
        for e in console_errors[:20]:
            msg  = e.get("message", "")
            src  = e.get("source", "")
            line = e.get("lineno", "")
            console_section += f"[{src}:{line}] {msg}\n"
        console_section += "```\n"
    else:
        console_section = "\n### Browser Console Errors\n_None captured._\n"

    trace_section = ""
    if sse_trace:
        trace_section = "\n### Last Agent Run Trace\n```json\n"
        trace_section += json.dumps(sse_trace[-30:], indent=2)
        trace_section += "\n```\n"
    else:
        trace_section = "\n### Last Agent Run Trace\n_No agent run trace available._\n"

    screenshot_note = "screenshot.png (attached)" if screenshot_b64 else "_No screenshot provided._"

    summary_md = textwrap.dedent(f"""\
        # Bug Report — {ts_str}

        **Reporter:** {reporter_name} ({reporter_id})
        **Page:** {page}
        **Captured at:** {ts_str}

        ## Problem Description

        {description}

        ## Screenshot

        {screenshot_note}
        {console_section}{trace_section}
        ### Server Log (last 100 lines)

        ```
        {log_text}
        ```
    """)

    # ── prompt.txt — ready-to-paste into any AI ─────────────────
    prompt_txt = textwrap.dedent(f"""\
        # Bug Report — QE Test Suite UI

        A user reported the following problem. Please investigate and suggest a fix.

        **Reporter:** {reporter_name} ({reporter_id})
        **Page:** {page}
        **Time:** {ts_str}

        ## Problem Description

        {description}

        ## Files in this bundle

        - summary.md       — full structured report
        - console-errors.json — browser JS errors at the time of report
        - server.log       — last 100 lines of the UI server log
        - sse-trace.json   — last agent SSE event stream (if applicable)
        - screenshot.png   — user-attached screenshot (if provided)

        ## Instructions for AI

        1. Read summary.md for the full context.
        2. Check console-errors.json for JS exceptions.
        3. Check server.log for Python/FastAPI errors.
        4. If sse-trace.json is non-empty, check for agent loop errors.
        5. Suggest the root cause and a concrete code fix.

        The repo is: QE-Test-Suite-Generic (FastAPI + Jinja2 + LangGraph).
        UI entry: ui/app.py — Templates: ui/templates/ — Agent: agents/core/
    """)

    # ── Build zip in memory ──────────────────────────────────────
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{folder}/summary.md",            summary_md)
        zf.writestr(f"{folder}/prompt.txt",            prompt_txt)
        zf.writestr(f"{folder}/server.log",            log_text)
        zf.writestr(f"{folder}/console-errors.json",
                    json.dumps(console_errors, indent=2))
        zf.writestr(f"{folder}/sse-trace.json",
                    json.dumps(sse_trace, indent=2))
        if screenshot_b64:
            try:
                img_bytes = _b64.b64decode(
                    screenshot_b64.split(",", 1)[-1]  # strip data:image/png;base64,
                )
                zf.writestr(f"{folder}/screenshot.png", img_bytes)
            except Exception:
                pass

    buf.seek(0)

    # Also persist to workspace/bug-reports/ for the owner's reference
    try:
        out_dir = REPO_ROOT / "workspace" / "bug-reports"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{folder}.zip").write_bytes(buf.getvalue())
        buf.seek(0)
    except Exception:
        pass

    zip_name = f"{folder}.zip"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_name}"'},
    )


if __name__ == "__main__":
    ui_port = int(os.environ.get("EAM_UI_PORT", 8002))

    def _open():
        webbrowser.open(f"http://localhost:{ui_port}")

    t = threading.Timer(1.5, _open)
    t.daemon = True
    t.start()
    print(f"Intelligent QE Test Suite UI starting — repo: {REPO_ROOT}")
    print(f"Opening http://localhost:{ui_port} ...")
    uvicorn.run("app:app", host="127.0.0.1", port=ui_port, reload=False, app_dir=str(UI_DIR))
