"""
LangGraph AgentState schema and supporting TypedDicts.

AgentState is the single source of truth flowing through every node in the graph.
All fields are optional-safe — nodes that don't touch a field leave it unchanged.

Usage:
    from agents.core.state import AgentState, PlanStep, Observation, MemoryUpdate
"""
from __future__ import annotations

from typing import Annotated, Any, Optional
from typing_extensions import TypedDict

try:
    from langgraph.graph.message import add_messages
    _LANGGRAPH_AVAILABLE = True
except ImportError:
    _LANGGRAPH_AVAILABLE = False
    def add_messages(left, right):  # type: ignore[misc]
        return (left or []) + (right or [])


class PlanStep(TypedDict, total=False):
    index:          int
    description:    str
    skill:          Optional[str]   # None = direct LLM answer, else skill name e.g. "coverage-gap"
    args:           str             # args to pass to the skill
    status:         str             # pending | running | done | failed | skipped
    result_summary: str             # short summary of the step's outcome
    hitl_question:  str             # if set, pause and ask user this before executing


class Observation(TypedDict, total=False):
    step_index: int
    source:     str    # skill name or "llm" or "guard"
    content:    str    # full output
    success:    bool
    timestamp:  str


class MemoryUpdate(TypedDict, total=False):
    memory_type:    str            # observation | preference | pattern | team_dynamics
    content:        str
    confidence:     float          # 0.0 – 1.0
    context_tags:   list[str]
    test_id:        Optional[str]
    skill_name:     Optional[str]
    system:         Optional[str]
    category:       Optional[str]  # for preferences / team_dynamics
    key:            Optional[str]  # for preferences
    skills:         list[str]      # for patterns
    trigger:        Optional[str]  # for patterns
    pattern_subtype: Optional[str]


class AuditEntry(TypedDict, total=False):
    timestamp:  str
    event_type: str
    actor:      str
    details:    dict[str, Any]
    run_id:     str


class DefectCandidate(TypedDict, total=False):
    test_id:     str
    step:        str
    error:       str
    skill:       str
    jira_body:   str    # pre-formatted issue body


class AgentState(TypedDict, total=False):
    # Core conversation
    messages:           Annotated[list, add_messages]
    input:              str                  # original user input

    # Planning
    plan:               list[PlanStep]
    current_step_index: int                  # which PlanStep we're executing

    # Execution state
    observations:       list[Observation]    # results from each executed step
    tool_results:       list[dict[str, Any]] # raw outputs

    # Memory
    memory_context:     str                  # injected context string from SQLite
    memory_updates:     list[MemoryUpdate]   # what to write to SQLite after run

    # Security
    audit_trail:        list[AuditEntry]
    injection_blocked:  bool
    blocked_reason:     str

    # Streaming / UI
    run_id:             str                  # links to _RUNS[run_id] in app.py
    thought_stream:     list[str]            # Thought: texts emitted during ReACT
    action_stream:      list[str]            # Action: texts
    observation_stream: list[str]            # Observation: texts

    # Intelligence
    nudges_triggered:   list[str]            # nudge IDs that fired this session
    defect_candidates:  list[DefectCandidate]  # FAIL steps → auto-draft defect
    knowledge_stale:    bool                 # if knowledge freshness check flagged staleness

    # User/session context
    actor:              str                  # user_id
    team:               str                  # e.g. "Alpha"
    retry_count:        int                  # how many times reflect_node decided to retry

    # HITL (Human-in-the-Loop)
    hitl_pending:       bool                 # True while waiting for user to answer a clarifying question
    hitl_question:      str                  # the question asked of the user
    hitl_answer:        str                  # the user's answer (filled in before resuming)
