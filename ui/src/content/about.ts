/** Content for "About this Project". Statements are checked against the README, the PRD and the code. */

export const PRD_PATH = 'PRDs/PRD-CH26-PLATFORM-API.md (book folder Volume-7-Architecting-Enterprise-Agentic-AI-with-AWS)';

export const PURPOSE =
  'A FastAPI control plane that manages agents, tools, knowledge sources, runs and users for a multi-tenant agent platform. It is a standalone project, built from PRD-CH26-PLATFORM-API.';

export const IMPLEMENTED: string[] = [
  'Create, read, update and delete routes for agents, tools, knowledge sources, runs (cancel and delete) and users.',
  'A bearer token on every route except /health/live, /health/ready and POST /v1/auth/login. Missing tokens get 401.',
  'Role permissions checked per route, data clearance on knowledge sources, and tenant scope taken from the token.',
  'Idempotent run creation with an Idempotency-Key header, and a per-tenant rate limit with X-RateLimit headers.',
  'An OpenAPI 3.1 document at /openapi.json with 29 operations, and Swagger UI at /docs.',
  'Versioned PostgreSQL migrations with up and down scripts (0001_platform_core, 0002_agent_runs) and a migrate command.',
  'Demo data that is refused in production, both at settings load and in the seed function.',
  'Seven MCP tools over stdio that call the same functions as the REST routes.',
  'A React console (this UI) that shows the routes, the API reference and the knowledge pages.',
];

/** The README's "Not exercised" list, quoted as written. Each line is a bold label and its text. */
export const NOT_EXERCISED: { label: string; text: string }[] = [
  {
    label: 'Docker Compose stack.',
    text: 'Docker was not running when this project was built, so `docker compose up` was not run. `docker compose config` was run and parses. The API and migrations were run locally with uvicorn on port 19026 against PostgreSQL 17.',
  },
  {
    label: 'pgvector.',
    text: 'The compose file uses the pgvector image, but no migration creates a vector column. The PRD does not require one.',
  },
  {
    label: 'AWS.',
    text: 'No ECS, Aurora, Secrets Manager, ALB or WAF code exists. There is no infrastructure code and no AWS adapter. Secrets come from environment variables. Login is not rate limited per user (only per tenant on authenticated calls).',
  },
  {
    label: 'Live load, timeouts and retries.',
    text: 'Nothing calls an external service, so there are no outbound timeouts or retries. The single PostgreSQL connection is not pooled.',
  },
  {
    label: 'OpenAPI validator.',
    text: 'The document is checked for structure, not by an external JSON Schema validator.',
  },
  {
    label: 'Observability.',
    text: 'A request access log and `X-Trace-Id` exist. There are no metrics or OpenTelemetry traces.',
  },
  {
    label: 'Model.',
    text: 'The run executor uses a deterministic offline model. No hosted model adapter is included.',
  },
  {
    label: 'Multi-process rate limit.',
    text: 'The rate limiter is in memory, so it is per process.',
  },
];

export type AcceptanceStatus = 'met' | 'partly' | 'met-local';

export interface AcceptanceRow {
  criterion: string;
  status: AcceptanceStatus;
  statusText: string;
  evidence: string;
}

/** PRD section 8, with the status the README records and the test that backs it. */
export const ACCEPTANCE: AcceptanceRow[] = [
  {
    criterion: 'The published OpenAPI document validates and every route appears in it.',
    status: 'partly',
    statusText: 'Partly met',
    evidence: 'test_openapi_document_lists_every_route_with_summary_tags_and_models checks all 29 operations. No external OpenAPI validator was run.',
  },
  {
    criterion: 'Every non-health route rejects an unauthenticated request.',
    status: 'met',
    statusText: 'Met',
    evidence: 'test_every_non_health_route_rejects_an_unauthenticated_request walks every route and expects 401.',
  },
  {
    criterion: 'Migrations apply and roll back in a test database.',
    status: 'met-local',
    statusText: 'Met locally',
    evidence: 'tests/integration/test_postgres.py passed against PostgreSQL 17. It is skipped unless PLATFORM_TEST_DATABASE_URL is set. Not run on the compose PostgreSQL 16 image.',
  },
  {
    criterion: 'Production startup refuses demo seed data.',
    status: 'met',
    statusText: 'Met',
    evidence: 'test_production_refuses_demo_seed (settings) and test_seed_refused_in_production_even_if_settings_are_bypassed (seed).',
  },
];

/** Why the UI exists, given the PRD scope. */
export const SCOPE_NOTE =
  'PRD section 10 leaves front-end design out of scope. This console was added as a teaching aid for the routes; it does not change the API contract.';
