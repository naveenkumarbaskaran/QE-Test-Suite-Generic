"""
QE MCP Gateway Agent — centralized MCP connection management for the QE Test Suite.

Runs as a same-process asyncio server on port 8003.
Any agent or skill can call MCP tools through the gateway instead of
managing auth, circuit-breaking, and retries themselves.

A2A protocol: POST http://localhost:8003/mcp/call
  { server, tool, args, caller_id, timeout_ms, priority }
"""
from .server import create_gateway_app, start_gateway_server
from .registry import REGISTRY, server_for_tool
from .health_monitor import HealthMonitor, CircuitState

__all__ = [
    "create_gateway_app",
    "start_gateway_server",
    "REGISTRY",
    "server_for_tool",
    "HealthMonitor",
    "CircuitState",
]
