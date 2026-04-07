"""
Health monitor with circuit-breaker per MCP server.

State machine per server:
  UNKNOWN ──(first success)──► HEALTHY
  UNKNOWN ──(first failure)──► DEGRADED
  HEALTHY ──(3 failures/60s)──► OPEN
  DEGRADED ──(1 more failure)──► OPEN
  OPEN ──(120s elapsed)──► half-open probe ──(success)──► HEALTHY
                                             └──(failure)──► OPEN (reset timer)

The monitor also runs a background polling loop every 30s, invoking
mcp-health.js --ready <server> via subprocess to detect silent auth expiry.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from .registry import REGISTRY, ServerMeta


class CircuitState(str, Enum):
    UNKNOWN  = "unknown"
    HEALTHY  = "healthy"
    DEGRADED = "degraded"
    OPEN     = "open"


# Circuit-breaker thresholds
_FAILURE_THRESHOLD      = 3    # failures in _WINDOW_SECS → OPEN
_WINDOW_SECS            = 60   # rolling window
_HALF_OPEN_DELAY_SECS   = 120  # wait before attempting probe
_POLL_INTERVAL_SECS     = 30   # background health poll interval


@dataclass
class _CircuitData:
    state: CircuitState = CircuitState.UNKNOWN
    failure_times: list[float] = field(default_factory=list)
    open_since: Optional[float] = None   # time.monotonic() when circuit opened
    last_success: Optional[float] = None
    consecutive_successes: int = 0


class HealthMonitor:
    """
    Maintains circuit-breaker state for each registered MCP server.
    Run start_background_polling() once at gateway startup.
    """

    def __init__(self, repo_root: Path) -> None:
        self._repo_root = repo_root
        self._circuits: dict[str, _CircuitData] = {
            name: _CircuitData() for name in REGISTRY
        }
        self._lock = asyncio.Lock()
        self._polling_task: Optional[asyncio.Task] = None

    # ── Public API ─────────────────────────────────────────────────────────

    def get_state(self, server_name: str) -> CircuitState:
        cd = self._circuits.get(server_name)
        return cd.state if cd else CircuitState.UNKNOWN

    def get_all_states(self) -> dict[str, dict]:
        out = {}
        now = time.monotonic()
        for name, cd in self._circuits.items():
            out[name] = {
                "state": cd.state.value,
                "failures_in_window": self._count_recent_failures(cd, now),
                "open_since": cd.open_since,
                "seconds_until_probe": max(
                    0, _HALF_OPEN_DELAY_SECS - (now - (cd.open_since or now))
                ) if cd.state == CircuitState.OPEN else None,
                "last_success": cd.last_success,
            }
        return out

    async def record_success(self, server_name: str) -> None:
        async with self._lock:
            cd = self._circuits.get(server_name)
            if not cd:
                return
            cd.last_success = time.monotonic()
            cd.consecutive_successes += 1
            cd.failure_times.clear()
            if cd.state in (CircuitState.OPEN, CircuitState.DEGRADED,
                            CircuitState.UNKNOWN):
                cd.state = CircuitState.HEALTHY
                cd.open_since = None

    async def record_failure(self, server_name: str) -> None:
        async with self._lock:
            cd = self._circuits.get(server_name)
            if not cd:
                return
            now = time.monotonic()
            cd.failure_times.append(now)
            cd.consecutive_successes = 0
            recent = self._count_recent_failures(cd, now)

            if cd.state == CircuitState.UNKNOWN:
                cd.state = CircuitState.DEGRADED
            elif cd.state == CircuitState.HEALTHY:
                if recent >= _FAILURE_THRESHOLD:
                    cd.state = CircuitState.OPEN
                    cd.open_since = now
                else:
                    cd.state = CircuitState.DEGRADED
            elif cd.state == CircuitState.DEGRADED:
                cd.state = CircuitState.OPEN
                cd.open_since = now

    def is_open(self, server_name: str) -> bool:
        """Returns True if the circuit is OPEN and not yet eligible for half-open probe."""
        cd = self._circuits.get(server_name)
        if not cd or cd.state != CircuitState.OPEN:
            return False
        if cd.open_since is None:
            return True
        elapsed = time.monotonic() - cd.open_since
        return elapsed < _HALF_OPEN_DELAY_SECS

    def should_half_open_probe(self, server_name: str) -> bool:
        """Returns True if OPEN circuit has waited long enough to try a probe."""
        cd = self._circuits.get(server_name)
        if not cd or cd.state != CircuitState.OPEN or cd.open_since is None:
            return False
        return (time.monotonic() - cd.open_since) >= _HALF_OPEN_DELAY_SECS

    # ── Background polling ──────────────────────────────────────────────────

    def start_background_polling(self) -> None:
        self._polling_task = asyncio.create_task(self._poll_loop())

    def stop(self) -> None:
        if self._polling_task:
            self._polling_task.cancel()

    async def _poll_loop(self) -> None:
        """Probe all servers every _POLL_INTERVAL_SECS."""
        await asyncio.sleep(5)  # initial delay so gateway is fully up first
        while True:
            try:
                await self._poll_all()
            except Exception:
                pass
            await asyncio.sleep(_POLL_INTERVAL_SECS)

    async def _poll_all(self) -> None:
        """Run mcp-health.js --ready <server> for every registered server."""
        mcp_health = self._repo_root / ".claude" / "scripts" / "mcp-health.js"
        if not mcp_health.exists():
            return
        node_bin = shutil.which("node")
        if not node_bin:
            return

        tasks = []
        for server_name in REGISTRY:
            tasks.append(self._probe_one(server_name, mcp_health, node_bin))
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _probe_one(self, server_name: str, mcp_health: Path, node_bin: str) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                node_bin, str(mcp_health), "--ready", server_name,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                cwd=str(self._repo_root),
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10)
            result = json.loads(stdout.decode("utf-8", errors="replace").strip() or "{}")
            if result.get("ready") is True:
                await self.record_success(server_name)
            else:
                await self.record_failure(server_name)
        except asyncio.TimeoutError:
            await self.record_failure(server_name)
        except Exception:
            pass  # node not available, skip silently

    # ── Internal ────────────────────────────────────────────────────────────

    @staticmethod
    def _count_recent_failures(cd: _CircuitData, now: float) -> int:
        cutoff = now - _WINDOW_SECS
        return sum(1 for t in cd.failure_times if t >= cutoff)
