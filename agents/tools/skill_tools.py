"""
LangChain BaseTool wrappers for all Claude skills.

Each skill becomes a LangChain tool that the planning LLM can call via tool_use.
The actual execution still goes through the claude CLI (agents/core/graph._run_skill)
for full compatibility with the existing skill ecosystem.

Usage:
    from agents.tools.skill_tools import build_skill_tools, get_skill_tool
    tools = build_skill_tools(repo_root, runs_registry)
    # Pass tools to LangChain/LangGraph agent for tool_use
"""
from __future__ import annotations

import json
import shutil
import asyncio
from pathlib import Path
from typing import Any, Optional, Type

from agents.skills.registry import REGISTRY, SkillMeta
from agents.security.guard import PromptInjectionGuard
from agents.security.audit import AuditLogger


try:
    from langchain_core.tools import BaseTool
    from pydantic import BaseModel, Field
    _LANGCHAIN_AVAILABLE = True
except ImportError:
    _LANGCHAIN_AVAILABLE = False


def _make_skill_tool_class(
    meta: SkillMeta,
    repo_root: Path,
    runs_registry: dict,
    guard: Optional[PromptInjectionGuard] = None,
    audit: Optional[AuditLogger] = None,
):
    """Dynamically create a LangChain BaseTool subclass for a skill."""

    if not _LANGCHAIN_AVAILABLE:
        return None

    class SkillArgsSchema(BaseModel):
        args: str = Field(default="", description=f"Arguments for /{meta.name}. {meta.args_hint}")
        run_id: str = Field(default="", description="Run ID for event streaming (optional)")

    class SkillTool(BaseTool):
        name: str = meta.name
        description: str = f"{meta.description}. Invokes the /{meta.name} skill."
        args_schema: Type[BaseModel] = SkillArgsSchema
        return_direct: bool = False

        def _run(self, args: str = "", run_id: str = "", **kwargs) -> str:
            return asyncio.get_event_loop().run_until_complete(
                self._arun(args=args, run_id=run_id)
            )

        async def _arun(self, args: str = "", run_id: str = "", **kwargs) -> str:
            actor = "agent"

            # Security: validate args before running
            if guard:
                scan = guard.scan(args, context=f"skill_args:{meta.name}", actor=actor)
                if scan.blocked:
                    return f"[BLOCKED] {scan.user_message}"

            if audit:
                audit.log_skill_invocation(meta.name, args, actor, run_id)

            content, success = await _exec_skill(meta.name, args, repo_root, run_id, runs_registry)

            if audit:
                audit.log_skill_result(meta.name, actor, run_id, success)

            return content

    SkillTool.__name__ = f"SkillTool_{meta.name.replace('-', '_')}"
    return SkillTool


async def _exec_skill(
    skill: str, args: str, repo_root: Path, run_id: str, runs_registry: dict
) -> tuple[str, bool]:
    """Run a skill via claude CLI subprocess."""
    claude_bin = shutil.which("claude") or "claude"
    prompt     = f"/{skill} {args}".strip()

    try:
        proc = await asyncio.create_subprocess_exec(
            claude_bin, "-p",
            "--dangerously-skip-permissions",
            "--output-format", "stream-json",
            "--verbose",
            prompt,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=str(repo_root),
        )
        accumulated: list[str] = []
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            try:
                evt = json.loads(line.decode("utf-8", errors="replace"))
                if evt.get("type") == "content_block_delta":
                    text = (evt.get("delta") or {}).get("text", "")
                    if text:
                        accumulated.append(text)
                elif evt.get("type") == "result":
                    text = evt.get("result", "")
                    if text:
                        accumulated.append(text)
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
        await proc.wait()
        output = "".join(accumulated)
        return (output or "[No output]", proc.returncode == 0)
    except Exception as exc:
        return (f"[Error running /{skill}: {exc}]", False)


def build_skill_tools(
    repo_root: Path,
    runs_registry: dict,
    guard: Optional[PromptInjectionGuard] = None,
    audit: Optional[AuditLogger] = None,
    categories: Optional[list[str]] = None,
) -> list:
    """
    Build LangChain tool instances for all (or selected-category) skills.
    Returns empty list if LangChain is not installed.
    """
    if not _LANGCHAIN_AVAILABLE:
        return []

    tools = []
    for meta in REGISTRY.values():
        if categories and meta.category not in categories:
            continue
        tool_class = _make_skill_tool_class(meta, repo_root, runs_registry, guard, audit)
        if tool_class:
            tools.append(tool_class())

    return tools


def get_skill_tool(
    skill_name: str,
    repo_root: Path,
    runs_registry: dict,
    guard: Optional[PromptInjectionGuard] = None,
    audit: Optional[AuditLogger] = None,
) -> Optional[Any]:
    """Get a single LangChain tool for a specific skill name."""
    if not _LANGCHAIN_AVAILABLE:
        return None
    meta = REGISTRY.get(skill_name)
    if not meta:
        return None
    tool_class = _make_skill_tool_class(meta, repo_root, runs_registry, guard, audit)
    return tool_class() if tool_class else None
