/** Code explainer content. Every excerpt is copied from the file it names; codeExplainer.test.ts checks each one. */

export interface FileEntry {
  file: string;
  purpose: string;
}

/** The layout, one line per file. Paths are relative to the ch26-platform-api folder. */
export const LAYOUT: FileEntry[] = [
  { file: 'app/main.py', purpose: 'The FastAPI application: every route, the dependencies (current_principal, rate_limited, require), error handlers, the trace middleware and create_app.' },
  { file: 'app/tools.py', purpose: 'The domain functions. Every route calls one of these; they enforce tenant scope, clearance, paging and masking.' },
  { file: 'app/schemas.py', purpose: 'Pydantic request and response models. Request models forbid unknown fields.' },
  { file: 'app/security.py', purpose: 'Passwords (PBKDF2), JWT issue and decode, role permissions, clearance, masking and the rate limiter.' },
  { file: 'app/config.py', purpose: 'Settings read from PLATFORM_* variables, with the production checks.' },
  { file: 'app/errors.py', purpose: 'AppError and the one error body shape.' },
  { file: 'app/store.py', purpose: 'The Store protocol, MemoryStore for tests and PostgresStore for compose.' },
  { file: 'app/agent.py', purpose: 'The offline run executor. It moves one queued run to an end state.' },
  { file: 'app/llm.py', purpose: 'The model adapter. OfflineModel is the only one included.' },
  { file: 'app/seed.py', purpose: 'Synthetic demo data, refused in production.' },
  { file: 'app/mcp_server.py', purpose: 'Seven MCP tools (FastMCP) that call the same functions in tools.py.' },
  { file: 'database/migrations/', purpose: 'Versioned .up.sql and .down.sql pairs.' },
  { file: 'scripts/migrate.py', purpose: 'Applies, rolls back and reports migration versions.' },
  { file: 'ui/', purpose: 'This React console: Vite, TypeScript and vitest, served on port 18026.' },
];

export interface Excerpt {
  id: string;
  title: string;
  file: string;
  /** Exact text copied from the file. */
  code: string;
  explanation: string;
}

export const EXCERPTS: Excerpt[] = [
  {
    id: 'auth',
    title: 'No token, no route',
    file: 'app/main.py',
    code: '        raise AppError(401, "UNAUTHENTICATED", "A bearer token is required")',
    explanation: 'current_principal is a dependency. Every protected route depends on it, so a request without a bearer token stops here with 401.',
  },
  {
    id: 'permission',
    title: 'Permission gate',
    file: 'app/main.py',
    code: '        if not principal.has(permission):',
    explanation: 'require(permission) returns a dependency that checks one named permission. A role without it gets 403 FORBIDDEN and the required permission name.',
  },
  {
    id: 'idem',
    title: 'Idempotent replay',
    file: 'app/tools.py',
    code: '    if replay[0]["request_digest"] != digest:',
    explanation: 'When an Idempotency-Key was already used, the stored digest of agent id and input is compared. A different body gets 409 IDEMPOTENCY_KEY_REUSED.',
  },
  {
    id: 'background',
    title: 'Run handed to the executor',
    file: 'app/main.py',
    code: '        background.add_task(agent_runner.execute_run, store, run["id"], principal.tenant_id)',
    explanation: 'A new run is queued and the response (202) is sent. The executor runs afterwards as a background task.',
  },
  {
    id: 'cancel-guard',
    title: 'A cancelled run stays cancelled',
    file: 'app/agent.py',
    code: '    if current is None or current["status"] != "running":',
    explanation: '_finish re-reads the run and writes a result only while it is still running, so a late answer cannot overwrite a cancellation.',
  },
  {
    id: 'claims',
    title: 'Token claims',
    file: 'app/security.py',
    code: '        "iss": settings.jwt_issuer,',
    explanation: 'Tokens carry issuer, audience, subject, tenant and expiry. decode_token requires them, and the roles are not in the token.',
  },
  {
    id: 'clearance',
    title: 'Clearance ceiling',
    file: 'app/security.py',
    code: '    return tuple(name for name in CLASSIFICATIONS if _RANK[name] <= best)',
    explanation: 'allowed_classifications returns every classification at or below the best clearance the roles hold. Nothing above it is listed.',
  },
  {
    id: 'store-whitelist',
    title: 'Table names are checked before SQL',
    file: 'app/store.py',
    code: '    if table not in TABLES:',
    explanation: 'Table and column names cannot be SQL parameters, so the store checks them against a whitelist and a pattern first.',
  },
  {
    id: 'prod-guard',
    title: 'Production refuses demo data',
    file: 'app/config.py',
    code: '            raise ValueError("PLATFORM_DEMO_SEED must be false in production: demo data is refused")',
    explanation: 'The Settings validator stops the process at startup. seed_demo repeats the check as a second guard.',
  },
  {
    id: 'error-body',
    title: 'One error shape',
    file: 'app/errors.py',
    code: '    return {"code": code, "message": message, "details": details}',
    explanation: 'Every error response, including validation and 404 errors, is built by error_body.',
  },
  {
    id: 'offline',
    title: 'Offline model',
    file: 'app/llm.py',
    code: '    name = "offline-deterministic"',
    explanation: 'The default model is deterministic and makes no network call. A hosted adapter would replace it without changing the API.',
  },
  {
    id: 'mcp',
    title: 'MCP server name',
    file: 'app/mcp_server.py',
    code: 'mcp = FastMCP("agent-platform-control-plane")',
    explanation: 'The MCP server is a FastMCP instance. Its tools call the same tools.py functions as the REST routes.',
  },
];

export interface FlowStep {
  n: number;
  title: string;
  where: string;
  detail: string;
}

/** The path one authenticated request takes, step by step. */
export const REQUEST_FLOW: FlowStep[] = [
  { n: 1, title: 'Bearer token read', where: 'app/main.py: current_principal', detail: 'The Authorization header is read. No header gives 401.' },
  { n: 2, title: 'Token verified and principal rebuilt', where: 'app/tools.py: resolve_principal', detail: 'The token is decoded, then the user row and tenant are read again, so roles are never trusted from the token.' },
  { n: 3, title: 'Rate limit counted', where: 'app/main.py: rate_limited', detail: 'The per-tenant window is incremented. Over the limit gives 429 with Retry-After.' },
  { n: 4, title: 'Permission checked', where: 'app/main.py: require', detail: 'The named permission (for example runs:write) must be in the principal set, or 403.' },
  { n: 5, title: 'Domain function runs', where: 'app/tools.py: create_run and friends', detail: 'Tenant filter, clearance, active-agent check, masking and the idempotency lookup happen here.' },
  { n: 6, title: 'Store read or write', where: 'app/store.py: MemoryStore or PostgresStore', detail: 'Rows are read and written. The PostgreSQL schema is in database/migrations.' },
  { n: 7, title: 'Response with trace id', where: 'app/main.py: trace_and_headers', detail: 'The response carries X-Trace-Id and no-store caching for /v1 paths.' },
];
