"""
Auth manager — checks and refreshes auth state per MCP server.

Does NOT drive a browser. Instead it reads the local state that the
respective authenticate tools have already written:
  - cookie servers  → checks workspace/auth_cookies.json mtime
  - bearer servers  → checks for token in env / ~/.claude/auth_tokens.json
  - oauth servers   → checks ~/.claude/figma_token.json
  - session servers → checks for existing session cookie files

The gateway uses this to gate calls and return 401-equivalent errors
before even trying to invoke the tool, so callers can trigger re-auth
immediately rather than waiting for a timeout.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone, timedelta
from enum import Enum
from pathlib import Path
from typing import Optional

from .registry import ServerMeta


class AuthStatus(str, Enum):
    OK       = "ok"
    EXPIRED  = "expired"
    MISSING  = "missing"
    UNKNOWN  = "unknown"


_COOKIE_FILES = [
    Path.home() / ".claude" / "auth_cookies.json",
    Path("/tmp") / "auth_cookies.json",
    Path.home() / ".config" / "mcp-auth" / "cookies.json",
]

_TOKEN_FILE = Path.home() / ".claude" / "auth_tokens.json"

# Cookie freshness: sessions typically expire after 8 h
_COOKIE_MAX_AGE_H = 8


class AuthManager:
    """
    Checks auth state for any registered MCP server.
    Lightweight: only reads local files, never opens a browser.
    """

    def __init__(self, repo_root: Path) -> None:
        self._repo_root = repo_root
        # Cache results for 60s to avoid hammering the filesystem
        self._cache: dict[str, tuple[datetime, AuthStatus, str]] = {}

    def check(self, server: ServerMeta) -> tuple[AuthStatus, str]:
        """
        Returns (status, human_readable_reason).
        Results are cached for 60 s.
        """
        now = datetime.now(tz=timezone.utc)
        cached = self._cache.get(server.name)
        if cached and (now - cached[0]).total_seconds() < 60:
            return cached[1], cached[2]

        status, reason = self._check_uncached(server)
        self._cache[server.name] = (now, status, reason)
        return status, reason

    def invalidate(self, server_name: str) -> None:
        self._cache.pop(server_name, None)

    # ── Per-auth-type checks ────────────────────────────────────────────────

    def _check_uncached(self, server: ServerMeta) -> tuple[AuthStatus, str]:
        atype = server.auth_type
        if atype == "cookie":
            return self._check_cookie(server)
        if atype == "bearer":
            return self._check_bearer(server)
        if atype == "oauth":
            return self._check_oauth(server)
        if atype == "session":
            return self._check_session(server)
        if atype == "none":
            return AuthStatus.OK, "no auth required"
        return AuthStatus.UNKNOWN, f"unknown auth type: {atype}"

    def _check_cookie(self, server: ServerMeta) -> tuple[AuthStatus, str]:
        """Cookie auth — look for any auth_cookies.json that was written recently."""
        candidate_files = list(_COOKIE_FILES)
        # Also check workspace-level cookies
        ws_cookies = self._repo_root / "workspace" / "auth_cookies.json"
        candidate_files.append(ws_cookies)

        for path in candidate_files:
            if not path.exists():
                continue
            try:
                mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
                age_h = (datetime.now(tz=timezone.utc) - mtime).total_seconds() / 3600
                if age_h > _COOKIE_MAX_AGE_H:
                    return AuthStatus.EXPIRED, f"Auth cookies older than {_COOKIE_MAX_AGE_H}h ({path.name})"

                # Also try to parse and check the cookies themselves
                data = json.loads(path.read_text(encoding="utf-8"))
                if not data:
                    return AuthStatus.EXPIRED, "cookie file is empty"
                return AuthStatus.OK, f"Auth cookies valid ({path.name}, age {age_h:.1f}h)"
            except Exception:
                continue

        return AuthStatus.MISSING, "no auth cookie file found — run the server authenticate tool first"

    def _check_bearer(self, server: ServerMeta) -> tuple[AuthStatus, str]:
        """Bearer token auth — GitHub PAT, Jira token, or similar."""
        if server.name == "github":
            # Check env var first
            if os.environ.get("GITHUB_PAT") or os.environ.get("GITHUB_TOKEN"):
                return AuthStatus.OK, "GitHub PAT found in env"
            # Check mcp.json for inline token (legacy)
            mcp_json = self._repo_root / ".mcp.json"
            if mcp_json.exists():
                try:
                    cfg = json.loads(mcp_json.read_text(encoding="utf-8"))
                    gh = cfg.get("mcpServers", {}).get("github", {})
                    headers = gh.get("headers", {})
                    auth = headers.get("Authorization", "")
                    if auth and "${GITHUB_PAT}" not in auth and len(auth) > 20:
                        return AuthStatus.OK, "GitHub PAT in .mcp.json"
                except Exception:
                    pass
            return AuthStatus.MISSING, "GITHUB_PAT not set and not found in .mcp.json"

        if server.name in ("jira", "confluence"):
            # Check env vars for Atlassian token
            if os.environ.get("JIRA_TOKEN") or os.environ.get("ATLASSIAN_TOKEN"):
                return AuthStatus.OK, f"{server.name} token found in env"
            # Check token file
            if _TOKEN_FILE.exists():
                try:
                    tokens = json.loads(_TOKEN_FILE.read_text(encoding="utf-8"))
                    tok = tokens.get(server.name) or tokens.get("atlassian")
                    if tok:
                        exp = tok.get("expires_at") if isinstance(tok, dict) else None
                        if exp:
                            exp_dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
                            if exp_dt < datetime.now(tz=timezone.utc):
                                return AuthStatus.EXPIRED, f"{server.name} token expired"
                        return AuthStatus.OK, f"{server.name} token found ({_TOKEN_FILE.name})"
                except Exception:
                    pass
            return AuthStatus.MISSING, f"{server.name} token not found — run /health --fix"

        if server.name == "msteams":
            # Look for Graph token in auth_tokens.json
            if _TOKEN_FILE.exists():
                try:
                    tokens = json.loads(_TOKEN_FILE.read_text(encoding="utf-8"))
                    graph = tokens.get("graph", tokens.get("teams"))
                    if graph:
                        # Check expiry if present
                        exp = graph.get("expires_at")
                        if exp:
                            exp_dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
                            if exp_dt < datetime.now(tz=timezone.utc):
                                return AuthStatus.EXPIRED, "Teams Graph token expired"
                        return AuthStatus.OK, f"Teams Graph token found ({_TOKEN_FILE.name})"
                except Exception:
                    pass
            return AuthStatus.MISSING, "Teams Graph token not found — run /health --fix"

        return AuthStatus.UNKNOWN, f"unknown bearer server: {server.name}"

    def _check_oauth(self, server: ServerMeta) -> tuple[AuthStatus, str]:
        """OAuth token — currently only Figma."""
        figma_token_file = Path.home() / ".claude" / "figma_token.json"
        if figma_token_file.exists():
            try:
                data = json.loads(figma_token_file.read_text(encoding="utf-8"))
                if data.get("access_token"):
                    exp = data.get("expires_at")
                    if exp:
                        exp_dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
                        if exp_dt < datetime.now(tz=timezone.utc):
                            return AuthStatus.EXPIRED, "Figma OAuth token expired"
                    return AuthStatus.OK, "Figma OAuth token valid"
            except Exception:
                pass
        return AuthStatus.MISSING, "Figma not authenticated — run mcp__figma__authenticate"

    def _check_session(self, server: ServerMeta) -> tuple[AuthStatus, str]:
        """Session-based auth — check if session cookie file exists and is fresh."""
        session_cookie_files = [
            Path.home() / ".claude" / f"{server.name}_cookies.json",
            Path("/tmp") / f"{server.name}_cookies.json",
        ]
        for path in session_cookie_files:
            if path.exists():
                try:
                    mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
                    age_h = (datetime.now(tz=timezone.utc) - mtime).total_seconds() / 3600
                    if age_h > _COOKIE_MAX_AGE_H:
                        return AuthStatus.EXPIRED, f"{server.name} session expired ({age_h:.1f}h old)"
                    return AuthStatus.OK, f"{server.name} session valid ({age_h:.1f}h old)"
                except Exception:
                    pass
        return AuthStatus.MISSING, f"{server.name} not authenticated — run the authenticate tool"
