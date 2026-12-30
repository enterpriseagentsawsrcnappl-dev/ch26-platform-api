# Architecture: control-plane API (ch26)

The API is the control plane for agents, tools, knowledge sources, runs and users. One composition root
(`app/main.py: create_app`) receives the settings and the store, and every route reaches the domain
through `app/tools.py`. The MCP server reuses the same functions.

```mermaid
flowchart TD
  Client["REST client or Swagger UI"] --> Main["FastAPI app: create_app in app/main.py"]
  Agent["MCP client (stdio)"] --> MCP["FastMCP server: app/mcp_server.py"]
  Main --> Deps["Dependencies: current_principal, rate_limited, require(permission)"]
  Deps --> Auth["app/security.py: JWT, PBKDF2, RBAC, clearance, rate limiter"]
  Main --> Tools["app/tools.py: domain operations"]
  MCP --> Tools
  Tools --> Store["Store protocol: app/store.py"]
  Main --> Agent2["app/agent.py: offline run executor"]
  Agent2 --> Model["app/llm.py: OfflineModel (deterministic)"]
  Agent2 --> Store
  Store --> Mem[("MemoryStore: unit tests")]
  Store --> PG[("PostgreSQL 16 with pgvector image: compose")]
  Migrate["scripts/migrate.py up/down"] --> PG
  Main --> Seed["app/seed.py: refused when environment is production"]
  Seed --> Store
  Config["app/config.py: PLATFORM_* settings"] --> Main
  Config --> MCP
```

## Layers and rules

| Layer | File | Responsibility | Rule |
|---|---|---|---|
| Composition | `app/main.py` | Builds the app, mounts routers, installs error handlers and the trace middleware | Routes hold no business logic |
| Contracts | `app/schemas.py` | Request and response models; input models forbid unknown fields | A body cannot set `tenant_id` or roles |
| Domain | `app/tools.py` | CRUD, idempotent run creation, cancellation, clearance filter, login | Every function checks its permission first |
| Security | `app/security.py` | Password hashing, token checks, role permissions, masking, rate limiting | Roles are re-read from the user row each request |
| Persistence | `app/store.py` | Memory and PostgreSQL stores with the same unique keys | Table and column names are whitelisted |
| Execution | `app/agent.py`, `app/llm.py` | Moves a queued run to succeeded, failed or cancelled | Failures are recorded, never reported as success |
| Schema | `database/migrations/*.up.sql`, `*.down.sql` | Versioned, reversible schema | Every version has both halves |
| Demo data | `app/seed.py` | Synthetic tenants, users, agents, tools, sources | Refused in production |
| MCP | `app/mcp_server.py` | Seven tools over the same domain functions | Tenant comes from the token, not an argument |

## Why no LangGraph and no agent loop

The PRD defines a control plane. It has no multi-step workflow and no approval gate of its own, so the
brief's rule ("LangGraph only where the PRD has a workflow or approval gate") leaves it out. The offline
executor is a plain function that stands in for a real runtime; a runtime can replace it without changing
the API.

## Deployment shape (not built here)

The PRD names Amazon ECS on Fargate (or App Runner) for the API, Aurora PostgreSQL, Secrets Manager, an
Application Load Balancer and AWS WAF. This project contains no infrastructure code and no AWS adapter.
Secrets come from environment variables. The compose file runs PostgreSQL locally with a local-only password.
