export interface GlossaryTerm {
  term: string;
  definition: string;
  /** Where the idea lives in this project, as repo-relative paths. */
  where: string;
}

/** Terms from this control-plane API. Each `where` names real files; glossary.test.ts checks the paths exist. */
export const GLOSSARY: GlossaryTerm[] = [
  {
    term: 'Bearer token',
    definition: 'A signed string sent in the Authorization header. This API issues HS256 JWTs at login and checks issuer, audience, expiry and subject on every call.',
    where: 'app/security.py (issue_token, decode_token); app/main.py (current_principal).',
  },
  {
    term: 'Principal',
    definition: 'The verified caller for one request: user id, tenant id, roles, permissions and clearance. Routes receive it as a dependency.',
    where: 'app/security.py (Principal dataclass); app/tools.py (resolve_principal).',
  },
  {
    term: 'Tenant scope',
    definition: 'Every query is filtered by the tenant of the verified caller. The tenant comes from the token claim, never from a request body.',
    where: 'app/tools.py (resolve_principal, _page); app/schemas.py (_Strict rejects unknown fields such as tenant_id).',
  },
  {
    term: 'Role and permission (RBAC)',
    definition: 'A role (for example business_user) maps to named permissions such as runs:write. A route checks one permission, and anything not granted is refused.',
    where: 'app/security.py (ROLE_PERMISSIONS, permissions_for); app/main.py (require).',
  },
  {
    term: 'Data clearance',
    definition: 'The highest knowledge classification a role may read (public, internal, confidential, restricted). Sources above it are hidden in lists and return 404 on read.',
    where: 'app/security.py (ROLE_CLEARANCE, allowed_classifications); app/tools.py (_readable).',
  },
  {
    term: 'Deny by default',
    definition: 'The rule that a missing token, an unknown user, an inactive tenant or a missing permission ends the request. No path grants access by omission.',
    where: 'app/main.py (current_principal raises 401 when no token); app/tools.py (resolve_principal raises 401 or 403).',
  },
  {
    term: 'Agent run',
    definition: 'One queued execution of an active agent for one input. It has a status, an output or an error code, and timestamps.',
    where: 'app/tools.py (create_run); app/agent.py (execute_run); the Runs routes in app/main.py.',
  },
  {
    term: 'Run lifecycle',
    definition: 'A run moves from queued to running, then to succeeded or failed. A queued or running run can be cancelled. A cancelled run is not overwritten by a late result.',
    where: 'app/agent.py (execute_run, _finish); database/migrations/0002_agent_runs.up.sql (status CHECK).',
  },
  {
    term: 'Idempotency key',
    definition: 'A client-supplied header (8 to 128 characters) that makes a POST safe to retry. The same key with the same body returns the original run; the same key with another body returns 409.',
    where: 'app/main.py (idempotency_key, create_run); app/tools.py (_digest, create_run).',
  },
  {
    term: 'Background task',
    definition: 'Work scheduled to run after the HTTP response is sent. Here a new run is handed to the executor after the 202 response.',
    where: 'app/main.py (create_run calls background.add_task); app/agent.py (execute_run).',
  },
  {
    term: 'Cursor pagination',
    definition: 'A list call returns up to limit items and a next_cursor. The client sends the cursor back unchanged to get the next page; null means the last page.',
    where: 'app/tools.py (_page, _cursor_offset); app/schemas.py (Page).',
  },
  {
    term: 'Error envelope',
    definition: 'The one error shape every failure uses: a stable code, a message that is safe to show, and optional details. Validation errors list locations only and never echo input.',
    where: 'app/errors.py (AppError, error_body); app/main.py (_install_error_handlers).',
  },
  {
    term: 'Masking',
    definition: 'Replacing emails, phone numbers and card-like numbers with masked text before data is stored or returned. Run input is masked before it is saved.',
    where: 'app/security.py (mask_text, mask_payload, mask_email); app/tools.py (create_run).',
  },
  {
    term: 'Rate limit (per tenant)',
    definition: 'A fixed one-minute window counted per tenant. Responses carry X-RateLimit headers, and a request over the limit gets 429. The counter lives in one process only.',
    where: 'app/security.py (RateLimiter); app/main.py (rate_limited).',
  },
  {
    term: 'Store protocol',
    definition: 'The small interface the routes use for data. MemoryStore serves tests and PostgresStore serves the compose stack. Table and column names are checked against a whitelist before any SQL.',
    where: 'app/store.py (Store, MemoryStore, PostgresStore, _check_table).',
  },
  {
    term: 'Versioned migration',
    definition: 'A numbered schema change with an up script and a down script. The migrate command applies or rolls back versions and records them.',
    where: 'database/migrations/0001_platform_core.up.sql and .down.sql; scripts/migrate.py.',
  },
  {
    term: 'Demo seed guard',
    definition: 'Demo data is inserted only outside production. Settings refuse the combination at startup, and the seed function refuses again.',
    where: 'app/config.py (_no_demo_data_in_production); app/seed.py (seed_demo, DemoSeedRefused).',
  },
  {
    term: 'OpenAPI document',
    definition: 'The machine-readable description of every route, generated by FastAPI from the typed models. Swagger UI renders it at /docs.',
    where: 'app/main.py (create_app: docs_url, openapi_url); app/schemas.py (request and response models).',
  },
  {
    term: 'MCP tool',
    definition: 'A function exposed to an MCP client over stdio. This project exposes seven, all calling the same functions in app/tools.py as the REST routes.',
    where: 'app/mcp_server.py (FastMCP tools such as agents.list and runs.create).',
  },
  {
    term: 'Offline model',
    definition: 'A deterministic stand-in for a language model. It makes no network call, so tests and the compose stack run without credentials.',
    where: 'app/llm.py (OfflineModel); app/agent.py (default model).',
  },
  {
    term: 'Trace id',
    definition: 'An identifier returned in X-Trace-Id on every response. A caller can send its own valid id to correlate calls in logs.',
    where: 'app/main.py (trace_and_headers middleware).',
  },
  {
    term: 'Synthetic data',
    definition: 'Invented demo records with reserved example domains and example.com URLs. No real person or organisation appears in the seed data.',
    where: 'app/seed.py (module docstring, TENANTS, USERS).',
  },
];
