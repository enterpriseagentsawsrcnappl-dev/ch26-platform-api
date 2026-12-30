# Request flow

## Login and an authenticated call

```mermaid
sequenceDiagram
  participant C as "Client"
  participant API as "FastAPI (app/main.py)"
  participant T as "tools.py"
  participant S as "Store"
  C->>API: POST /v1/auth/login {username, password}
  API->>T: login(settings, store, username, password)
  T->>S: select users where username
  T->>T: verify PBKDF2 hash, check tenant status
  T-->>API: signed HS256 token, expires_in
  API-->>C: 200 TokenOut
  C->>API: GET /v1/agents with Authorization Bearer
  API->>T: resolve_principal(token)
  T->>S: get users by sub, get tenants by tid
  T-->>API: Principal (roles and permissions from the user row)
  API->>API: rate_limited per tenant, require agents:read
  API->>T: list_agents(principal, limit, cursor)
  T->>S: select agents where tenant_id
  T-->>API: items and next_cursor
  API-->>C: 200 AgentPage, X-Trace-Id, X-RateLimit-*
```

## Queue a run (idempotent)

```mermaid
sequenceDiagram
  participant C as "Client"
  participant API as "POST /v1/agents/{id}/runs"
  participant T as "tools.create_run"
  participant S as "Store"
  participant BG as "Background task: agent.execute_run"
  C->>API: POST with Idempotency-Key (8-128 chars) and body
  API->>T: create_run(principal, agent_id, input, key)
  T->>S: get agent in tenant (404 if absent or other tenant)
  T->>S: select agent_runs where idempotency_key
  alt key seen before with the same digest
    T-->>API: original run, created=false
    API-->>C: 200 with Idempotent-Replayed: true
  else key seen before with another body
    T-->>API: 409 IDEMPOTENCY_KEY_REUSED
  else new request
    T->>T: refuse if agent not active (409 AGENT_NOT_ACTIVE)
    T->>S: insert run status queued, input masked
    T-->>API: run, created=true
    API->>BG: schedule execute_run
    API-->>C: 202 RunOut status queued
    BG->>S: running, then succeeded or failed (cancel is kept)
  end
```

## Error path

Every failure becomes `{code, message, details}`. A validation error lists only the location and message;
the input is never echoed, so a password cannot appear in a response.
