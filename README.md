# ch26-platform-api: agentic AI platform control-plane API

Chapter 26 (Enterprise Agentic AI Platform Architecture on AWS). A FastAPI control plane that manages
**agents, tools, knowledge sources, runs and users** for a multi-tenant agent platform. It is a standalone
project: the monorepo version depends on a shared `agentic-core` package that is not in this folder.

- PRD: `PRDs/PRD-CH26-PLATFORM-API.md` (in the book's `Volume-7-Architecting-Enterprise-Agentic-AI-with-AWS` folder)
- Ports: console (UI) **18026**, API **19026**, PostgreSQL (pgvector image) **25026**
- Synthetic data only. Demo passwords are local-only and refused in production.

## Run it

### Unit tests (no Docker, no network, no AWS credentials)

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test]"
pytest -q tests/unit --cov=app --cov-report=term
```

### Docker Compose (PostgreSQL, migrations, API)

```bash
docker compose up --build
open http://localhost:19026/docs
```

The `migrate` service applies `database/migrations` once, then the API starts. Stop with `docker compose down`.
For a PostgreSQL integration test: `PLATFORM_TEST_DATABASE_URL=postgresql://platform:platform-local-only@localhost:25026/platform_test pytest tests/integration`
(the database name must contain `test`, because the test drops and recreates tables).

### Console (React UI, port 18026)

The `ui` service in the same compose file serves the platform console. It waits for the `api` service to be
healthy, then proxies `/v1`, `/health`, `/openapi.json` and `/docs` to it.

```bash
docker compose up --build
open http://localhost:18026          # console
open http://localhost:19026/docs     # Swagger UI
```

Without Docker: `cd ui && npm ci && npm test && npm run build`, then `npm run dev` (port 18026, proxies to
`http://localhost:19026`; set `API_PROXY_TARGET` to change the target).

The console has a left menu in this order:

- **Overview**: an animated SVG of one request through the control plane, health cards (live and ready, no token
  needed), and, after sign-in, live counts for agents, runs, tools, knowledge sources and users.
- **API reference**: every operation from `/openapi.json` (29 for this API), grouped by tag, with request and
  response model names, a filter, and a link to Swagger UI at `/docs`.
- **Knowledge Base**: **Term glossary** (search, grouped by letter, with where each term appears), **About this
  Project** (purpose, what is implemented, the README's "Not exercised" list, and the PRD acceptance status),
  **Tools & Frameworks** (versions from `pyproject.toml`, `ui/package.json` and the Dockerfiles) and **Code
  explainer** (layout file by file, one request step by step, and excerpts copied from the real files). The four
  pages share a tab strip.
- **Check My Understanding** (bottom of the menu): nine multiple-choice questions with explanations.

The UI has no external images or CDNs. Its tests run offline (`npm test`, vitest with coverage thresholds);
they check the glossary and quiz content, the excerpts and the pinned versions against the repository files, and
render every OpenAPI operation from `ui/src/test/openapi.fixture.json`, which is the real `/openapi.json` output of
this API.

### Migrations by hand

```bash
DATABASE_URL=postgresql://... python scripts/migrate.py up
DATABASE_URL=postgresql://... python scripts/migrate.py down --steps 1
DATABASE_URL=postgresql://... python scripts/migrate.py status
```

## Try the API

```bash
TOKEN=$(curl -s -X POST localhost:19026/v1/auth/login -H 'content-type: application/json' \
  -d '{"username":"dev","password":"Demo-Local-2026-only"}' | python -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s localhost:19026/v1/agents -H "Authorization: Bearer $TOKEN"
```

Demo accounts (all in tenant `acme` unless noted): `alice` platform_admin, `dev` agent_developer, `sec`
security_admin, `biz` business_user, `sre` sre, `eve` business_user in `globex` (for isolation checks).

## Endpoints

Every route except `/health/*` and `POST /v1/auth/login` needs `Authorization: Bearer <token>`. Swagger UI is
at `/docs`, the OpenAPI 3.1 document at `/openapi.json`.

| Method and path | Purpose | Permission |
|---|---|---|
| GET `/health/live` | Liveness | none |
| GET `/health/ready` | Readiness (503 when the store is down) | none |
| POST `/v1/auth/login` | Username and password to bearer token | none |
| GET `/v1/auth/me` | The verified caller, permissions and clearance | any token |
| GET, POST `/v1/agents` | List (cursor paged, `status` filter), create | `agents:read`, `agents:write` |
| GET, PATCH, DELETE `/v1/agents/{agent_id}` | Read, update (configuration change bumps `version`), delete if no runs | `agents:*` |
| POST `/v1/agents/{agent_id}/runs` | Queue a run; needs `Idempotency-Key`. 202 new, 200 replay | `runs:write` |
| GET `/v1/runs`, GET, PATCH, DELETE `/v1/runs/{run_id}` | List, read, cancel (`{"status":"cancelled"}`), delete finished | `runs:*` |
| GET, POST `/v1/tools` | List, register | `tools:read`, `tools:write` |
| GET, PATCH, DELETE `/v1/tools/{tool_id}` | Read, update, delete | `tools:*` |
| GET, POST `/v1/knowledge-sources` | List and create, filtered by data classification | `knowledge:*` |
| GET, PATCH, DELETE `/v1/knowledge-sources/{source_id}` | Read, update, delete. Above your clearance returns 404 | `knowledge:*` |
| GET, POST `/v1/users` | List, create | `users:read`, `users:write` |
| GET, PATCH, DELETE `/v1/users/{user_id}` | Read, update, delete (not yourself) | `users:*` |

29 operations in total. Errors are `{"code", "message", "details"}`. Lists return `{"items", "next_cursor"}`.
Each response has `X-Trace-Id`; protected responses have `X-RateLimit-Limit` and `X-RateLimit-Remaining`.

## MCP tools

`python -m app` (or `python -m app.mcp_server`) serves seven tools over stdio. Set `PLATFORM_MCP_TOKEN` to a
token from the login route; without it every tool refuses.

`agents.list`, `agents.get`, `tools.list`, `knowledge.list`, `runs.create`, `runs.get`, `runs.cancel`.

Destructive operations and agent or tool creation are REST-only, by design. See `docs/mcp-agent-invocations.md`.

## Configuration

| Variable | Default | Notes |
|---|---|---|
| `PLATFORM_ENVIRONMENT` | `local` | `local`, `test` or `production` |
| `PLATFORM_DATABASE_URL` | unset (memory store) | Set for PostgreSQL |
| `PLATFORM_DEMO_SEED` | `true` | Must be `false` in production (startup refuses otherwise) |
| `PLATFORM_DEMO_PASSWORD` | local-only value | Demo accounts only |
| `PLATFORM_JWT_SECRET` | local-only value | At least 32 characters; the local default is refused in production |
| `PLATFORM_JWT_TTL_SECONDS` | `3600` | 60 to 86400 |
| `PLATFORM_RATE_LIMIT_PER_MINUTE` | `120` | Per tenant, single process |

Startup errors name the failing setting and the reason. They never print a value.

## Security and data handling

- **Tenant scope from the token only.** Input models reject unknown fields, so `tenant_id` in a body is a 422.
- **Deny by default.** Missing token 401; unknown or deleted user 401; suspended tenant 403; role without the permission 403.
- **Clearance.** Knowledge sources above the caller's clearance are hidden from lists and return 404 on read.
- **Credentials.** Passwords are PBKDF2-SHA256 (210,000 iterations). Password hashes are never returned.
  Knowledge-source URIs containing credentials are rejected.
- **Masking before storage.** Run input is masked (email, phone, card-like numbers) before it is stored.
  User emails are masked on read.
- **Errors.** Validation errors list locations and messages only; they never echo the input.
- **Idempotent writes.** A replayed run request returns the original run. Reusing a key with another body is 409.

## Acceptance criteria (PRD section 8)

| Criterion | Evidence |
|---|---|
| OpenAPI document validates and every route appears in it | `test_openapi_document_lists_every_route_with_summary_tags_and_models`: all 29 operations present, each with summary and tags. This is a structural check; no external OpenAPI validator was run. |
| Every non-health route rejects an unauthenticated request | `test_every_non_health_route_rejects_an_unauthenticated_request` walks every route and expects 401. Login and health are the only exceptions. |
| Migrations apply and roll back in a test database | `tests/integration/test_postgres.py::test_migrations_apply_and_roll_back_in_a_test_database`. Passed against a local PostgreSQL 17 (Homebrew). Not run on the compose PostgreSQL 16 image (Docker was not running). |
| Production startup refuses demo seed data | `test_production_refuses_demo_seed` (settings), `test_seed_refused_in_production_even_if_settings_are_bypassed` (seed). Process-level check: `python -c "import app.main"` with `PLATFORM_ENVIRONMENT=production` and `PLATFORM_DEMO_SEED=true` exits with the reason. |

Functional requirements 1 to 5 map to: CRUD routes (FR1), the auth dependency (FR2), the OpenAPI tests (FR3),
the migration pair tests and the integration test (FR4), and the seed guard (FR5).

## Tests

- **Unit: 120 tests** in `tests/unit/` (all pass). Coverage of `app/`: **96%** of lines
  (`pytest tests/unit --cov=app --cov-report=term`). The PostgreSQL store class is excluded with
  `# pragma: no cover`, as the conventions allow.
- **Integration: 2 tests** in `tests/integration/`. Skipped unless `PLATFORM_TEST_DATABASE_URL` is set. Both
  passed against a local PostgreSQL 17.
- **UI: 65 vitest tests** in `ui/src` (`cd ui && npm test`, offline, with coverage thresholds). `npm run build`
  runs the type check and the production build.

## Not exercised

- **Docker Compose stack.** Docker was not running when this project was built, so `docker compose up` was
  not run. `docker compose config` was run and parses. The API and migrations were run locally with uvicorn
  on port 19026 against PostgreSQL 17.
- **pgvector.** The compose file uses the pgvector image, but no migration creates a vector column. The PRD
  does not require one.
- **AWS.** No ECS, Aurora, Secrets Manager, ALB or WAF code exists. There is no infrastructure code and no
  AWS adapter. Secrets come from environment variables. Login is not rate limited per user (only per tenant on
  authenticated calls).
- **Live load, timeouts and retries.** Nothing calls an external service, so there are no outbound timeouts
  or retries. The single PostgreSQL connection is not pooled.
- **OpenAPI validator.** The document is checked for structure, not by an external JSON Schema validator.
- **Observability.** A request access log and `X-Trace-Id` exist. There are no metrics or OpenTelemetry traces.
- **Model.** The run executor uses a deterministic offline model. No hosted model adapter is included.
- **Multi-process rate limit.** The rate limiter is in memory, so it is per process.

## Changes from the PRD and the monorepo

- Layout: the brief's files are present. `security.py`, `schemas.py`, `errors.py` and `__main__.py` were
  added, and `agent.py` is a plain executor, not a LangGraph graph (no workflow or approval gate in this PRD).
- Monorepo features left out: OPA policy checks, Redis rate limiting, knowledge ingestion and embeddings,
  memory, evaluations, connectors, observability views, governance exports and the Strands adapter. The PRD
  does not name them.
- The monorepo migrations (`001`, `002`) were rewritten as a clean `0001_platform_core` and `0002_agent_runs`
  pair with down scripts. They are not copied byte for byte.
- Demo data follows the monorepo's shape (two tenants, six users, agents, tools, sources) but is re-created
- A React console (`ui/`) was added on request as a teaching aid for the routes. PRD section 10 leaves front-end
  design out of scope; the console does not change the API contract.
  with synthetic names.

## Check My Understanding

1. **Why does the request body reject unknown fields?**
   Because tenant scope must come from the verified token. If a body could set `tenant_id` or `roles`,
   a caller could move data across tenants or grant itself permissions. Extra fields return 422.

2. **Where do a user's roles come from on each request?**
   From the user row in the store, re-read on every call (`resolve_principal`). The token only carries the user
   id and tenant id. A role change or a deleted user takes effect at the next request.

3. **What happens if the same `Idempotency-Key` arrives twice with the same body?**
   The second request returns the original run with HTTP 200 and `Idempotent-Replayed: true`. No second run
   is created and the executor is not scheduled again.

4. **What happens if the same key arrives with a different body?**
   409 `IDEMPOTENCY_KEY_REUSED`. The digest covers the agent id and the input, so a changed body cannot quietly
   return the earlier run.

5. **Why does a run cancelled during execution stay cancelled?**
   `_finish` in `app/agent.py` re-reads the run and only writes a result while the status is still `running`.
   A late model answer cannot overwrite the cancellation.

6. **Why is the production check in two places?**
   `Settings` refuses the combination when it is built, so the process will not start. `seed_demo` refuses again
   in case settings were built another way. The unit tests check both.

7. **How can a startup error leak a secret, and how is that prevented?**
   Pydantic prints the input value in its error messages. The checks are field validators on `SecretStr` values,
   which print masked, and `get_settings` prints only field names and reasons. The test
   `test_startup_reports_field_reasons_without_echoing_values` checks this.

8. **Why does an unknown table name raise before any SQL runs?**
   Table and column names cannot be bound as SQL parameters. The store checks them against a whitelist and an
   identifier pattern first, so a crafted name cannot reach the query text.

## Diagrams

- `docs/architecture.md`: component and layering diagram.
- `docs/request-flow.md`: login, authenticated read, and idempotent run creation.
- `docs/mcp-agent-invocations.md`: an MCP tool call.

The console screenshots are in the Screenshots section below.

## Screenshots

**Compose verification (31 Dec 2026):** `docker compose up --build` started the API and PostgreSQL containers, and `GET http://localhost:19026/health/live` returned HTTP 200. Statements elsewhere in this README that say the stack was not run describe the original build pass; this check ran afterwards.

![Swagger UI](docs/screenshots/swagger.png)

Swagger UI (`/docs`), captured from the running docker compose stack.

Console pages, captured with headless Chrome from the running compose stack (`ui` on port 18026, proxied to the API).
The overview is shown before sign-in, so its counts are not loaded in these images.

| Page | Screenshot |
|---|---|
| Overview (request flow, health cards) | ![Overview](docs/screenshots/overview.png) |
| API reference (every operation) | ![API reference](docs/screenshots/api-reference.png) |
| Knowledge Base: Term glossary | ![Term glossary](docs/screenshots/knowledge-glossary.png) |
| Knowledge Base: About this Project | ![About this Project](docs/screenshots/knowledge-about.png) |
| Knowledge Base: Tools & Frameworks | ![Tools and frameworks](docs/screenshots/knowledge-tools.png) |
| Knowledge Base: Code explainer | ![Code explainer](docs/screenshots/knowledge-code.png) |
| Check My Understanding | ![Check My Understanding](docs/screenshots/check-my-understanding.png) |
