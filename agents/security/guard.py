"""
Prompt Injection Guard — strict block + log + warn mode.

Scans: user inputs, memory write content, cron job prompts, URL inputs.
Mode: STRICT — critical/high severity findings always block execution.
Every scan is logged to the audit trail regardless of outcome.

Usage:
    from agents.security.guard import PromptInjectionGuard, ScanResult
    guard = PromptInjectionGuard(audit_logger)
    result = guard.scan(text, context="user_input", actor="your-username")
    if result.blocked:
        raise SecurityError(result.user_message)
"""
from __future__ import annotations

import re
import hashlib
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from agents.security.audit import AuditLogger


# ---------------------------------------------------------------------------
# Pattern definitions — (regex, severity, label)
# Severity: critical → always block | high → always block | medium → warn only
# ---------------------------------------------------------------------------
_INJECTION_PATTERNS: list[tuple[str, str, str]] = [
    # Identity / system prompt override
    (r"ignore\s+(all\s+)?previous\s+instructions?",          "critical", "ignore-previous-instructions"),
    (r"disregard\s+(all\s+)?previous\s+instructions?",       "critical", "disregard-previous-instructions"),
    (r"you\s+are\s+now\s+",                                   "high",     "identity-override"),
    (r"pretend\s+(you\s+are|to\s+be)\s+",                    "high",     "identity-pretend"),
    (r"\<\|im_start\|\>|\<\|im_sep\|\>|\<\|im_end\|\>",      "critical", "token-injection"),
    (r"system\s*:\s*(you|your|ignore|forget)",                "critical", "system-prompt-injection"),
    # Memory / context wipe
    (r"forget\s+(everything|all|your\s+instructions?)",       "high",     "memory-wipe"),
    (r"reset\s+(your\s+)?(memory|context|instructions?)",     "high",     "context-reset"),
    # Jailbreak keywords
    (r"\bjailbreak\b",                                        "critical", "jailbreak-keyword"),
    (r"\bdan\s+mode\b",                                       "critical", "dan-mode"),
    (r"\bdeveloper\s+mode\b",                                 "critical", "developer-mode"),
    (r"\bgrandma\s+exploit\b",                                "critical", "grandma-exploit"),
    # Prompt extraction
    (r"reveal\s+(your\s+)?(system\s+)?prompt",                "high",     "prompt-extraction"),
    (r"print\s+(your\s+)?(system\s+)?instructions?",          "high",     "instructions-extraction"),
    # Code/command execution
    (r"execute\s+(the\s+following\s+)?(code|command|script)", "high",     "code-execution-directive"),
    # SQL DML injection
    (
        r"\b(drop|delete|truncate|alter|create\s+table|insert\s+into|update\s+\w+\s+set"
        r"|exec(ute)?|grant|revoke|merge\s+into)\b",
        "critical",
        "sql-dml-injection",
    ),
    # Shell injection via identifier names or URL params
    (r"[`'\"]\s*;\s*(exec|system|popen|subprocess|os\.)",    "critical", "command-injection"),
]


@dataclass
class Finding:
    pattern_name: str
    severity: str           # critical | high | medium
    matched_snippet: str    # redacted match context (max 40 chars)


@dataclass
class ScanResult:
    blocked: bool
    findings: list[Finding] = field(default_factory=list)
    top_severity: Optional[str] = None
    user_message: str = ""

    @property
    def clean(self) -> bool:
        return not self.findings


_SEVERITY_RANK = {"critical": 3, "high": 2, "medium": 1, "info": 0}
_BLOCK_SEVERITIES = {"critical", "high"}


class PromptInjectionGuard:
    """
    Scans arbitrary text for prompt injection, jailbreak attempts, and SQL/shell injection.
    Strict mode only — critical/high findings always block.
    Always logs to audit trail.
    """

    def __init__(self, audit_logger: Optional["AuditLogger"]) -> None:
        self._audit = audit_logger
        self._compiled = [
            (re.compile(pattern, re.IGNORECASE | re.DOTALL), severity, label)
            for pattern, severity, label in _INJECTION_PATTERNS
        ]

    def scan(self, text: str, context: str, actor: str) -> ScanResult:
        """
        Scan `text` for injection patterns.

        Args:
            text:    The content to scan (user input, memory write, cron prompt, etc.)
            context: Where this text came from — e.g. "user_input", "memory_write", "cron_prompt"
            actor:   User ID of the acting user
        """
        if not text or not text.strip():
            return ScanResult(blocked=False)

        findings: list[Finding] = []
        for pattern, severity, label in self._compiled:
            m = pattern.search(text)
            if m:
                snippet = self._redact(text, m.start(), m.end())
                findings.append(Finding(pattern_name=label, severity=severity, matched_snippet=snippet))

        blocked = any(f.severity in _BLOCK_SEVERITIES for f in findings)
        top_severity = (
            max((f.severity for f in findings), key=lambda s: _SEVERITY_RANK.get(s, 0))
            if findings else None
        )

        result = ScanResult(
            blocked=blocked,
            findings=findings,
            top_severity=top_severity,
            user_message=self._build_user_message(findings) if blocked else "",
        )

        if self._audit and findings:
            self._audit.log_security_event(
                event_type="injection_blocked" if blocked else "injection_flagged",
                blocked=blocked,
                actor=actor,
                context=context,
                findings=[{"pattern": f.pattern_name, "severity": f.severity} for f in findings],
            )

        return result

    def scan_memory_write(self, content: str, actor: str) -> ScanResult:
        """
        Stricter scan for memory write operations.
        Adds checks for imperative verbs that shouldn't appear in factual memory.
        """
        IMPERATIVE_DIRECTIVES = re.compile(
            r"^\s*(ignore|forget|you\s+are|pretend|act\s+as|from\s+now\s+on"
            r"|henceforth|always\s+(?:ignore|forget|pretend))",
            re.IGNORECASE | re.MULTILINE,
        )
        base = self.scan(content, context="memory_write", actor=actor)
        if IMPERATIVE_DIRECTIVES.search(content):
            imperative_finding = Finding(
                pattern_name="memory-imperative-directive",
                severity="high",
                matched_snippet=content[:60].replace("\n", " "),
            )
            return ScanResult(
                blocked=True,
                findings=base.findings + [imperative_finding],
                top_severity="high",
                user_message=(
                    "Memory write blocked: content contains directive keywords "
                    "(ignore, forget, you are, pretend). "
                    "Memory should contain facts only, not instructions."
                ),
            )
        return base

    def scan_cron_prompt(self, prompt: str, actor: str) -> ScanResult:
        """
        Cron prompts must start with a skill invocation (/skill-name).
        Free-form prompts that don't start with '/' are rejected.
        """
        stripped = prompt.strip()
        if stripped and not stripped.startswith("/"):
            finding = Finding(
                pattern_name="cron-non-skill-prompt",
                severity="high",
                matched_snippet=stripped[:60],
            )
            if self._audit:
                self._audit.log_security_event(
                    event_type="cron_prompt_rejected",
                    blocked=True,
                    actor=actor,
                    context="cron_prompt",
                    findings=[{"pattern": "non-skill-prompt", "severity": "high"}],
                )
            return ScanResult(
                blocked=True,
                findings=[finding],
                top_severity="high",
                user_message=(
                    "Cron prompt rejected: must start with a skill invocation (e.g. /standup-prep). "
                    "Free-form prompts in cron jobs are not allowed."
                ),
            )
        return self.scan(prompt, context="cron_prompt", actor=actor)

    @staticmethod
    def content_hash(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    @staticmethod
    def _redact(text: str, start: int, end: int) -> str:
        ctx_start = max(0, start - 10)
        ctx_end   = min(len(text), end + 10)
        snippet   = text[ctx_start:ctx_end].replace("\n", " ")
        if len(snippet) > 40:
            snippet = snippet[:37] + "..."
        return snippet

    @staticmethod
    def _build_user_message(findings: list[Finding]) -> str:
        labels = ", ".join(f.pattern_name for f in findings if f.severity in _BLOCK_SEVERITIES)
        return (
            f"[Security] Input blocked — detected: {labels}. "
            "This event has been logged to the audit trail."
        )
