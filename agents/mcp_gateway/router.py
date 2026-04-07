"""
Router — the POST /mcp/call handler for the MCP Gateway.

A2A protocol (agent-to-agent):
  POST http://localhost:8003/mcp/call
  Body: {
    "server":     "github",          # optional — inferred from tool if absent
    "tool":       "issue_read",
    "args":       { "query": "..." },
    "caller_id":  "react-agent",
    "timeout_ms": 30000,
    "priority":   1,                 # 1 = highest, 3 = normal
  }
  Response: {
    "ok":         true | false,
    "result":     { ... },           # tool output if ok
    "error":      "...",             # error message if not ok
    "server":     "github",
    "circuit":    "healthy",         # circuit state at call time
    "auth_status": "ok",
    "latency_ms": 412,
  }

The router does NOT call the MCP tool directly — it invokes it through
the `claude` CLI with `--print` and a direct tool invocation prompt,
which routes through the MCP config already loaded by the UI.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import time
from pathlib import Path
from typing import Any, Optional, TYPE_CHECKING

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .registry import REGISTRY, server_for_tool, ServerMeta
from .auth_manager import AuthManager, AuthStatus
from .health_monitor import HealthMonitor

if TYPE_CHECKING:
    pass

router = APIRouter()

# Set by create_gateway_app()
_auth_manager: Optional[AuthManager] = None
_health_monitor: Optional[HealthMonitor] = None
_repo_root: Optional[Path] = None
_mcp_config_path: Optional[Path] = None


def init_router(
    auth_manager: AuthManager,
    health_monitor: HealthMonitor,
    repo_root: Path,
    mcp_config_path: Optional[Path],
) -> None:
    global _auth_manager, _health_monitor, _repo_root, _mcp_config_path
    _auth_manager    = auth_manager
    _health_monitor  = health_monitor
    _repo_root       = repo_root
    _mcp_config_path = mcp_config_path


@router.get("/health")
async def gateway_health() -> dict:
    """Return circuit states for all registered MCP servers."""
    if _health_monitor is None:
        return {"status": "initializing", "servers": {}}
    return {
        "status": "ok",
        "servers": _health_monitor.get_all_states(),
    }


@router.post("/mcp/call")
async def mcp_call(request: Request) -> JSONResponse:
    """
    Main A2A entry point. Any agent or skill sends here to invoke an MCP tool.
    """
    t0 = time.monotonic()
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "invalid JSON body"}, status_code=400)

    tool      = body.get("tool", "")
    server_nm = body.get("server", "")
    args      = body.get("args", {})
    caller_id = body.get("caller_id", "unknown")
    timeout_ms = int(body.get("timeout_ms", 30_000))

    if not tool:
        return JSONResponse({"ok": False, "error": "tool is required"}, status_code=400)

    # Resolve server from tool name if not specified
    server_meta: Optional[ServerMeta] = None
    if server_nm:
        server_meta = REGISTRY.get(server_nm)
    if server_meta is None:
        server_meta = server_for_tool(tool)
    if server_meta is None:
        return JSONResponse({
            "ok": False, "error": f"unknown tool '{tool}' — not in any registered server",
        }, status_code=404)

    # ── Circuit-breaker check ────────────────────────────────────────────────
    if _health_monitor and _health_monitor.is_open(server_meta.name):
        if not _health_monitor.should_half_open_probe(server_meta.name):
            states = _health_monitor.get_all_states()
            info   = states.get(server_meta.name, {})
            ttl    = int(info.get("seconds_until_probe") or 120)
            return JSONResponse({
                "ok": False,
                "error": f"Circuit OPEN for {server_meta.name} — retry in ~{ttl}s",
                "circuit": "open",
                "server": server_meta.name,
                "latency_ms": int((time.monotonic() - t0) * 1000),
            }, status_code=503)

    # ── Auth check ───────────────────────────────────────────────────────────
    auth_status = AuthStatus.OK
    auth_reason = "ok"
    if _auth_manager:
        auth_status, auth_reason = _auth_manager.check(server_meta)
        if auth_status in (AuthStatus.EXPIRED, AuthStatus.MISSING):
            return JSONResponse({
                "ok": False,
                "error": f"Auth required for {server_meta.name}: {auth_reason}",
                "auth_status": auth_status.value,
                "server": server_meta.name,
                "action": "authenticate",
                "latency_ms": int((time.monotonic() - t0) * 1000),
            }, status_code=401)

    # ── Invoke the tool via claude CLI ───────────────────────────────────────
    result, ok, err_msg = await _call_tool_via_claude(
        server=server_meta.name,
        tool=tool,
        args=args,
        timeout_ms=timeout_ms,
    )

    latency_ms = int((time.monotonic() - t0) * 1000)

    # Record outcome in circuit breaker
    if _health_monitor:
        if ok:
            await _health_monitor.record_success(server_meta.name)
        else:
            await _health_monitor.record_failure(server_meta.name)
        # Invalidate auth cache on auth error so next call re-checks
        if not ok and _is_auth_error(err_msg or "") and _auth_manager:
            _auth_manager.invalidate(server_meta.name)

    circuit_state = _health_monitor.get_state(server_meta.name).value if _health_monitor else "unknown"

    if ok:
        return JSONResponse({
            "ok": True,
            "result": result,
            "server": server_meta.name,
            "circuit": circuit_state,
            "auth_status": auth_status.value,
            "latency_ms": latency_ms,
        })
    else:
        return JSONResponse({
            "ok": False,
            "error": err_msg or "tool call failed",
            "server": server_meta.name,
            "circuit": circuit_state,
            "auth_status": auth_status.value,
            "latency_ms": latency_ms,
        }, status_code=502)


# ── Tool invocation via Claude CLI ──────────────────────────────────────────

async def _call_tool_via_claude(
    server: str, tool: str, args: dict, timeout_ms: int
) -> tuple[Any, bool, Optional[str]]:
    """
    Invoke an MCP tool by running:
        claude -p --mcp-config <path> "Use the {tool} tool with args: {args}"
    Returns (result_dict_or_text, success, error_message).
    """
    if _repo_root is None:
        return None, False, "gateway not initialized"

    claude_bin = shutil.which("claude") or "claude"
    args_json  = json.dumps(args, ensure_ascii=False)
    prompt     = (
        f"Use the {tool} MCP tool with these exact arguments: {args_json}\n"
        f"Return only the raw tool output as JSON, no explanation."
    )

    cmd = [
        claude_bin, "-p",
        "--dangerously-skip-permissions",
        "--output-format", "stream-json",
        "--verbose",
    ]
    if _mcp_config_path and _mcp_config_path.exists():
        cmd += ["--mcp-config", str(_mcp_config_path), "--strict-mcp-config"]
    cmd.append(prompt)

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=str(_repo_root),
            limit=4 * 1024 * 1024,
        )
        accumulated = []
        timeout_s = timeout_ms / 1000

        async def _read_output():
            while True:
                line = await proc.stdout.readline()
                if not line:
                    break
                try:
                    evt = json.loads(line.decode("utf-8", errors="replace"))
                    if evt.get("type") == "content_block_delta":
                        text = evt.get("delta", {}).get("text", "")
                        if text:
                            accumulated.append(text)
                    elif evt.get("type") in ("result", "message_stop"):
                        final = evt.get("result", "")
                        if final:
                            accumulated.append(final)
                        if evt.get("type") == "message_stop":
                            break
                except (json.JSONDecodeError, UnicodeDecodeError):
                    pass

        await asyncio.wait_for(_read_output(), timeout=timeout_s)
        await proc.wait()

        output = "".join(accumulated).strip()
        if proc.returncode != 0 or not output:
            return None, False, f"tool exited {proc.returncode}: {output[:200]}"

        # Try to parse result as JSON
        try:
            result = json.loads(output)
            return result, True, None
        except json.JSONDecodeError:
            return output, True, None

    except asyncio.TimeoutError:
        try:
            proc.kill()
        except Exception:
            pass
        return None, False, f"tool call timed out after {timeout_ms}ms"
    except Exception as exc:
        return None, False, str(exc)


def _is_auth_error(msg: str) -> bool:
    msg_l = msg.lower()
    return any(kw in msg_l for kw in (
        "auth", "token", "cookie", "401", "403", "unauthorized",
        "session expired", "forbidden",
    ))
