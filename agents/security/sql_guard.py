"""
SQL Validator for /query skill.

Only SELECT, WITH (CTE), and CALL (stored procedure) statements are allowed.
All DML (INSERT/UPDATE/DELETE/DROP/...) is blocked.

This guard runs before the query skill invokes any MCP so destructive
queries never reach the live system.

Usage:
    from agents.security.sql_guard import SQLValidator
    validator = SQLValidator(audit_logger)
    result = validator.validate(query, actor="your-username", run_id="abc")
    if not result.allowed:
        raise ValueError(result.reason)
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from agents.security.audit import AuditLogger


# Allowed statement openers (case-insensitive, after stripping leading whitespace/comments)
_ALLOWED_STARTERS = frozenset(["select", "with", "call"])

# Blocked keywords — if any appear as whole words in the normalised query, reject
_BLOCKED_KEYWORDS = frozenset([
    "insert",
    "update",
    "delete",
    "drop",
    "create",
    "alter",
    "truncate",
    "merge",
    "replace",
    "exec",
    "execute",
    "grant",
    "revoke",
    "into",       # catches INSERT INTO and SELECT INTO
    "xp_",        # SQL Server extended procedures
    "sp_",        # SQL Server stored procedures
    "openrowset",
    "opendatasource",
    "bulk",
])

# Strip line comments (-- ...) and block comments (/* ... */)
_COMMENT_RE = re.compile(r"(--[^\n]*|/\*.*?\*/)", re.DOTALL)
# Collapse whitespace
_WS_RE = re.compile(r"\s+")


@dataclass
class ValidationResult:
    allowed: bool
    reason: str = ""
    normalised_preview: str = ""


class SQLValidator:
    """
    Validates SQL queries for the /query skill.
    Allows: SELECT, WITH (CTE), CALL
    Blocks: all DML, DDL, TCL, and shell-injection patterns.
    """

    def __init__(self, audit_logger: Optional["AuditLogger"] = None) -> None:
        self._audit = audit_logger

    def validate(self, query: str, actor: str = "", run_id: str = "") -> ValidationResult:
        if not query or not query.strip():
            result = ValidationResult(allowed=False, reason="Empty query.")
            return result

        normalised = self._normalise(query)
        preview    = normalised[:120]

        # 1. Check the statement starts with an allowed keyword
        first_word = normalised.split()[0].lower() if normalised.split() else ""
        if first_word not in _ALLOWED_STARTERS:
            result = ValidationResult(
                allowed=False,
                reason=(
                    f"Statement type '{first_word.upper()}' is not allowed. "
                    "Only SELECT, WITH, and CALL queries are permitted on live systems."
                ),
                normalised_preview=preview,
            )
            self._log(query, actor, run_id, allowed=False, reason=result.reason)
            return result

        # 2. Check for blocked keywords anywhere in the normalised query
        words_in_query = set(re.findall(r"\b\w+\b", normalised.lower()))
        blocked_found  = words_in_query & _BLOCKED_KEYWORDS
        if blocked_found:
            labels = ", ".join(sorted(blocked_found)).upper()
            result = ValidationResult(
                allowed=False,
                reason=(
                    f"Query contains blocked keyword(s): {labels}. "
                    "Destructive SQL statements are not permitted."
                ),
                normalised_preview=preview,
            )
            self._log(query, actor, run_id, allowed=False, reason=result.reason)
            return result

        # 3. Check for shell injection markers
        if re.search(r"[`'\"]\s*;", query):
            result = ValidationResult(
                allowed=False,
                reason="Query contains potential shell injection pattern (quote+semicolon).",
                normalised_preview=preview,
            )
            self._log(query, actor, run_id, allowed=False, reason=result.reason)
            return result

        result = ValidationResult(allowed=True, normalised_preview=preview)
        self._log(query, actor, run_id, allowed=True, reason="")
        return result

    @staticmethod
    def _normalise(query: str) -> str:
        # Remove comments, collapse whitespace
        no_comments = _COMMENT_RE.sub(" ", query)
        return _WS_RE.sub(" ", no_comments).strip()

    def _log(self, query: str, actor: str, run_id: str, allowed: bool, reason: str) -> None:
        if self._audit:
            self._audit.log_sql_validation(query, actor, allowed, reason, run_id)
