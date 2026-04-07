"""
MCP server registry — maps tool names and server names to metadata.

Each ServerMeta describes one MCP server: its name, auth type, the tools
it exposes, and whether it is a vendor-managed service.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ServerMeta:
    name: str
    auth_type: str          # "cookie" | "bearer" | "oauth" | "session" | "none"
    tools: list[str]        # tool function names exposed by this server
    base_url: Optional[str] = None
    health_check_cmd: Optional[str] = None  # passed to mcp-health.js --ready
    is_vendor: bool = False  # True for third-party managed servers (github, jira, etc.)


# ── Registry ──────────────────────────────────────────────────────────────────
# Keys match the mcpServers keys in .mcp.json
REGISTRY: dict[str, ServerMeta] = {
    "github": ServerMeta(
        name="github",
        auth_type="bearer",
        is_vendor=True,
        tools=[
            "get_me", "create_repository", "create_branch",
            "list_branches", "list_commits", "get_commit",
            "create_pull_request", "list_pull_requests", "update_pull_request",
            "merge_pull_request", "search_pull_requests",
            "issue_read", "issue_write", "search_issues",
            "search_repositories", "search_code", "search_users",
            "get_file_contents", "create_or_update_file", "push_files",
            "delete_file", "fork_repository", "add_issue_comment",
        ],
    ),
    "jira": ServerMeta(
        name="jira",
        auth_type="bearer",
        is_vendor=True,
        tools=[
            "jira_get_issue", "jira_search_issues", "jira_create_issue",
            "jira_update_issue", "jira_add_comment", "jira_get_projects",
            "jira_get_transitions", "jira_transition_issue",
        ],
    ),
    "confluence": ServerMeta(
        name="confluence",
        auth_type="bearer",
        is_vendor=True,
        tools=[
            "confluence_search", "confluence_get_page", "confluence_create_page",
            "confluence_update_page", "confluence_get_space",
        ],
    ),
    "figma": ServerMeta(
        name="figma",
        auth_type="oauth",
        is_vendor=True,
        tools=["figma_get_file", "figma_get_node", "figma_list_projects"],
    ),
}

# ── Reverse index: tool name → server name ────────────────────────────────────
_TOOL_TO_SERVER: dict[str, str] = {}
for _srv_name, _srv in REGISTRY.items():
    for _tool in _srv.tools:
        _TOOL_TO_SERVER[_tool] = _srv_name


def server_for_tool(tool_name: str) -> Optional[ServerMeta]:
    """Return the ServerMeta that owns this tool, or None if unknown."""
    srv_name = _TOOL_TO_SERVER.get(tool_name)
    return REGISTRY.get(srv_name) if srv_name else None
