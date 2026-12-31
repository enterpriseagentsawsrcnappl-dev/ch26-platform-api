export interface ToolEntry {
  name: string;
  version: string;
  kind: 'Language' | 'Web framework' | 'Server' | 'Validation' | 'Database' | 'Database driver' | 'Auth' | 'Protocol' | 'Testing' | 'Build' | 'UI library' | 'Routing' | 'Container' | 'Runtime';
  role: string;
  /** Where it is declared or used. */
  where: string;
}

/** Each entry is taken from pyproject.toml, package.json, the Dockerfiles or the compose files. Versions are as pinned. */
export const TOOLS: ToolEntry[] = [
  { name: 'Python', version: '3.12 (python:3.12-slim image)', kind: 'Runtime', role: 'Language for the API, store, migrations, MCP server and tests.', where: 'pyproject.toml (requires-python); Dockerfile.' },
  { name: 'FastAPI', version: '0.169.0', kind: 'Web framework', role: 'Routes, dependencies, typed request and response models, and the OpenAPI document with Swagger UI.', where: 'pyproject.toml; app/main.py.' },
  { name: 'Uvicorn', version: '0.38.0', kind: 'Server', role: 'ASGI server that runs app.main:app in the container.', where: 'pyproject.toml; Dockerfile (CMD).' },
  { name: 'Pydantic', version: '2.14.4', kind: 'Validation', role: 'Strict request models (extra fields refused), response models and secret fields.', where: 'pyproject.toml; app/schemas.py.' },
  { name: 'pydantic-settings', version: '2.10.1', kind: 'Validation', role: 'Reads PLATFORM_* environment variables into Settings.', where: 'pyproject.toml; app/config.py.' },
  { name: 'PyJWT', version: '2.15.1', kind: 'Auth', role: 'Signs and verifies HS256 bearer tokens with issuer, audience and expiry checks.', where: 'pyproject.toml; app/security.py.' },
  { name: 'psycopg (binary)', version: '3.3.11', kind: 'Database driver', role: 'PostgreSQL driver behind PostgresStore and the migration script.', where: 'pyproject.toml; app/store.py; scripts/migrate.py.' },
  { name: 'PostgreSQL (pgvector image)', version: 'pgvector/pgvector:pg16', kind: 'Database', role: 'Stores tenants, users, agents, tools, knowledge sources and runs. The pgvector image is used, but no migration creates a vector column.', where: 'docker-compose.yml (postgres service); database/migrations/.' },
  { name: 'MCP Python SDK (FastMCP)', version: '1.30.0', kind: 'Protocol', role: 'Exposes seven tools over stdio for MCP clients.', where: 'pyproject.toml; app/mcp_server.py.' },
  { name: 'pytest', version: '8.4.1', kind: 'Testing', role: 'Unit and integration test runner.', where: 'pyproject.toml (test extra); pytest.ini.' },
  { name: 'httpx', version: '0.29.0', kind: 'Testing', role: 'HTTP client under FastAPI TestClient, used by the API tests.', where: 'pyproject.toml (test extra); tests/unit/conftest.py (TestClient).' },
  { name: 'pytest-cov', version: '6.2.1', kind: 'Testing', role: 'Line coverage for app/.', where: 'pyproject.toml (test extra).' },
  { name: 'Docker and Docker Compose', version: 'compose file format (no version key)', kind: 'Container', role: 'Runs postgres, a one-shot migrate job, the API and the UI.', where: 'docker-compose.yml; Dockerfile; ui/Dockerfile.' },
  { name: 'React', version: '^18.3.1', kind: 'UI library', role: 'Renders the console pages and the animated SVG diagrams.', where: 'ui/package.json; ui/src/main.tsx.' },
  { name: 'React Router', version: '^7.18.8', kind: 'Routing', role: 'Left-menu routes such as /api and /knowledge/glossary.', where: 'ui/package.json; ui/src/App.tsx.' },
  { name: 'TypeScript', version: '^5.6.3', kind: 'Build', role: 'Type checking for the console (npm run typecheck).', where: 'ui/package.json; ui/tsconfig.json.' },
  { name: 'Vite', version: '^7.3.8', kind: 'Build', role: 'Dev server, production build and preview on port 18026, with a proxy to the API.', where: 'ui/vite.config.ts.' },
  { name: '@vitejs/plugin-react', version: '^4.3.4', kind: 'Build', role: 'JSX transform for Vite.', where: 'ui/vite.config.ts.' },
  { name: 'Vitest', version: '^3.2.7', kind: 'Testing', role: 'Offline UI tests (npm test), with v8 coverage thresholds.', where: 'ui/package.json; ui/vite.config.ts.' },
  { name: '@testing-library/react and dom', version: '^16.1.0 and ^10.4.2', kind: 'Testing', role: 'Renders components and queries them the way a user would.', where: 'ui/package.json; ui/src/test/render.tsx.' },
  { name: 'jsdom', version: '^31.3.0', kind: 'Testing', role: 'Browser-like DOM for UI tests.', where: 'ui/package.json; ui/vite.config.ts.' },
  { name: 'Node.js (node:22-alpine image)', version: '22', kind: 'Runtime', role: 'Builds and serves the UI in its container.', where: 'ui/Dockerfile.' },
];
