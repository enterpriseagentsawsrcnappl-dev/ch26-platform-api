import asyncio

import pytest

from app import mcp_server
from app.config import Settings
from app.security import issue_token
from tests.unit.conftest import token_for


@pytest.fixture
def bound(settings, store):
    def _bind(username=None):
        token = token_for(settings, store, username) if username else None
        mcp_server.bind(settings, store, token)
    return _bind


def _call(name, args):
    return asyncio.run(mcp_server.mcp.call_tool(name, args))


def _text(result) -> str:
    content = result[0] if isinstance(result, tuple) else result
    return " ".join(getattr(block, "text", str(block)) for block in content)


def test_mcp_exposes_the_expected_tools():
    names = {tool.name for tool in asyncio.run(mcp_server.mcp.list_tools())}
    assert {"agents.list", "agents.get", "tools.list", "knowledge.list", "runs.create", "runs.get",
            "runs.cancel"} <= names


def test_mcp_tool_refuses_without_a_token(bound):
    bound(None)
    with pytest.raises(Exception, match="PLATFORM_MCP_TOKEN"):
        _call("agents.list", {})


def test_mcp_lists_the_tenant_agents_for_a_valid_token(bound):
    bound("dev")
    text = _text(_call("agents.list", {"limit": 50}))
    assert "research-assistant" in text and "globex-helpdesk" not in text


def test_mcp_tenant_comes_from_the_token_not_the_arguments(bound):
    bound("eve")  # globex
    text = _text(_call("agents.list", {}))
    assert "globex-helpdesk" in text and "research-assistant" not in text


def test_mcp_run_create_executes_and_is_idempotent(bound, store):
    bound("biz")
    args = {"agent_id": str(next(a["id"] for a in store.select("agents") if a["name"] == "research-assistant")),
            "idempotency_key": "mcp-run-key-0001", "input": {"topic": "status"}}
    first = _text(_call("runs.create", args))
    assert "succeeded" in first
    again = _text(_call("runs.create", args))
    assert "succeeded" in again and len(store.select("agent_runs")) == 1


def test_mcp_rejects_a_short_idempotency_key(bound, store):
    bound("biz")
    with pytest.raises(Exception, match="8-128"):
        _call("runs.create", {"agent_id": "00000000-0000-0000-0000-000000000000", "idempotency_key": "short"})


def test_mcp_bind_defaults_to_environment_token(monkeypatch, settings, store):
    monkeypatch.setenv("PLATFORM_MCP_TOKEN", token_for(settings, store, "sre"))
    mcp_server.bind(settings, store, token=None)
    text = _text(_call("tools.list", {}))
    assert "ticket.create" in text


def test_mcp_module_creates_a_store_when_none_is_bound(monkeypatch):
    monkeypatch.setattr(mcp_server, "_state", {})
    monkeypatch.setenv("PLATFORM_ENVIRONMENT", "test")
    assert mcp_server._store().ping() is True
