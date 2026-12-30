"""MCP server (FastMCP, official Python SDK) exposing the same operations as the REST routes.

Each tool calls the same functions in app/tools.py as the HTTP routes, so the rules match.
Run over stdio:  PLATFORM_MCP_TOKEN=<token from POST /v1/auth/login> python -m app.mcp_server
Without a valid token every tool refuses. The tenant comes from the token, never from a tool argument.
"""

from __future__ import annotations

import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from app import agent as agent_runner
from app import tools
from app.config import Settings, get_settings
from app.errors import AppError
from app.schemas import RunIn, RunPatch
from app.security import Principal
from app.store import Store, build_store

mcp = FastMCP("agent-platform-control-plane")
_state: dict[str, Any] = {}


def bind(settings: Settings, store: Store, token: str | None = None) -> None:
    """Attach the settings, store and optional token. The host (or a test) calls this before tools run."""
    _state.update(settings=settings, store=store, token=token)


def _store() -> Store:
    if "store" not in _state:
        bind(get_settings(), build_store(get_settings()))
    return _state["store"]


def _principal() -> Principal:
    token = _state.get("token") or os.environ.get("PLATFORM_MCP_TOKEN")
    if not token:
        raise AppError(401, "UNAUTHENTICATED", "PLATFORM_MCP_TOKEN is not set")
    settings = _state.get("settings") or get_settings()
    return tools.resolve_principal(settings, _store(), token)


@mcp.tool(name="agents.list", description="List agents in the token's tenant. Optional status filter.")
def agents_list(limit: int = 20, status: str | None = None) -> dict[str, Any]:
    return tools.list_agents(_store(), _principal(), limit=limit, status=status)


@mcp.tool(name="agents.get", description="Get one agent by id.")
def agents_get(agent_id: str) -> dict[str, Any]:
    return tools.get_agent(_store(), _principal(), agent_id)


@mcp.tool(name="tools.list", description="List registered tools with their risk level and enablement.")
def tools_list(limit: int = 50) -> dict[str, Any]:
    return tools.list_tools(_store(), _principal(), limit=limit)


@mcp.tool(name="knowledge.list", description="List knowledge sources at or below the caller's clearance.")
def knowledge_list(limit: int = 20) -> dict[str, Any]:
    return tools.list_sources(_store(), _principal(), limit=limit)


@mcp.tool(name="runs.create", description="Queue a run for an active agent and execute it offline. Needs an idempotency key.")
def runs_create(agent_id: str, idempotency_key: str, input: dict[str, Any] | None = None) -> dict[str, Any]:
    if not 8 <= len(idempotency_key) <= 128:
        raise AppError(400, "IDEMPOTENCY_KEY_REQUIRED", "idempotency_key must be 8-128 characters")
    principal = _principal()
    run, created = tools.create_run(_store(), principal, agent_id, RunIn(input=input or {}), idempotency_key)
    if created:
        run = agent_runner.execute_run(_store(), run["id"], principal.tenant_id) or run
    return run


@mcp.tool(name="runs.get", description="Get one run by id.")
def runs_get(run_id: str) -> dict[str, Any]:
    return tools.get_run(_store(), _principal(), run_id)


@mcp.tool(name="runs.cancel", description="Cancel a queued or running run.")
def runs_cancel(run_id: str) -> dict[str, Any]:
    return tools.cancel_run(_store(), _principal(), run_id, RunPatch(status="cancelled"))


if __name__ == "__main__":
    mcp.run()
