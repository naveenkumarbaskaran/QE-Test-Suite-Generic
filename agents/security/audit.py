"""
Audit Logger — append-only JSONL audit trail at workspace/.audit.log

Every security event, skill invocation, memory read/write, and agent run
is recorded here. The file is gitignored but can be tailed, grepped,
or shipped to a SIEM.

Format: one JSON object per line (JSONL)
{
  "timestamp": "2026-04-19T09:12:33Z",
  "event_type": "injection_blocked",
  "actor": "your-username",
  "run_id": "abc-123",
  "severity": "critical",
  "details": { ... event-specific ... }
}

Usage:
    from agents.security.audit import AuditLogger
    audit = AuditLogger(Path("workspace/.audit.log"))
    audit.log_skill_invocation("generate-test", "partial-confirm", "your-username", run_id)
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


class AuditLogger:
    """
    Thread-safe, append-only JSONL audit logger.
    Never raises — audit failures must not block the main execution flow.
    """

    EVENT_TYPES = frozenset({
        "agent_run_start",
        "agent_run_end",
        "skill_invoked",
        "skill_completed",
        "skill_failed",
        "memory_read",
        "memory_written",
        "memory_write_blocked",
        "injection_blocked",
        "injection_flagged",
        "cron_prompt_rejected",
        "sql_validated",
        "sql_rejected",
        "security_violation",
        "url_sanitized",
        "url_rejected",
        "graph_node_entered",
        "graph_node_exited",
        "defect_candidate_detected",
    })

    def __init__(self, log_path: Path) -> None:
        self._path = log_path
        self._lock = threading.Lock()
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Core write
    # ------------------------------------------------------------------

    def log(
        self,
        event_type: str,
        actor: str,
        run_id: str = "",
        details: Optional[dict[str, Any]] = None,
        severity: str = "info",
    ) -> None:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "actor": actor,
            "run_id": run_id or "",
            "severity": severity,
            "details": details or {},
        }
        self._write(entry)

    # ------------------------------------------------------------------
    # Convenience helpers
    # ------------------------------------------------------------------

    def log_security_event(
        self,
        event_type: str,
        blocked: bool,
        actor: str,
        context: str,
        findings: list[dict],
        run_id: str = "",
    ) -> None:
        self.log(
            event_type=event_type,
            actor=actor,
            run_id=run_id,
            severity="critical" if blocked else "warn",
            details={
                "blocked": blocked,
                "context": context,
                "findings": findings,
                "finding_count": len(findings),
            },
        )

    def log_skill_invocation(
        self, skill: str, args: str, actor: str, run_id: str
    ) -> None:
        self.log(
            event_type="skill_invoked",
            actor=actor,
            run_id=run_id,
            severity="info",
            details={"skill": skill, "args": args[:200]},
        )

    def log_skill_result(
        self, skill: str, actor: str, run_id: str, success: bool, error: str = ""
    ) -> None:
        self.log(
            event_type="skill_completed" if success else "skill_failed",
            actor=actor,
            run_id=run_id,
            severity="info" if success else "error",
            details={"skill": skill, "success": success, "error": error[:200] if error else ""},
        )

    def log_memory_write(
        self,
        memory_type: str,
        content_hash: str,
        actor: str,
        blocked: bool,
        reason: str = "",
        run_id: str = "",
    ) -> None:
        self.log(
            event_type="memory_write_blocked" if blocked else "memory_written",
            actor=actor,
            run_id=run_id,
            severity="warn" if blocked else "info",
            details={
                "memory_type": memory_type,
                "content_hash": content_hash,
                "blocked": blocked,
                "reason": reason,
            },
        )

    def log_sql_validation(
        self, query: str, actor: str, allowed: bool, reason: str = "", run_id: str = ""
    ) -> None:
        self.log(
            event_type="sql_validated" if allowed else "sql_rejected",
            actor=actor,
            run_id=run_id,
            severity="info" if allowed else "critical",
            details={
                "query_preview": query[:100],
                "allowed": allowed,
                "reason": reason,
            },
        )

    def log_agent_run(
        self,
        phase: str,           # "start" | "end"
        actor: str,
        run_id: str,
        input_preview: str = "",
        plan_steps: int = 0,
        outcome: str = "",
    ) -> None:
        self.log(
            event_type=f"agent_run_{phase}",
            actor=actor,
            run_id=run_id,
            severity="info",
            details={
                "input_preview": input_preview[:120],
                "plan_steps": plan_steps,
                "outcome": outcome,
            },
        )

    def log_graph_node(
        self, node: str, phase: str, actor: str, run_id: str, extra: Optional[dict] = None
    ) -> None:
        self.log(
            event_type=f"graph_node_{phase}",
            actor=actor,
            run_id=run_id,
            severity="info",
            details={"node": node, **(extra or {})},
        )

    # ------------------------------------------------------------------
    # Read helpers (for /api/audit endpoint)
    # ------------------------------------------------------------------

    def tail(self, n: int = 100) -> list[dict]:
        """Return the last N audit entries."""
        try:
            lines = self._path.read_text().splitlines()
            entries = []
            for line in reversed(lines[-n * 2:]):
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
                if len(entries) >= n:
                    break
            return list(reversed(entries))
        except Exception:
            return []

    def security_events(self, limit: int = 50) -> list[dict]:
        """Return recent security events only."""
        security_types = {"injection_blocked", "injection_flagged", "sql_rejected",
                          "cron_prompt_rejected", "memory_write_blocked", "security_violation"}
        all_entries = self.tail(500)
        return [e for e in all_entries if e.get("event_type") in security_types][:limit]

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _write(self, entry: dict) -> None:
        try:
            line = json.dumps(entry, ensure_ascii=False) + "\n"
            with self._lock:
                with self._path.open("a", encoding="utf-8") as f:
                    f.write(line)
        except Exception:
            pass  # audit failures must never crash the main flow
