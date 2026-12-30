# MCP tool invocations

The MCP server (`app/mcp_server.py`, FastMCP from `mcp==1.30.0`) runs over stdio. It exposes seven tools.
Each tool calls the same function in `app/tools.py` as a REST route.

| MCP tool | Calls | Permission |
|---|---|---|
| `agents.list` | `list_agents` | `agents:read` |
| `agents.get` | `get_agent` | `agents:read` |
| `tools.list` | `list_tools` | `tools:read` |
| `knowledge.list` | `list_sources` (clearance filtered) | `knowledge:read` |
| `runs.create` | `create_run`, then `execute_run` | `runs:write` |
| `runs.get` | `get_run` | `runs:read` |
| `runs.cancel` | `cancel_run` | `runs:write` |

```mermaid
sequenceDiagram
  participant A as "Agent (MCP client)"
  participant M as "mcp_server.py"
  participant T as "tools.py"
  participant S as "Store"
  A->>M: call tool runs.create {agent_id, idempotency_key, input}
  M->>M: token from bind() or PLATFORM_MCP_TOKEN (refuse if absent)
  M->>T: resolve_principal(token) then create_run
  T->>S: check agent, idempotency key, insert queued run
  M->>M: execute_run (offline, synchronous)
  M-->>A: run with status succeeded or failed
```

Rules that hold for every MCP call:

- The tenant comes from the token. No tool takes a tenant argument.
- Write tools go through the same permission checks as REST, so a business user can create runs but not agents.
- Destructive operations (agent, tool, source or user deletion) are not exposed over MCP.
