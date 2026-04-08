"""
Skill Registry — maps Claude skill names to metadata for the agent.

Provides:
  - SkillMeta: description, input schema, safety flags, category
  - REGISTRY: dict of skill_name → SkillMeta
  - lookup(name): get skill meta with fuzzy fallback
  - skills_for_task(task_text): suggest relevant skills from NL description

Skills are still executed via claude CLI (agents/core/graph.py _run_skill).
This registry adds structured metadata for planning, validation, and UI.

Usage:
    from agents.skills.registry import lookup, skills_for_task, REGISTRY
    meta = lookup("coverage-gap")
    suggestions = skills_for_task("check test coverage")
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SkillMeta:
    name:        str
    description: str
    category:    str
    safe:        bool = True       # False = skills that modify live system data
    args_hint:   str = ""          # human-readable args hint e.g. "<test-id> [--quick]"
    keywords:    list[str] = field(default_factory=list)  # for NL matching


# ---------------------------------------------------------------------------
# Full registry — all skills
# ---------------------------------------------------------------------------

_SKILLS: list[SkillMeta] = [
    # Generate
    SkillMeta("generate-test",        "Generate a new test case",                                    "generate", args_hint="<scenario>",                    keywords=["generate", "create", "write", "test case", "new test"]),
    SkillMeta("generate-variants",    "Generate test case variants from an existing test",           "generate", args_hint="<test-id>",                     keywords=["variant", "variation", "edge case", "similar test"]),
    SkillMeta("generate-e2e",         "Generate a multi-app end-to-end test case",                   "generate", args_hint="[<scenario>]",                  keywords=["e2e", "end-to-end", "multi-app", "cross-app"]),
    SkillMeta("generate-test-matrix", "Generate multiple test cases at once for an app or scenario", "generate", args_hint="<app-id> [<count>]",            keywords=["matrix", "bulk", "multiple tests"]),
    SkillMeta("generate-bruno",       "Generate a Bruno API test collection",                        "generate", args_hint="<api-name>",                    keywords=["bruno", "api test", "collection", "rest"]),
    SkillMeta("generate-ppt",         "Generate a PowerPoint-ready test summary",                    "generate", args_hint="[<sprint>]",                    keywords=["ppt", "powerpoint", "presentation", "slides"]),

    # Analysis
    SkillMeta("review-test",          "Review a test case for quality and completeness",             "analysis", args_hint="<test-id-or-path>",             keywords=["review", "check", "quality", "completeness"]),
    SkillMeta("suggest-tests",        "Suggest missing test scenarios for an app or feature",        "analysis", args_hint="<app-id> [<scenario>]",         keywords=["suggest", "missing", "recommend", "what tests"]),
    SkillMeta("coverage-gap",         "Find test coverage gaps in the catalog",                      "analysis", args_hint="[<area>]",                      keywords=["coverage", "gap", "missing", "uncovered"]),
    SkillMeta("increment-impact",     "Analyse which tests are impacted by a change increment",      "analysis", args_hint="<increment-id>",               keywords=["impact", "increment", "change", "transport"]),
    SkillMeta("whats-next",           "Opinionated next QE action recommendation",                  "analysis", args_hint="",                              keywords=["what next", "priority", "what should i do", "next"]),
    SkillMeta("app-lookup",           "Search for an app by name or ID",                            "analysis", args_hint="<app-name-or-id>",              keywords=["app", "find app", "lookup"]),
    SkillMeta("app-coverage",         "Query coverage ratings for an app",                          "analysis", args_hint="<app-id>",                      keywords=["coverage rating", "app coverage"]),
    SkillMeta("pre-release-audit",    "Flag impacted tests before a release",                       "analysis", args_hint="[<release>]",                   keywords=["pre-release", "release", "audit", "before release"]),
    SkillMeta("diff-test",            "Compare two versions of a test case",                        "analysis", args_hint="<test-id-v1> <test-id-v2>",     keywords=["diff", "compare", "version", "changed"]),
    SkillMeta("nudge",                "Show personalized proactive nudges",                         "analysis", args_hint="",                              keywords=["nudge", "reminder", "proactive"]),
    SkillMeta("step-library",         "Look up reusable test steps",                                "analysis", args_hint="[<keyword>]",                   keywords=["step", "library", "reusable"]),
    SkillMeta("role-matrix",          "Show a matrix of apps and roles for test scenarios",         "analysis", args_hint="[<area>]",                      keywords=["role", "matrix", "permission", "authorization"]),

    # Test Ops
    SkillMeta("log-result",           "Log a test execution result",                                "test-ops", args_hint="<test-id> <PASS|FAIL|BLOCKED>", keywords=["log", "result", "run", "execute", "record"]),
    SkillMeta("raise-defect",         "Raise a structured Jira defect from a test failure",         "test-ops", args_hint="<test-id>",                    keywords=["defect", "bug", "jira", "raise", "issue"]),
    SkillMeta("smoke-test",           "Select the most critical tests for a smoke run",             "test-ops", args_hint="[<area>]",                      keywords=["smoke", "critical", "priority", "quick test"]),
    SkillMeta("assign-tests",         "Assign tests to team members",                               "test-ops", args_hint="[<sprint>]",                   keywords=["assign", "distribute", "team", "sprint"]),
    SkillMeta("run-bruno",            "Run a Bruno API collection interactively",                   "test-ops", args_hint="[<collection>]",               keywords=["bruno", "api", "run", "collection"]),
    SkillMeta("standup-prep",         "Generate standup notes from recent test activity",           "test-ops", args_hint="[--quick]",                    keywords=["standup", "morning", "prep", "daily"]),
    SkillMeta("end-of-day",           "End-of-day summary of test runs",                           "test-ops", args_hint="",                             keywords=["end of day", "eod", "daily summary", "today"]),
    SkillMeta("end-of-week",          "Friday wrap-up of the week's testing",                      "test-ops", args_hint="",                             keywords=["end of week", "friday", "weekly", "week"]),
    SkillMeta("my-stats",             "Personal QE activity dashboard",                             "test-ops", args_hint="[--trend]",                   keywords=["stats", "dashboard", "my results", "pass rate"]),
    SkillMeta("reopen-last",          "Reprint the last generated test case or report",            "test-ops", args_hint="",                             keywords=["reopen", "last", "reprint", "show again"]),
    SkillMeta("notify-teams",         "Post a test summary to Teams",                              "test-ops", safe=False, args_hint="[<message>]",       keywords=["notify", "teams", "post", "send message"]),
    SkillMeta("quick-note",           "Capture a one-line note to workspace/notes.local.md",       "test-ops", args_hint="<note>",                       keywords=["note", "quick note", "remind", "capture"]),
    SkillMeta("test-run-report",      "Generate a cross-test sprint/release summary",              "test-ops", args_hint="[<sprint>]",                   keywords=["report", "sprint report", "release report"]),
    SkillMeta("test-trends",          "Analyse test execution trends over time",                   "test-ops", args_hint="",                             keywords=["trend", "history", "over time", "pass rate trend"]),
    SkillMeta("bruno-coverage",       "Scan Bruno collections and report API test coverage",       "test-ops", args_hint="",                             keywords=["bruno coverage", "api coverage"]),

    # Catalog
    SkillMeta("catalog",              "Read and browse the test catalog",                           "catalog",  args_hint="[<area>]",                     keywords=["catalog", "test catalog", "browse tests"]),
    SkillMeta("export-catalog",       "Export the test catalog as formatted CSV/Excel",            "catalog",  args_hint="[--format csv|excel]",          keywords=["export", "download catalog", "spreadsheet"]),
    SkillMeta("backup-shared-catalog","Back up shared-catalog.md locally",                         "catalog",  args_hint="",                             keywords=["backup", "catalog backup"]),
    SkillMeta("aggregate-catalog",    "Rebuild shared-catalog.md from all sources",                "catalog",  args_hint="",                             keywords=["aggregate", "rebuild catalog"]),

    # Knowledge
    SkillMeta("ask",                  "Answer any question about the repo or the domain",          "knowledge", args_hint="<question>",                  keywords=["ask", "question", "how", "what", "explain"]),
    SkillMeta("wiki-search",          "Search project wiki for documentation",                     "knowledge", args_hint="<keyword>",                   keywords=["wiki", "documentation", "search"]),
    SkillMeta("save-knowledge",       "Save a new fact to the knowledge base",                     "knowledge", args_hint="",                            keywords=["save knowledge", "remember fact", "store"]),
    SkillMeta("contribute",           "Contribute a finding or test back to the team",            "knowledge", args_hint="",                            keywords=["contribute", "share", "upstream", "team"]),
    SkillMeta("crawl-doc",            "Fetch and extract knowledge from a doc URL",               "knowledge", args_hint="<url>",                       keywords=["crawl", "fetch", "url", "document", "refresh"]),
    SkillMeta("memory",               "Read and write your personal memory",                       "knowledge", args_hint="[--list|--add <text>]",       keywords=["memory", "personal", "remember", "forget"]),

    # System Integration
    SkillMeta("query",                "Run a SELECT query against a live system",                  "system", safe=False, args_hint="SELECT ... FROM ...", keywords=["query", "sql", "select", "live data"]),
    SkillMeta("validate-data",        "Verify test data values against a live system",             "system", args_hint="[<field>]",                     keywords=["validate", "test data", "verify data"]),
    SkillMeta("create-test-data",     "Create test data in a live system",                        "system", safe=False, args_hint="<scenario>",         keywords=["create", "test data", "setup"]),
    SkillMeta("fetch-release-notes",  "Fetch release notes",                                      "system", args_hint="[<version>]",                   keywords=["release notes", "changelog", "new features"]),
    SkillMeta("release-calendar",     "Show the release calendar",                                "system", args_hint="",                              keywords=["calendar", "release dates", "schedule"]),

    # Quality
    SkillMeta("quality-status",            "Fetch live quality metrics for the team",             "team", args_hint="",                                keywords=["quality", "metrics", "atc", "bridge"]),
    SkillMeta("takt-quality-status",       "Fetch live KPI data for all teams",                  "team", args_hint="",                                keywords=["kpi", "all teams", "quality status"]),
    SkillMeta("roster",                    "View and manage the team roster",                    "team", args_hint="",                                keywords=["roster", "team members", "who"]),

    # Setup
    SkillMeta("initialize",    "One-time setup for new users",                                    "setup", args_hint="",     keywords=["initialize", "setup", "onboard", "new user"]),
    SkillMeta("setup-team",    "Full team onboarding for a new squad member",                    "setup", args_hint="",     keywords=["setup team", "onboard team"]),
    SkillMeta("health",        "Check MCP connection and auth health",                           "setup", args_hint="[--fix]", keywords=["health", "mcp", "auth", "connection"]),
    SkillMeta("mcp-setup",     "Configure MCP servers",                                          "setup", args_hint="",     keywords=["mcp setup", "configure", "connect"]),
    SkillMeta("focus-mode",    "Pin a working context (area, app, scenario)",                    "setup", args_hint="[<area>] [<app>]", keywords=["focus", "context", "pin", "working on"]),
    SkillMeta("my-routines",   "Configure and run personal recurring tasks",                    "setup", args_hint="[--run-all|--list|--reports]", keywords=["routine", "recurring", "daily task", "schedule"]),
    SkillMeta("cron-jobs",     "Manage persistent cron jobs",                                   "setup", args_hint="[--list|--add <json>]", keywords=["cron", "schedule", "job", "recurring"]),
    SkillMeta("recap",         "Show what you worked on last session",                          "setup", args_hint="[--save]", keywords=["recap", "session", "last session", "what did i do"]),
    SkillMeta("sync-upstream", "Pull latest skills and knowledge from upstream",               "setup", args_hint="",     keywords=["sync", "upstream", "update skills"]),
    SkillMeta("session-context","Print a summary of current session state",                    "setup", args_hint="",     keywords=["session", "context", "state", "current"]),

    # SharePoint / Docs
    SkillMeta("sharepoint-sync",   "Browse SharePoint and pull test documents",                "docs", args_hint="[<url>]", keywords=["sharepoint", "document", "download"]),
    SkillMeta("sharepoint-search", "Search SharePoint for test documents",                    "docs", args_hint="<keyword>", keywords=["sharepoint search", "find document"]),

    # Git
    SkillMeta("whats-new",       "Show what changed since the last upstream sync",             "git", args_hint="",    keywords=["whats new", "changes", "what changed"]),
    SkillMeta("repo-health",     "Check the health of the git repo",                          "git", args_hint="",    keywords=["repo health", "git status"]),
    SkillMeta("branch-cleanup",  "Find and delete stale branches",                            "git", args_hint="",    keywords=["cleanup", "stale branches"]),
]

# Build dict — deduplicate by name (last wins)
REGISTRY: dict[str, SkillMeta] = {s.name: s for s in _SKILLS}


def lookup(name: str) -> Optional[SkillMeta]:
    """Get a skill by exact name. Returns None if not found."""
    return REGISTRY.get(name)


def skills_for_task(task_text: str, top_n: int = 3) -> list[SkillMeta]:
    """
    Return the top N skills most relevant to the given task description.
    Uses keyword matching + word overlap scoring.
    """
    text = task_text.lower()
    scored: list[tuple[int, SkillMeta]] = []
    for skill in REGISTRY.values():
        score = sum(1 for kw in skill.keywords if kw in text)
        if score > 0:
            scored.append((score, skill))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [s for _, s in scored[:top_n]]


def all_skill_names() -> list[str]:
    return sorted(REGISTRY.keys())


def skills_by_category(category: str) -> list[SkillMeta]:
    return [s for s in REGISTRY.values() if s.category == category]
