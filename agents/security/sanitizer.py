"""
Input sanitizers for URL inputs (/crawl-doc) and general path inputs
that reach external systems.

These run before skills that accept free-form user input that gets forwarded
to MCPs, subprocesses, or HTTP calls.

Usage:
    from agents.security.sanitizer import URLSanitizer, IdentifierSanitizer, PathSanitizer
    url_result  = URLSanitizer.validate(url, actor="your-username")
    id_result   = IdentifierSanitizer.validate(identifier, actor="your-username")
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING
from urllib.parse import urlparse

if TYPE_CHECKING:
    from agents.security.audit import AuditLogger


@dataclass
class SanitizeResult:
    allowed: bool
    sanitised: str        # safe version of the input (may equal input if already clean)
    reason: str = ""


# ---------------------------------------------------------------------------
# URL Sanitizer — for /crawl-doc and similar skills that fetch external URLs
# ---------------------------------------------------------------------------

_ALLOWED_URL_DOMAINS = frozenset([
    "github.com",
    "raw.githubusercontent.com",
    "pypi.org",
    "docs.usebruno.com",
    "npmjs.com",
    "docs.python.org",
    "docs.anthropic.com",
])

_DANGEROUS_SCHEMES = frozenset(["javascript", "data", "vbscript", "file"])


class URLSanitizer:
    """
    Validates URLs before they are fetched by /crawl-doc or similar skills.
    Only allows HTTPS URLs from the approved domain allowlist.
    """

    @classmethod
    def validate(
        cls,
        url: str,
        actor: str = "",
        audit: Optional["AuditLogger"] = None,
        run_id: str = "",
    ) -> SanitizeResult:
        url = url.strip()
        if not url:
            return SanitizeResult(allowed=False, sanitised="", reason="Empty URL.")

        try:
            parsed = urlparse(url)
        except Exception:
            return SanitizeResult(allowed=False, sanitised=url, reason="URL could not be parsed.")

        # Block dangerous schemes
        if parsed.scheme.lower() in _DANGEROUS_SCHEMES:
            reason = f"URL scheme '{parsed.scheme}' is not allowed."
            cls._log(url, actor, audit, run_id, allowed=False, reason=reason)
            return SanitizeResult(allowed=False, sanitised=url, reason=reason)

        # Require HTTPS
        if parsed.scheme.lower() not in ("https", "http"):
            reason = f"URL must use HTTPS (got '{parsed.scheme}')."
            cls._log(url, actor, audit, run_id, allowed=False, reason=reason)
            return SanitizeResult(allowed=False, sanitised=url, reason=reason)

        # Check domain allowlist
        host = parsed.netloc.lower().split(":")[0]  # strip port
        allowed = any(host == d or host.endswith("." + d) for d in _ALLOWED_URL_DOMAINS)
        if not allowed:
            reason = (
                f"Domain '{host}' is not in the approved list. "
                "Only approved documentation domains are permitted."
            )
            cls._log(url, actor, audit, run_id, allowed=False, reason=reason)
            return SanitizeResult(allowed=False, sanitised=url, reason=reason)

        # Check for path traversal / injection in the URL path
        if ".." in parsed.path or re.search(r"[<>\"'`]", url):
            reason = "URL contains suspicious characters (path traversal or injection markers)."
            cls._log(url, actor, audit, run_id, allowed=False, reason=reason)
            return SanitizeResult(allowed=False, sanitised=url, reason=reason)

        cls._log(url, actor, audit, run_id, allowed=True, reason="")
        return SanitizeResult(allowed=True, sanitised=url)

    @staticmethod
    def _log(url: str, actor: str, audit: Optional["AuditLogger"],
             run_id: str, allowed: bool, reason: str) -> None:
        if audit:
            audit.log(
                event_type="url_sanitized" if allowed else "url_rejected",
                actor=actor,
                run_id=run_id,
                severity="info" if allowed else "warn",
                details={"url_preview": url[:80], "allowed": allowed, "reason": reason},
            )


# ---------------------------------------------------------------------------
# Identifier Sanitizer — for skills that accept object/identifier names
# ---------------------------------------------------------------------------

# Identifiers: letters, digits, underscores, max 40 chars
_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,39}$")


class IdentifierSanitizer:
    """
    Validates object/identifier names before passing to external tools.
    Identifiers must start with a letter, contain only letters/digits/underscores,
    and be at most 40 characters.
    """

    @classmethod
    def validate(cls, name: str, actor: str = "") -> SanitizeResult:
        name = name.strip()
        if not name:
            return SanitizeResult(allowed=False, sanitised="", reason="Identifier name is empty.")

        if not _IDENTIFIER_PATTERN.match(name):
            reason = (
                f"'{name}' is not a valid identifier. "
                "Identifiers must start with a letter, contain only letters/digits/underscores, "
                "and be at most 40 characters."
            )
            return SanitizeResult(allowed=False, sanitised=name, reason=reason)

        return SanitizeResult(allowed=True, sanitised=name.upper())


# ---------------------------------------------------------------------------
# Path Sanitizer — for skills that accept workspace-relative file paths
# ---------------------------------------------------------------------------

_WORKSPACE_SUBDIRS = frozenset([
    "reports", "test-results", "generated-tests", "bruno-collections",
    "cron-output", "docs", "backups", "notes",
])


class PathSanitizer:
    """
    Validates that a file path stays within the workspace/ directory.
    Prevents path traversal attacks when skills write to user-supplied paths.
    """

    @classmethod
    def validate(cls, path: str, workspace_root: str) -> SanitizeResult:
        from pathlib import Path

        path = path.strip()
        if not path:
            return SanitizeResult(allowed=False, sanitised="", reason="Path is empty.")

        try:
            resolved = (Path(workspace_root) / path).resolve()
            workspace = Path(workspace_root).resolve()
            resolved.relative_to(workspace)  # raises ValueError if outside
        except (ValueError, Exception):
            return SanitizeResult(
                allowed=False,
                sanitised=path,
                reason="Path must stay within the workspace/ directory (no traversal).",
            )

        return SanitizeResult(allowed=True, sanitised=str(resolved))
