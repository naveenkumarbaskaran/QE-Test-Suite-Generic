"""
MCP Gateway Server — runs on port 8003 as a background asyncio task.

Usage (called from ui/app.py startup):
    from agents.mcp_gateway.server import start_gateway_server
    asyncio.create_task(start_gateway_server(repo_root, mcp_config_path))

The gateway is a FastAPI app separate from the main UI.
It shares the same event loop so no IPC overhead — agents call it via
HTTP on localhost:8003.
"""
from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .auth_manager import AuthManager
from .health_monitor import HealthMonitor
from .router import router, init_router

logger = logging.getLogger("mcp_gateway")

GATEWAY_PORT = int(os.environ.get("QE_GATEWAY_PORT", 8003))


def create_gateway_app(
    repo_root: Path,
    mcp_config_path: Optional[Path] = None,
) -> FastAPI:
    """
    Create the gateway FastAPI app.
    Wires up auth manager, health monitor, and router.
    """
    auth_manager   = AuthManager(repo_root)
    health_monitor = HealthMonitor(repo_root)

    app = FastAPI(title="QE MCP Gateway", docs_url=None, redoc_url=None)

    # Allow calls from the main UI (same origin or localhost)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:8002", "http://127.0.0.1:8002",
                       "http://localhost:8000", "http://127.0.0.1:8000"],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["*"],
    )

    app.include_router(router, prefix="")

    @app.on_event("startup")
    async def _on_startup():
        init_router(auth_manager, health_monitor, repo_root, mcp_config_path)
        health_monitor.start_background_polling()
        logger.info("QE MCP Gateway started on port %d", GATEWAY_PORT)

    @app.on_event("shutdown")
    async def _on_shutdown():
        health_monitor.stop()
        logger.info("QE MCP Gateway stopped")

    return app


async def start_gateway_server(
    repo_root: Path,
    mcp_config_path: Optional[Path] = None,
    port: int = GATEWAY_PORT,
) -> None:
    """
    Start the gateway as a background asyncio task.
    Designed to be called via asyncio.create_task() at UI startup.

    If the port is already in use (e.g. a previous session's gateway is still
    alive), the task exits silently — the existing gateway is still usable.
    """
    try:
        gateway_app = create_gateway_app(repo_root, mcp_config_path)
        config = uvicorn.Config(
            gateway_app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            access_log=False,
        )
        server = uvicorn.Server(config)
        await server.serve()
    except OSError as exc:
        if "address already in use" in str(exc).lower():
            logger.debug("QE MCP Gateway port %d already in use — skipping start", port)
        else:
            logger.warning("QE MCP Gateway failed to start: %s", exc)
    except Exception as exc:
        logger.warning("QE MCP Gateway error: %s", exc)
