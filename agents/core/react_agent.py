"""
ReACT Agent — the public entry point called by app.py.

Replaces the simple claude CLI subprocess for multi-step / natural language tasks.
Single-skill invocations still go through the existing _spawn_run() path for
zero disruption to the existing UI.

The agent:
  1. Initializes AgentState from user input + profile
  2. Runs the LangGraph graph (guard → memory_inject → plan → execute → reflect → memory_update)
  3. Streams Thought/Action/Observation events into _RUNS[run_id] for SSE delivery
  4. Writes final memories to SQLite

Usage (from app.py):
    agent = ReACTAgent(repo_root, store, runs_registry, runs_lock)
    await agent.initialize()
    run_id = str(uuid.uuid4())
    _RUNS[run_id] = {"events": [], "done": False, "waiters": [], "agent_trace": [], "plan": []}
    asyncio.create_task(agent.run(run_id, user_input, profile))
    return {"run_id": run_id}
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from agents.core.state import AgentState
from agents.core.graph import build_graph, _emit_event
from agents.memory.store import MemoryStore
from agents.memory.retriever import MemoryRetriever
from agents.memory.injector import MemoryInjector
from agents.security.guard import PromptInjectionGuard
from agents.security.audit import AuditLogger


class ReACTAgent:
    """
    The QE Test Suite agentic OS entry point.

    One instance lives for the lifetime of the FastAPI app.
    Thread-safe: multiple coroutines can call .run() concurrently.
    """

    def __init__(
        self,
        repo_root: Path,
        store: MemoryStore,
        runs_registry: dict,
        runs_lock: asyncio.Lock,
        workspace: Optional[Path] = None,
    ) -> None:
        self._repo_root = repo_root
        self._store     = store
        self._runs      = runs_registry
        self._lock      = runs_lock
        self._workspace = workspace or (repo_root / "workspace")

        self._audit     = AuditLogger(self._workspace / ".audit.log")
        self._retriever = MemoryRetriever(store)
        self._injector  = MemoryInjector(store, self._retriever)
        self._guard     = PromptInjectionGuard(self._audit)
        self._graph     = None   # built lazily on first .run()

    async def initialize(self) -> None:
        """Initialize memory store and build graph. Call once at app startup."""
        await self._store.initialize()
        # Load skill namespace map from app.py's SKILL_NAMESPACE if available,
        # otherwise derive from skills snapshot
        skill_namespace = _load_skill_namespace(self._repo_root)
        mcp_config_path = Path("/tmp/.qe_ui_cfg.json")
        self._graph = build_graph(
            repo_root=self._repo_root,
            store=self._store,
            injector=self._injector,
            guard=self._guard,
            audit=self._audit,
            runs_registry=self._runs,
            mcp_config_path=mcp_config_path,
            skill_namespace=skill_namespace,
        )

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    async def run(
        self,
        run_id: str,
        user_input: str,
        profile: dict[str, Any],
    ) -> None:
        """
        Execute a full ReACT loop for the given input.
        Streams events into _RUNS[run_id] and marks done when complete.

        profile dict expected keys: user_id, name, team (all optional).
        Backward compat: also accepts i_number in place of user_id.
        """
        if self._graph is None:
            await self.initialize()

        actor = (
            profile.get("user_id")
            or profile.get("i_number")
            or profile.get("i-number")
            or "unknown"
        )
        team  = profile.get("team", "")

        # Ensure run entry exists
        if run_id not in self._runs:
            self._runs[run_id] = {
                "events": [], "done": False, "waiters": [],
                "agent_trace": [], "plan": [], "memory_updates": [],
            }
        run = self._runs[run_id]

        self._audit.log_agent_run("start", actor, run_id, input_preview=user_input[:100])

        # Upsert user in memory store
        try:
            await self._store.upsert_user(actor, profile.get("name", ""), team)
        except Exception:
            pass

        # Emit plan_start so UI shows the spinner
        _emit_event(self._runs, run_id, {"type": "plan_start"})

        state: AgentState = {
            "messages":            [],
            "input":               user_input,
            "plan":                [],
            "current_step_index":  0,
            "observations":        [],
            "tool_results":        [],
            "memory_context":      "",
            "memory_updates":      [],
            "audit_trail":         [],
            "injection_blocked":   False,
            "blocked_reason":      "",
            "run_id":              run_id,
            "thought_stream":      [],
            "action_stream":       [],
            "observation_stream":  [],
            "nudges_triggered":    [],
            "defect_candidates":   [],
            "knowledge_stale":     False,
            "actor":               actor,
            "team":                team,
            "retry_count":         0,
        }

        try:
            config = {"configurable": {"thread_id": run_id}}

            # Run graph — handles both compiled langgraph and _FallbackGraph
            if hasattr(self._graph, "ainvoke"):
                final_state = await self._graph.ainvoke(state, config)
            else:
                # FallbackGraph
                final_state = await self._graph.ainvoke(state, config)

            # Sync plan to run registry for UI
            if final_state:
                run["plan"]           = final_state.get("plan", [])
                run["agent_trace"]    = self._build_trace(final_state)
                run["memory_updates"] = final_state.get("memory_updates", [])

                # If injection was blocked, surface error clearly
                if final_state.get("injection_blocked"):
                    reason = final_state.get("blocked_reason", "Input blocked by security guard.")
                    _emit_event(self._runs, run_id, {
                        "type": "security_blocked",
                        "text": reason,
                    })
                else:
                    # Emit the final result summary so the chat bubble shows output
                    summary = _build_result_summary(final_state)
                    if summary:
                        _emit_event(self._runs, run_id, {"type": "result", "result": summary})

            self._audit.log_agent_run(
                "end", actor, run_id,
                plan_steps=len(run.get("plan", [])),
                outcome="ok" if not (final_state or {}).get("injection_blocked") else "blocked",
            )

        except Exception as exc:
            _emit_event(self._runs, run_id, {
                "type": "error",
                "text": f"[Agent error] {exc}",
            })
            self._audit.log("agent_run_end", actor, run_id,
                            {"outcome": "error", "error": str(exc)}, severity="error")

        finally:
            _emit_event(self._runs, run_id, {"type": "done", "exit_code": 0})
            run["done"] = True
            for w in run.get("waiters", []):
                try:
                    w.set()
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # HITL resume
    # ------------------------------------------------------------------

    async def resume_hitl(self, run_id: str, answer: str) -> None:
        """
        Resume a paused HITL run by re-invoking the graph with hitl_answer set.
        The execute_node will pick up hitl_answer and proceed past the paused step.
        """
        if self._graph is None:
            return

        run = self._runs.get(run_id)
        if not run:
            return

        # Reconstruct minimal state from the paused run
        paused_state = run.get("_paused_state")
        if paused_state is None:
            # Fallback: emit the answer as a plain observation so at least something shows
            _emit_event(self._runs, run_id, {
                "type": "agent_observation",
                "content": answer,
                "step_index": 0,
                "success": True,
            })
            _emit_event(self._runs, run_id, {"type": "done", "exit_code": 0})
            run["done"] = True
            return

        # Inject answer and clear HITL flags
        resume_state = {
            **paused_state,
            "hitl_answer":  answer,
            "hitl_pending": False,
        }

        try:
            config = {"configurable": {"thread_id": run_id}}
            if hasattr(self._graph, "ainvoke"):
                final_state = await self._graph.ainvoke(resume_state, config)
            else:
                final_state = await self._graph.ainvoke(resume_state, config)

            if final_state:
                run["plan"]           = final_state.get("plan", [])
                run["agent_trace"]    = self._build_trace(final_state)
                run["memory_updates"] = final_state.get("memory_updates", [])
                summary = _build_result_summary(final_state)
                if summary:
                    _emit_event(self._runs, run_id, {"type": "result", "result": summary})

        except Exception as exc:
            _emit_event(self._runs, run_id, {"type": "error", "text": f"[HITL resume error] {exc}"})

        finally:
            _emit_event(self._runs, run_id, {"type": "done", "exit_code": 0})
            run["done"] = True
            for w in run.get("waiters", []):
                try:
                    w.set()
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # Routing heuristic (called by app.py before spawning)
    # ------------------------------------------------------------------

    @staticmethod
    def should_use_agent(user_input: str) -> bool:
        """
        Returns True if this input should go through the ReACT agent graph
        rather than the existing claude -p subprocess.

        Rules:
        - Starts with '/' → always subprocess (direct skill invocation)
        - Single word → subprocess
        - Short (≤20 chars) → subprocess
        - Natural language (>20 chars, no '/') → agent
        """
        stripped = user_input.strip()
        if stripped.startswith("/"):
            return False
        if len(stripped) <= 20:
            return False
        if not any(c.isspace() for c in stripped):
            # Single token without spaces → treat as skill name
            return False
        return True

    # ------------------------------------------------------------------
    # Convenience: audit log access for /api/audit endpoint
    # ------------------------------------------------------------------

    def get_audit_tail(self, n: int = 100) -> list[dict]:
        return self._audit.tail(n)

    def get_security_events(self, limit: int = 50) -> list[dict]:
        return self._audit.security_events(limit)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    @staticmethod
    def _build_trace(state: AgentState) -> list[dict]:
        trace = []
        thoughts = state.get("thought_stream", [])
        actions  = state.get("action_stream", [])
        obs_list = state.get("observations", [])

        for i, obs in enumerate(obs_list):
            entry: dict[str, Any] = {
                "step": i,
                "thought":     thoughts[i] if i < len(thoughts) else "",
                "action":      actions[i]  if i < len(actions)  else "",
                "observation": obs.get("content", "")[:300],
                "success":     obs.get("success", True),
                "timestamp":   obs.get("timestamp", ""),
            }
            trace.append(entry)
        return trace


def _build_result_summary(state: AgentState) -> str:
    """
    Build a human-readable final summary from the completed agent run state.
    This is emitted as a 'result' event so the chat bubble shows real output.
    """
    obs_list = state.get("observations", [])
    plan     = state.get("plan", [])
    if not obs_list:
        return ""

    parts = []
    for i, obs in enumerate(obs_list):
        content = obs.get("content", "").strip()
        if not content:
            continue
        step_desc = plan[i]["description"] if i < len(plan) else f"Step {i+1}"
        success   = obs.get("success", True)
        marker    = "✓" if success else "✗"
        parts.append(f"**{marker} {step_desc}**\n\n{content}")

    if not parts:
        return ""

    if len(parts) == 1:
        return parts[0].split("\n\n", 1)[-1]  # strip the header for single steps

    return "\n\n---\n\n".join(parts)


def _load_skill_namespace(repo_root: Path) -> dict:
    """
    Load the skill namespace map (bare-name → namespace:name) from the skills
    snapshot or by scanning .claude/commands/ directory structure.
    e.g. "coverage-gap" → "catalog:coverage-gap"
    """
    import json as _json
    snapshot_path = repo_root / ".claude" / "scripts" / ".skills-snapshot.json"
    if snapshot_path.exists():
        try:
            data = _json.loads(snapshot_path.read_text(encoding="utf-8"))
            ns_map = {}
            for skill in data.get("skills", []):
                name = skill.get("name", "")
                ns   = skill.get("namespace", "")
                if name and ns:
                    ns_map[name] = f"{ns}:{name}"
            if ns_map:
                return ns_map
        except Exception:
            pass

    # Fallback: scan commands/ directory
    ns_map = {}
    commands_dir = repo_root / ".claude" / "commands"
    if commands_dir.exists():
        for md_file in commands_dir.rglob("*.md"):
            namespace = md_file.parent.name
            name = md_file.stem
            if namespace != "commands":
                ns_map[name] = f"{namespace}:{name}"
    return ns_map
