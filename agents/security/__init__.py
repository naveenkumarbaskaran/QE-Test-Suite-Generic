"""
agents/security — Prompt injection guard, audit logger, SQL validator, input sanitizers.

This is Phase 1 of the agentic OS — the security foundation must be built before
adding any new capability. Every user input, memory write, and cron prompt passes
through this layer before execution.
"""
