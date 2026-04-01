"""
LangGraph StateGraph for the QE Test Suite Agentic OS.

Graph topology:
  START → guard_node
    ├─ [injection]  → blocked_node → END
    └─ [clean]      → memory_inject_node
                        → plan_node
                           → execute_node ──┐
                                ├─ [more]   ┘ (loop)
                                └─ [done]   → reflect_node
                                                ├─ [retry]  → execute_node
                                                └─ [done]   → memory_update_node → END

Usage:
    from agents.core.graph import build_graph
    graph = build_graph(repo_root, store, retriever, injector, guard, audit)
    # Then call via ReACTAgent.run() — do not invoke graph directly.
"""
from __future__ import annotations

import json
import shutil
import asyncio
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, TYPE_CHECKING

from agents.core.state import (
    AgentState, PlanStep, Observation, MemoryUpdate, AuditEntry, DefectCandidate,
)

if TYPE_CHECKING:
    from agents.security.guard import PromptInjectionGuard
    from agents.security.audit import AuditLogger
    from agents.memory.store import MemoryStore
    from agents.memory.injector import MemoryInjector


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Struggle monitor — fire-and-forget async call to struggle-monitor.js
# ---------------------------------------------------------------------------

def _struggle_record(repo_root: Path, event: dict) -> None:
    """Non-blocking: spawn struggle-monitor.js --record in background."""
    script = repo_root / ".claude" / "scripts" / "struggle-monitor.js"
    if not script.exists():
        return
    try:
        import json as _json
        subprocess.Popen(
            ["node", str(script), "--record", _json.dumps(event)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=str(repo_root),
        )
    except Exception:
        pass


def _struggle_good_run(repo_root: Path, skill: str, hint: str = "") -> None:
    """Non-blocking: record a successful skill run for RL credit."""
    script = repo_root / ".claude" / "scripts" / "struggle-monitor.js"
    if not script.exists():
        return
    try:
        args = ["node", str(script), "--good-run", skill]
        if hint:
            args += ["--hint", hint[:200]]
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         cwd=str(repo_root))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Node implementations
# ---------------------------------------------------------------------------

def _make_guard_node(guard: "PromptInjectionGuard", audit: "AuditLogger"):
    async def guard_node(state: AgentState) -> AgentState:
        text  = state.get("input", "")
        actor = state.get("actor", "unknown")
        run_id = state.get("run_id", "")

        audit.log_graph_node("guard", "entered", actor, run_id)
        result = guard.scan(text, context="user_input", actor=actor)

        if result.blocked:
            return {
                **state,
                "injection_blocked": True,
                "blocked_reason": result.user_message,
            }
        return {**state, "injection_blocked": False, "blocked_reason": ""}
    return guard_node


def _make_blocked_node(audit: "AuditLogger"):
    async def blocked_node(state: AgentState) -> AgentState:
        actor  = state.get("actor", "unknown")
        run_id = state.get("run_id", "")
        reason = state.get("blocked_reason", "Input blocked by security guard.")
        audit.log("security_violation", actor, run_id, {"reason": reason}, severity="critical")
        # Emit a synthetic observation so the UI gets feedback
        obs = Observation(
            step_index=0, source="guard",
            content=f"[SECURITY] {reason}",
            success=False, timestamp=_now(),
        )
        return {**state, "observations": [obs]}
    return blocked_node


def _make_memory_inject_node(injector: "MemoryInjector", repo_root: Path, runs_registry: dict):
    async def memory_inject_node(state: AgentState) -> AgentState:
        actor  = state.get("actor", "unknown")
        task   = state.get("input", "")
        team   = state.get("team", "")
        run_id = state.get("run_id", "")

        mem_path = repo_root / ".claude" / "user-memory.local.md"
        ctx = await injector.build_context(
            user_id=actor,
            task=task,
            team=team or None,
            user_memory_path=mem_path,
        )
        # Emit memory chip summary for UI
        chip = injector.memory_chip_summary(ctx) if hasattr(injector, "memory_chip_summary") else {}
        _emit_event(runs_registry, run_id, {
            "type": "agent_memory",
            "obs_count":  chip.get("obs_count", 0),
            "pref_count": chip.get("pref_count", 0),
            "has_personal": chip.get("has_personal", False),
        })
        return {**state, "memory_context": ctx}
    return memory_inject_node


def _make_plan_node(repo_root: Path, runs_registry: dict):
    """
    Decomposes the user's task into a list of PlanSteps.

    For tasks starting with '/' (direct skill) → single step, skill = skill name.
    For natural language → tries LLM planning (Anthropic SDK) with full repo context,
    falls back to snapshot-driven heuristic decomposition.
    """
    async def plan_node(state: AgentState) -> AgentState:
        task    = state.get("input", "")
        run_id  = state.get("run_id", "")
        mem_ctx = state.get("memory_context", "")

        # Try LLM-based planning first (uses full skill catalog + MCP context)
        plan = await _llm_decompose_task(task, mem_ctx, repo_root)
        if plan is None:
            # Fallback to heuristic scoring
            plan = _decompose_task(task, mem_ctx, repo_root)

        _emit_event(runs_registry, run_id, {
            "type": "agent_plan",
            "plan": [{"description": s.get("description", ""), "skill": s.get("skill")} for s in plan],
        })
        return {**state, "plan": plan, "current_step_index": 0}
    return plan_node


async def _llm_decompose_task(task: str, memory_ctx: str, repo_root: Optional[Path]) -> Optional[list[PlanStep]]:
    """
    Use the Anthropic SDK to decompose the task into PlanSteps with awareness of:
    - All available skills (from snapshot)
    - Available MCPs (from .mcp.json)
    - User memory context

    Returns None if SDK unavailable or call fails — caller falls back to heuristics.
    """
    try:
        import anthropic as _anthropic
        import json as _json
    except ImportError:
        return None

    catalog = _load_skill_catalog(repo_root)
    if not catalog:
        return None

    # Build compact skill list: "skill-name: description"
    skill_lines = "\n".join(f"- {name}: {desc}" for name, desc in catalog[:80])

    # Load available MCPs
    mcp_info = ""
    if repo_root:
        mcp_path = repo_root / ".mcp.json"
        if mcp_path.exists():
            try:
                mcp_data = _json.loads(mcp_path.read_text())
                mcp_names = list(mcp_data.get("mcpServers", {}).keys())
                if mcp_names:
                    mcp_info = "Available MCPs: " + ", ".join(mcp_names)
            except Exception:
                pass

    system = f"""You are the QE Test Suite agentic OS planner. Given a user request, decompose it into 1-3 plan steps.

AVAILABLE SKILLS (use exact names):
{skill_lines}

{mcp_info}

RULES:
- Each step must use exactly one skill from the list above (use the exact skill name), OR skill=null for a direct LLM answer.
- Only use null skill for: conversational questions, analysis of data the user already pasted, explanations.
- For any task that matches a skill's description, use that skill.
- If a skill needs input the user hasn't provided, set needs_hitl=true and write a hitl_question.
- Prefer the most specific skill. E.g. for "find impact" use "increment-impact", not "tr-impact".
- Output ONLY valid JSON: a list of objects with keys: description, skill (string or null), args (string), needs_hitl (bool), hitl_question (string).

Example output:
[{{"description": "Run increment-impact", "skill": "increment-impact", "args": "", "needs_hitl": true, "hitl_question": "What is the change ID or increment ID to analyse?"}}]"""

    memory_note = f"\nUser memory context:\n{memory_ctx[:500]}" if memory_ctx else ""

    try:
        client = _anthropic.Anthropic()
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=512,
            system=system,
            messages=[{"role": "user", "content": task + memory_note}],
        )
        raw = response.content[0].text.strip()
        # Strip markdown fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        steps_data = _json.loads(raw.strip())
        if not isinstance(steps_data, list) or not steps_data:
            return None

        plan = []
        for i, s in enumerate(steps_data[:5]):
            skill     = s.get("skill") or None
            needs_hit = bool(s.get("needs_hitl"))
            hitl_q    = s.get("hitl_question", "")
            plan.append(PlanStep(
                index=i,
                description=s.get("description", task),
                skill=skill,
                args=s.get("args", ""),
                status="pending",
                result_summary="",
                **({"hitl_question": hitl_q} if needs_hit and hitl_q else {}),
            ))
        return plan if plan else None
    except Exception:
        return None


def _decompose_task(task: str, memory_ctx: str, repo_root: Optional[Path] = None) -> list[PlanStep]:
    stripped = task.strip()

    # Direct skill invocation
    if stripped.startswith("/"):
        parts = stripped[1:].split(None, 1)
        skill = parts[0] if parts else stripped[1:]
        args  = parts[1] if len(parts) > 1 else ""
        return [PlanStep(
            index=0, description=f"Run /{skill}", skill=skill,
            args=args, status="pending", result_summary="",
        )]

    t = stripped.lower()

    # Analysis/fix requests with existing data — always go to direct LLM
    is_analysis = (
        ("analyse" in t or "analyze" in t or "suggest fix" in t or "fix the issue" in t)
        and ("failed" in t or "failure" in t or "error" in t or "issue" in t)
    )
    has_raw_data = "full raw log" in t or "failed requests" in t or "http 4" in t
    if is_analysis or has_raw_data:
        return [PlanStep(index=0, description=stripped, skill=None,
                         args="", status="pending", result_summary="")]

    # ── Multi-step compound patterns ──
    if ("coverage" in t or "gap" in t) and ("suggest" in t or "generate" in t or "missing" in t):
        return [
            PlanStep(index=0, description="Check coverage gaps", skill="coverage-gap",
                     args="", status="pending", result_summary=""),
            PlanStep(index=1, description="Generate tests for top gaps", skill="generate-test",
                     args="", status="pending", result_summary=""),
        ]
    if ("smoke" in t or "release" in t) and ("assign" in t or "team" in t):
        return [
            PlanStep(index=0, description="Select smoke tests", skill="smoke-test",
                     args="", status="pending", result_summary=""),
            PlanStep(index=1, description="Assign to team", skill="assign-tests",
                     args="", status="pending", result_summary=""),
        ]

    # ── Dynamic skill discovery via snapshot descriptions ──
    skill_name, hitl_q, suggestions = _discover_skill(t, stripped, repo_root)

    if suggestions:
        # Ambiguous — emit a HITL with candidate suggestions
        disambig_q = _DISAMBIG_QUESTION + "\n\nPossible matches: " + ", ".join(f"/{s}" for s in suggestions)
        return [PlanStep(index=0, description=stripped, skill=None,
                         args="", status="pending", result_summary="",
                         hitl_question=disambig_q)]

    if skill_name:
        if hitl_q:
            return [PlanStep(index=0, description=stripped, skill=skill_name,
                             args="", status="pending", result_summary="",
                             hitl_question=hitl_q)]
        return [PlanStep(index=0, description=stripped, skill=skill_name,
                         args="", status="pending", result_summary="")]

    # Fallback: direct LLM answer
    return [PlanStep(index=0, description=stripped, skill=None,
                     args="", status="pending", result_summary="")]


# Cache of (skill_name, description) pairs loaded from snapshot
_SKILL_CATALOG: list[tuple[str, str]] = []
_SKILL_CATALOG_LOADED = False


def _load_skill_catalog(repo_root: Optional[Path]) -> list[tuple[str, str]]:
    """Load (name, description) pairs from skills snapshot once."""
    global _SKILL_CATALOG, _SKILL_CATALOG_LOADED
    if _SKILL_CATALOG_LOADED:
        return _SKILL_CATALOG
    _SKILL_CATALOG_LOADED = True

    import json as _json

    # Search for snapshot relative to repo_root or common locations
    candidates = []
    if repo_root:
        candidates.append(repo_root / ".claude" / "scripts" / ".skills-snapshot.json")
    candidates += [
        Path(__file__).parent.parent.parent / ".claude" / "scripts" / ".skills-snapshot.json",
    ]
    for p in candidates:
        if p.exists():
            try:
                data = _json.loads(p.read_text(encoding="utf-8"))
                _SKILL_CATALOG = [
                    (s["name"], s.get("description", ""))
                    for s in data.get("skills", [])
                    if s.get("name") and s.get("description")
                ]
                return _SKILL_CATALOG
            except Exception:
                pass
    return _SKILL_CATALOG


# Skills that require args — HITL question text
_SKILL_ARGS_REQUIRED: dict[str, str] = {
    "generate-test":    "What scenario should I generate a test for? (e.g. order type, feature area)",
    "review-test":      "Paste the test case content or SharePoint URL to review.",
    "suggest-tests":    "What area, app, or scenario should I suggest tests for?",
    "log-result":       "Which test case ID and what was the result? (e.g. TC-001, PASS/FAIL/BLOCKED)",
    "raise-defect":     "Describe the failure — what failed, expected vs actual, and any test case ID.",
    "increment-impact": "What is the change ID, increment ID, or URL to analyse for impact?",
    "assign-tests":     "Which test cases should be assigned, and to whom?",
    "focus-mode":       "What should I focus on? (e.g. order type, feature, component)",
    "notify-teams":     "What message should I post, and to which channel?",
    "wiki-search":      "What should I search for in the wiki?",
}

# Zero-arg skills — route even on very short prompts
_DISAMBIG_QUESTION = "I'm not sure which skill you mean — could you be more specific? (e.g. 'find impact of change X', 'suggest tests for scenario Y', 'generate test for feature Z')"

_ZERO_ARG_SKILLS = frozenset({
    "standup-prep", "whats-next", "my-stats",
    "quality-status", "coverage-gap",
    "catalog", "my-routines", "end-of-day", "end-of-week",
})


def _discover_skill(t: str, original: str, repo_root: Optional[Path]) -> tuple[str, str, list]:
    """
    Return (skill_name, hitl_question, suggestions) by scoring all skills against the user's input.

    - skill_name non-empty → route to that skill
    - hitl_question non-empty → pause and ask user before running skill
    - suggestions non-empty → disambiguation HITL: user is asked to clarify; suggestions shown as chips
    """
    word_count = len(original.split())
    catalog = _load_skill_catalog(repo_root)

    if not catalog:
        # No snapshot — use a minimal hardcoded fallback so the agent still works
        skill, hitl_q = _legacy_skill_lookup(t, original)
        return skill, hitl_q, []

    # Tokenise input (words ≥3 chars)
    tokens = set(w.strip(".,?!'\"") for w in t.split() if len(w) >= 3)

    best_skill = ""
    best_score = 0.0

    for name, description in catalog:
        haystack = (name.replace("-", " ") + " " + description).lower()
        score = sum(1.0 for tok in tokens if tok in haystack)
        # Bonus: skill name words all present in input
        name_words = set(name.replace("-", " ").split())
        if name_words and name_words.issubset(tokens | set(t.split())):
            score += len(name_words) * 0.5
        if score > best_score:
            best_score = score
            best_skill = name

    # Require at least 2 matching tokens — but allow 1.0 for very short inputs (≤3 words)
    # where the match is unambiguous (best score is unique among candidates)
    if word_count <= 3:
        # For short inputs, require the best skill to have score > 0 AND be unique at that score
        if best_score < 1.0:
            return "", "", []
        # Check it's the only skill at this score level (unambiguous match)
        tied_skills = [
            n for n, d in catalog
            if sum(1.0 for tok in tokens if tok in (n.replace("-"," ")+" "+d).lower()) >= best_score
            and n != best_skill
        ]
        if len(tied_skills) > 2:  # ambiguous — return suggestions for HITL disambiguation
            # Return top candidates sorted by score + name familiarity
            candidates = [best_skill] + tied_skills[:3]
            return "", _DISAMBIG_QUESTION, candidates
    elif best_score < 2.0:
        return "", "", []

    hitl_q = ""
    if best_skill in _SKILL_ARGS_REQUIRED:
        has_args = word_count > 4
        if not has_args:
            hitl_q = _SKILL_ARGS_REQUIRED[best_skill]

    return best_skill, hitl_q, []


def _legacy_skill_lookup(t: str, original: str) -> tuple[str, str]:
    """Minimal hardcoded fallback used only when no skills snapshot is found."""
    word_count = len(original.split())
    _MAP = [
        (["coverage gap", "coverage gaps", "missing coverage"], "coverage-gap", False),
        (["standup", "stand-up", "morning brief"], "standup-prep", False),
        (["quality status"], "quality-status", False),
        (["smoke test"], "smoke-test", False),
        (["whats next", "what to work", "next priority"], "whats-next", False),
        (["suggest test", "suggest tests"], "suggest-tests", True),
        (["review test", "review this test"], "review-test", True),
        (["generate test", "create test", "write test"], "generate-test", True),
        (["find impact", "increment impact", "impact analysis"], "increment-impact", True),
        (["log result", "log test", "record result"], "log-result", True),
        (["raise defect", "create defect", "create bug"], "raise-defect", True),
        (["notify team", "post to teams", "send teams"], "notify-teams", True),
        (["wiki search", "search wiki"], "wiki-search", True),
        (["run bruno", "run api"], "run-bruno", False),
    ]
    for keywords, skill, needs_args in _MAP:
        if any(kw in t for kw in keywords):
            if word_count <= 3 and needs_args:
                return "", ""
            hitl_q = ""
            if needs_args and word_count <= 4:
                hitl_q = _SKILL_ARGS_REQUIRED.get(skill, "")
            return skill, hitl_q
    return "", ""


def _make_execute_node(repo_root: Path, runs_registry: dict, audit: "AuditLogger",
                       mcp_config_path: Optional[Path] = None,
                       skill_namespace: Optional[dict] = None):
    async def execute_node(state: AgentState) -> AgentState:
        plan        = list(state.get("plan", []))
        idx         = state.get("current_step_index", 0)
        actor       = state.get("actor", "unknown")
        run_id      = state.get("run_id", "")
        observations = list(state.get("observations", []))
        thought_stream = list(state.get("thought_stream", []))
        action_stream  = list(state.get("action_stream", []))
        defect_candidates = list(state.get("defect_candidates", []))

        if idx >= len(plan):
            return state

        # ── Dependency gate: if the previous step failed, block and ask user ──
        if idx > 0:
            prev_obs = next(
                (o for o in reversed(observations) if o.get("step_index") == idx - 1),
                None,
            )
            if prev_obs and not prev_obs.get("success", True):
                prev_step = dict(plan[idx - 1])
                curr_step = dict(plan[idx])
                blocked_msg = (
                    f"⚠ Step {idx}/{len(plan)} ({prev_step.get('description','')}) failed. "
                    f"Step {idx + 1} ({curr_step.get('description','')}) requires its output. "
                    "Skipping remaining steps — please check the error above and retry."
                )
                _emit_event(runs_registry, run_id, {
                    "type": "agent_warning",
                    "text": blocked_msg,
                    "step_index": idx,
                    "blocked_by_failure": True,
                    "failed_step": prev_step.get("description", ""),
                    "blocked_step": curr_step.get("description", ""),
                })
                # Mark all remaining steps as skipped
                for skip_idx in range(idx, len(plan)):
                    s = dict(plan[skip_idx])
                    s["status"] = "skipped"
                    plan[skip_idx] = PlanStep(**s)
                return {
                    **state,
                    "plan":               plan,
                    "observations":       observations,
                    "thought_stream":     thought_stream,
                    "action_stream":      action_stream,
                    "current_step_index": len(plan),  # force reflect
                    "defect_candidates":  defect_candidates,
                }

        step = dict(plan[idx])

        # ── HITL: pause and ask user if step needs args ──
        hitl_q = step.get("hitl_question", "")
        hitl_a = state.get("hitl_answer", "")
        if hitl_q and not hitl_a:
            # Emit question to UI and pause — UI will re-submit with hitl_answer
            _emit_event(runs_registry, run_id, {
                "type": "hitl",
                "question": hitl_q,
                "skill": step.get("skill", ""),
                "step_index": idx,
            })
            # Stash full state so resume_hitl can reinvoke from here
            paused = {**state, "hitl_pending": True, "hitl_question": hitl_q, "plan": plan}
            run_entry = runs_registry.get(run_id)
            if run_entry is not None:
                run_entry["hitl_pending"] = True
                run_entry["_paused_state"] = paused
            # Struggle monitor: HITL = agent was uncertain about args
            _struggle_record(repo_root, {
                "type":    "hitl",
                "skill":   step.get("skill", ""),
                "input":   state.get("input", "")[:200],
                "error":   f"HITL: {hitl_q[:200]}",
                "context": step.get("description", "")[:200],
                "actor":   actor,
                "run_id":  run_id,
            })
            return paused
        if hitl_a and hitl_q:
            # User answered — use their answer as args, clear HITL state
            step["args"] = hitl_a
            step.pop("hitl_question", None)
            plan[idx] = PlanStep(**step)

        step["status"] = "running"
        plan[idx] = PlanStep(**step)

        thought = f"Step {idx + 1}/{len(plan)}: {step['description']}"
        thought_stream.append(f"Thought: {thought}")
        _emit_event(runs_registry, run_id, {"type": "agent_thought", "thought": thought, "step_index": idx})

        skill = step.get("skill")
        # Derive args for dependent steps — never pass raw report output directly.
        # Each transition knows what the downstream skill actually needs.
        args  = step.get("args", "")
        if skill and idx > 0 and not args:
            prev_step    = dict(plan[idx - 1])
            prev_skill   = prev_step.get("skill", "")
            prev_content = prev_step.get("result_summary", "")
            if prev_content:
                args = _derive_args_for_skill(skill, prev_skill, prev_content)

        if skill:
            action = f"/{skill} {args}".strip()
            action_stream.append(f"Action: {action}")
            _emit_event(runs_registry, run_id, {"type": "agent_action", "text": action,
                                                "skill": skill, "args": args,
                                                "step_index": idx})
            audit.log_skill_invocation(skill, args, actor, run_id)

            # Knowledge freshness pre-skill check
            _FRESHNESS_SKILLS = {
                "generate-test", "review-test", "suggest-tests",
                "coverage-gap", "pre-release-audit",
            }
            if skill in _FRESHNESS_SKILLS:
                fresh = await _check_knowledge_freshness(skill, repo_root)
                if fresh.get("stale"):
                    _emit_event(runs_registry, run_id, {
                        "type": "agent_warning",
                        "text": (
                            f"⚠ Knowledge for '{skill}' may be stale "
                            f"({fresh.get('days_old', '?')} days old). "
                            "Consider /crawl-doc to refresh before proceeding."
                        ),
                    })

            content, success = await _run_skill(skill, args, repo_root, run_id, runs_registry,
                                                mcp_config_path=mcp_config_path,
                                                skill_namespace=skill_namespace or {})
            audit.log_skill_result(skill, actor, run_id, success)
        else:
            # No skill matched — call Claude directly with the full task text.
            mem_ctx  = state.get("memory_context", "")
            sys_hint = (
                "You are Quinn, an expert QE AI companion with deep knowledge "
                "of testing best practices, API testing, and quality engineering. "
                "Answer helpfully, concisely and with concrete actionable advice. "
                "Use markdown for formatting."
            )
            full_prompt = (
                f"{sys_hint}\n\n"
                + (f"<memory>\n{mem_ctx}\n</memory>\n\n" if mem_ctx else "")
                + step["description"]
            )
            action = f"Analysing: {step['description'][:80]}…"
            action_stream.append(f"Action: {action}")
            _emit_event(runs_registry, run_id, {"type": "action", "text": action})

            try:
                claude_bin = shutil.which("claude") or "claude"
                cmd = [
                    claude_bin, "-p",
                    "--dangerously-skip-permissions",
                    "--output-format", "stream-json",
                    "--verbose",
                    "--include-partial-messages",
                ]
                if mcp_config_path and mcp_config_path.exists():
                    cmd += ["--mcp-config", str(mcp_config_path), "--strict-mcp-config"]
                # Pass prompt via stdin to avoid OS arg-length limits
                cmd.append("-")

                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                    cwd=str(repo_root),
                    limit=4 * 1024 * 1024,
                )
                accumulated: list[str] = []
                streamed = False
                # Write prompt to stdin then close it
                proc.stdin.write(full_prompt.encode("utf-8"))
                await proc.stdin.drain()
                proc.stdin.close()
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
                                streamed = True
                                _emit_event(runs_registry, run_id, {"type": "text", "text": text})
                        elif evt.get("type") in ("result", "message_stop"):
                            final = evt.get("result", "")
                            if final:
                                accumulated.append(final)
                                if not streamed:
                                    _emit_event(runs_registry, run_id, {"type": "text", "text": final})
                            if evt.get("type") == "message_stop":
                                break
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        pass
                await proc.wait()
                content = "".join(accumulated) or "[No output from LLM]"
                success = proc.returncode == 0
            except Exception as exc:
                content = f"[LLM error: {exc}]"
                success = False

        obs_text = f"Observation: {content[:300]}"
        _emit_event(runs_registry, run_id, {
            "type": "agent_observation", "text": obs_text,
            "content": content[:500], "step_index": idx, "success": success,
        })

        obs = Observation(
            step_index=idx, source=skill or "llm",
            content=content, success=success, timestamp=_now(),
        )
        observations.append(obs)

        step["status"] = "done" if success else "failed"
        step["result_summary"] = content[:200]
        plan[idx] = PlanStep(**step)

        # ── Struggle monitor: record failure / good run ──────────────────────
        if skill:
            if not success:
                _struggle_record(repo_root, {
                    "type":    "skill_fail",
                    "skill":   skill,
                    "input":   state.get("input", "")[:200],
                    "error":   content[:300],
                    "context": step.get("description", "")[:200],
                    "actor":   actor,
                    "run_id":  run_id,
                })
            else:
                _struggle_good_run(repo_root, skill)

        # Detect FAIL for auto-defect — only for real test FAILs, not infra errors
        _is_infra_error = content.startswith("[Error running /") or content.startswith("[No output]")
        _has_test_fail  = (not success and not _is_infra_error and skill and
                           ("FAIL" in content.upper() or "FAILED" in content.upper() or
                            "result: FAIL" in content.lower()))
        if _has_test_fail:
            candidate = _build_defect_candidate(step, content, actor)
            if candidate:
                defect_candidates.append(candidate)
                _emit_event(runs_registry, run_id,
                            {"type": "defect_candidate", "draft": candidate})

        return {
            **state,
            "plan":              plan,
            "observations":      observations,
            "thought_stream":    thought_stream,
            "action_stream":     action_stream,
            "current_step_index": idx + 1,
            "defect_candidates": defect_candidates,
        }
    return execute_node


def _make_reflect_node(audit: "AuditLogger", repo_root: Optional[Path] = None):
    async def reflect_node(state: AgentState) -> AgentState:
        obs         = state.get("observations", [])
        actor       = state.get("actor", "unknown")
        run_id      = state.get("run_id", "")
        retry_count = state.get("retry_count", 0)

        all_ok = all(o.get("success", True) for o in obs)
        audit.log_graph_node("reflect", "entered", actor, run_id,
                             {"all_ok": all_ok, "retry_count": retry_count})

        # Struggle monitor: record retry attempt
        if not all_ok and retry_count > 0 and repo_root:
            failed_obs = [o for o in obs if not o.get("success", True)]
            for fo in failed_obs[:2]:
                _struggle_record(repo_root, {
                    "type":    "retry",
                    "skill":   fo.get("source", ""),
                    "input":   state.get("input", "")[:200],
                    "error":   fo.get("content", "")[:300],
                    "context": f"retry_count={retry_count}",
                    "actor":   actor,
                    "run_id":  run_id,
                })

        # Synthesize: build memory_updates from observations
        memory_updates = list(state.get("memory_updates", []))
        for obs_item in obs:
            content = obs_item.get("content", "")
            skill   = obs_item.get("source", "")
            if content and skill and skill not in ("llm", "guard"):
                memory_updates.append(MemoryUpdate(
                    memory_type="observation",
                    content=f"Ran /{skill}: {content[:200]}",
                    confidence=0.8,
                    context_tags=_extract_simple_tags(content),
                    skill_name=skill,
                ))

        return {**state, "memory_updates": memory_updates}
    return reflect_node


def _make_memory_update_node(injector: "MemoryInjector", audit: "AuditLogger"):
    async def memory_update_node(state: AgentState) -> AgentState:
        updates  = state.get("memory_updates", [])
        actor    = state.get("actor", "unknown")
        run_id   = state.get("run_id", "")
        team     = state.get("team", "")

        if updates:
            written = await injector.update_from_run(actor, run_id, updates, team or None)
            audit.log("memory_written", actor, run_id,
                      {"count": len(written), "items": written[:5]}, severity="info")

        return state
    return memory_update_node


# ---------------------------------------------------------------------------
# Routing functions
# ---------------------------------------------------------------------------

def route_after_guard(state: AgentState) -> str:
    return "blocked" if state.get("injection_blocked") else "memory_inject"


def route_after_execute(state: AgentState) -> str:
    plan = state.get("plan", [])
    idx  = state.get("current_step_index", 0)
    return "execute" if idx < len(plan) else "reflect"


def route_after_reflect(state: AgentState) -> str:
    retry_count = state.get("retry_count", 0)
    obs         = state.get("observations", [])
    failed      = [o for o in obs if not o.get("success", True)]

    # Retry at most once if the last step failed and we haven't retried yet
    if failed and retry_count < 1:
        return "execute"
    return "memory_update"


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------

def build_graph(
    repo_root: Path,
    store: "MemoryStore",
    injector: "MemoryInjector",
    guard: "PromptInjectionGuard",
    audit: "AuditLogger",
    runs_registry: Optional[dict] = None,
    mcp_config_path: Optional[Path] = None,
    skill_namespace: Optional[dict] = None,
):
    """
    Build and compile the LangGraph StateGraph.
    Returns a compiled graph (or a FallbackGraph if langgraph is not installed).
    """
    if runs_registry is None:
        runs_registry = {}
    if skill_namespace is None:
        skill_namespace = {}

    try:
        from langgraph.graph import StateGraph, END
        from langgraph.checkpoint.memory import MemorySaver

        builder = StateGraph(AgentState)

        builder.add_node("guard",          _make_guard_node(guard, audit))
        builder.add_node("blocked",        _make_blocked_node(audit))
        builder.add_node("memory_inject",  _make_memory_inject_node(injector, repo_root, runs_registry))
        builder.add_node("plan",           _make_plan_node(repo_root, runs_registry))
        builder.add_node("execute",        _make_execute_node(repo_root, runs_registry, audit, mcp_config_path, skill_namespace))
        builder.add_node("reflect",        _make_reflect_node(audit, repo_root))
        builder.add_node("memory_update",  _make_memory_update_node(injector, audit))

        builder.set_entry_point("guard")

        builder.add_conditional_edges("guard", route_after_guard, {
            "blocked":       "blocked",
            "memory_inject": "memory_inject",
        })
        builder.add_edge("blocked",       END)
        builder.add_edge("memory_inject", "plan")
        builder.add_edge("plan",          "execute")

        builder.add_conditional_edges("execute", route_after_execute, {
            "execute": "execute",
            "reflect": "reflect",
        })
        builder.add_conditional_edges("reflect", route_after_reflect, {
            "execute":       "execute",
            "memory_update": "memory_update",
        })
        builder.add_edge("memory_update", END)

        checkpointer = MemorySaver()
        return builder.compile(checkpointer=checkpointer)

    except ImportError:
        return _FallbackGraph(repo_root, injector, guard, audit, runs_registry,
                              mcp_config_path, skill_namespace)


# ---------------------------------------------------------------------------
# Fallback graph (when langgraph not installed — runs steps sequentially)
# ---------------------------------------------------------------------------

class _FallbackGraph:
    """Minimal sequential execution when langgraph is not installed."""

    def __init__(self, repo_root, injector, guard, audit, runs_registry,
                 mcp_config_path=None, skill_namespace=None):
        self._repo_root       = repo_root
        self._injector        = injector
        self._guard           = guard
        self._audit           = audit
        self._runs            = runs_registry
        self._mcp_config_path = mcp_config_path
        self._skill_namespace = skill_namespace or {}

    async def ainvoke(self, state: AgentState, config: dict = None) -> AgentState:
        actor  = state.get("actor", "unknown")
        run_id = state.get("run_id", "")

        # guard
        scan = self._guard.scan(state.get("input", ""), "user_input", actor)
        if scan.blocked:
            _emit_event(self._runs, run_id,
                        {"type": "security_blocked", "text": scan.user_message})
            return {**state, "injection_blocked": True}

        # memory inject
        mem_path = self._repo_root / ".claude" / "user-memory.local.md"
        ctx = await self._injector.build_context(
            actor, state.get("input", ""), team=state.get("team"), user_memory_path=mem_path
        )
        state = {**state, "memory_context": ctx}

        # plan
        plan = _decompose_task(state.get("input", ""), ctx)
        state = {**state, "plan": plan, "current_step_index": 0}

        # execute all steps
        exec_node = _make_execute_node(self._repo_root, self._runs, self._audit,
                                       self._mcp_config_path, self._skill_namespace)
        for i in range(len(plan)):
            state = {**state, "current_step_index": i}
            state = await exec_node(state)

        # reflect + memory update
        reflect = _make_reflect_node(self._audit, self._repo_root)
        state = await reflect(state)
        mem_upd = _make_memory_update_node(self._injector, self._audit)
        state = await mem_upd(state)
        return state


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _emit_event(runs_registry: dict, run_id: str, event: dict) -> None:
    """Push an event into the _RUNS registry and wake SSE waiters."""
    if not run_id or run_id not in runs_registry:
        return
    run = runs_registry[run_id]
    run["events"].append(event)
    for w in run.get("waiters", []):
        try:
            w.set()
        except Exception:
            pass


async def _run_skill(
    skill: str, args: str, repo_root: Path, run_id: str, runs_registry: dict,
    mcp_config_path: Optional[Path] = None,
    skill_namespace: Optional[dict] = None,
) -> tuple[str, bool]:
    """
    Run a Claude CLI skill and return (output_text, success).
    Mirrors _spawn_run() in app.py — skills are still executed via claude -p.
    Output is streamed into runs_registry for SSE delivery while also accumulated.
    """
    claude_bin = shutil.which("claude") or "claude"
    # Resolve namespace (e.g. coverage-gap → catalog:coverage-gap)
    ns_map = skill_namespace or {}
    qualified = ns_map.get(skill, skill)
    prompt = f"/{qualified} {args}".strip()

    cmd = [
        claude_bin, "-p",
        "--dangerously-skip-permissions",
        "--output-format", "stream-json",
        "--verbose",
        # NOTE: --include-partial-messages omitted here — it produces very large
        # JSON lines that exceed asyncio's readline 64KB limit in sub-skill runs.
    ]
    if mcp_config_path and mcp_config_path.exists():
        cmd += ["--mcp-config", str(mcp_config_path), "--strict-mcp-config"]
    cmd.append(prompt)

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=str(repo_root),
            limit=4 * 1024 * 1024,  # 4 MB per line — prevents separator-not-found errors
        )
        accumulated = []
        streamed_chunks = False  # True once any content_block_delta text was emitted
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            try:
                evt = json.loads(line.decode("utf-8", errors="replace"))
                if evt.get("type") == "content_block_delta":
                    delta = evt.get("delta", {})
                    text  = delta.get("text") or delta.get("partial_json", "")
                    if text:
                        accumulated.append(text)
                        streamed_chunks = True
                        _emit_event(runs_registry, run_id, {"type": "text", "text": text})
                elif evt.get("type") in ("result", "message_stop"):
                    final = evt.get("result", "")
                    if final:
                        accumulated.append(final)
                        # If no streaming chunks were emitted, the chat bubble has no
                        # text yet — emit the result now so it appears in the bubble.
                        if not streamed_chunks:
                            _emit_event(runs_registry, run_id, {"type": "text", "text": final})
                    if evt.get("type") == "message_stop":
                        break
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass

        await proc.wait()
        output = "".join(accumulated)
        return (output or "[No output]", proc.returncode == 0)

    except Exception as exc:
        return (f"[Error running /{skill}: {exc}]", False)


async def _check_knowledge_freshness(skill_name: str, repo_root: Path) -> dict:
    """Run knowledge-freshness.js --check --skill <name>, return stale info."""
    script = repo_root / ".claude" / "scripts" / "knowledge-freshness.js"
    if not script.exists():
        return {"stale": False}
    try:
        proc = await asyncio.create_subprocess_exec(
            "node", str(script), "--check", "--skill", skill_name,
            "--json",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(repo_root),
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10)
        text = stdout.decode("utf-8", errors="replace").strip()
        for ch in ("{", "["):
            idx = text.find(ch)
            if idx >= 0:
                try:
                    return json.loads(text[idx:])
                except json.JSONDecodeError:
                    pass
    except Exception:
        pass
    return {"stale": False}


def _build_defect_candidate(step: dict, content: str, actor: str) -> Optional[DefectCandidate]:
    skill = step.get("skill") or ""
    desc  = step.get("description", "")
    if not skill and not desc:
        return None
    jira_body = (
        f"*Summary:* Step '{desc}' failed\n"
        f"*Skill:* {skill}\n"
        f"*Error snippet:* {content[:300]}\n"
        f"*Reported by:* {actor}\n"
        f"*Auto-generated* by QE Test Suite agentic defect detection."
    )
    return DefectCandidate(
        test_id=step.get("test_id", ""),
        step=desc,
        error=content[:200],
        skill=skill,
        jira_body=jira_body,
    )


def _derive_args_for_skill(skill: str, prev_skill: str, prev_output: str) -> str:
    """
    Derive a clean, targeted arg string for `skill` from the previous step's output.
    Never passes raw report text — each transition knows what the next skill needs.
    """
    import re as _re

    # coverage-gap → generate-test: extract the first uncovered gap scenario
    if skill == "generate-test" and prev_skill == "coverage-gap":
        # Look for gap rows in the markdown table or gap description lines
        for pattern in (
            r"\|\s*([A-Z0-9\-]+)\s*\|\s*([^|]+?)\s*\|",   # table row with ID and description
            r"Gap[:\s]+([^\n]{10,80})",                      # "Gap: ..." line
            r"\*\*([^*]{10,80})\*\*",                        # bolded gap description
            r"-\s+(missing|no test|gap)[:\s]+([^\n]{10,60})", # bullet gap
        ):
            m = _re.search(pattern, prev_output, _re.IGNORECASE)
            if m:
                parts = [g.strip() for g in m.groups() if g and g.strip()]
                candidate = " ".join(parts)
                if len(candidate) > 8:
                    return candidate

        return "top coverage gap scenario"

    # smoke-test → assign-tests: extract test IDs from smoke output
    if skill == "assign-tests" and prev_skill == "smoke-test":
        ids = _re.findall(r"\bTC-[A-Z]{2,5}-\d{3,}\b", prev_output)
        if ids:
            return " ".join(ids[:10])
        return ""  # no args — assign-tests works without

    # suggest-tests → generate-test: use the first suggestion as scenario
    if skill == "generate-test" and prev_skill == "suggest-tests":
        # First numbered line or first bullet
        m = _re.search(r"(?:^|\n)\s*(?:\d+\.|[-*])\s+(.{10,120})", prev_output)
        if m:
            return m.group(1).strip()
        return prev_output[:120].strip()

    # coverage-gap → suggest-tests: pass the context
    if skill == "suggest-tests" and prev_skill == "coverage-gap":
        return "coverage gaps"

    # Default: no args — let the skill run standalone rather than pass garbage
    return ""


def _extract_simple_tags(text: str) -> list[str]:
    import re
    tags = set()
    # Extract test IDs
    for m in re.finditer(r"\bTC-[A-Z]{2,5}-\d{3,}\b", text, re.IGNORECASE):
        tags.add(m.group().upper())
    # Extract generic identifiers like system codes (3-letter uppercase tokens)
    for m in re.finditer(r"\b([A-Z]{2,5}\d{1,3})\b", text):
        tags.add(m.group().upper())
    return sorted(tags)
