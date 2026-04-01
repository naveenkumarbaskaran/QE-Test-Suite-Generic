"""
QE Test Suite — Agentic Runtime
========================================
ReACT + LangGraph + Anthropic SDK agentic layer on top of the Claude skills ecosystem.

Packages:
  agents.security  — prompt injection guard, audit logging, SQL validation
  agents.memory    — cross-session SQLite memory store + retrieval
  agents.core      — LangGraph state machine + ReACT loop
  agents.skills    — skill registry, executor, validator
  agents.tools     — MCP + skill + analytics tool wrappers
"""

from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
WORKSPACE = REPO_ROOT / "workspace"
AGENTS_DIR = REPO_ROOT / "agents"
