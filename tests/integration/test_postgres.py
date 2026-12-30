"""PostgreSQL integration tests. They need a disposable database and are skipped otherwise.

Run:  PLATFORM_TEST_DATABASE_URL=postgresql://user:pass@localhost:25026/platform_test \
      pytest tests/integration
The database name must contain "test": these tests drop and recreate every table.
"""

import os
import uuid

import pytest

URL = os.environ.get("PLATFORM_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="set PLATFORM_TEST_DATABASE_URL to run PostgreSQL tests")
TABLES = {"tenants", "users", "agents", "tools", "knowledge_sources", "agent_runs"}


def _tables() -> set[str]:
    import psycopg

    with psycopg.connect(URL) as conn:
        rows = conn.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'").fetchall()
    return {r[0] for r in rows}


@pytest.fixture(scope="module", autouse=True)
def _safe_database():
    assert "test" in URL.rsplit("/", 1)[-1], "refusing to run destructive tests on a non-test database"


def test_migrations_apply_and_roll_back_in_a_test_database():
    # Acceptance criterion: migrations apply and roll back in a test database.
    from scripts import migrate

    migrate.downgrade(URL, steps=None)  # clean slate
    assert not (TABLES & _tables())
    assert migrate.upgrade(URL) == ["0001_platform_core", "0002_agent_runs"]
    assert TABLES <= _tables()
    assert migrate.downgrade(URL, steps=None) == ["0002_agent_runs", "0001_platform_core"]
    assert not (TABLES & _tables())
    assert migrate.upgrade(URL) == ["0001_platform_core", "0002_agent_runs"]
    assert migrate.upgrade(URL) == []  # applying again is a no-op


def test_api_runs_end_to_end_on_postgres():
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app
    from app.seed import seed_demo
    from app.store import PostgresStore
    from scripts import migrate

    migrate.upgrade(URL)
    settings = Settings(environment="test", database_url=URL, rate_limit_per_minute=10_000)
    store = PostgresStore(URL)
    seed_demo(store, settings)
    with TestClient(create_app(settings, store)) as client:
        assert client.get("/health/ready").json()["checks"]["store"] == "ok"
        token = client.post("/v1/auth/login", json={
            "username": "dev", "password": settings.demo_password.get_secret_value()}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        agents = client.get("/v1/agents?limit=50", headers=headers).json()["items"]
        research = next(a for a in agents if a["name"] == "research-assistant")
        key = f"pg-run-{uuid.uuid4().hex}"
        run = client.post(f"/v1/agents/{research['id']}/runs", headers={**headers, "Idempotency-Key": key},
                          json={"input": {"question": "mail bea@acme.example"}})
        assert run.status_code == 202
        finished = client.get(f"/v1/runs/{run.json()['id']}", headers=headers).json()
        assert finished["status"] == "succeeded"
        assert finished["input"] == {"question": "mail b***@acme.example"}  # masked in the database too
        admin = client.post("/v1/auth/login", json={
            "username": "alice", "password": settings.demo_password.get_secret_value()}).json()["access_token"]
        conflict = client.post("/v1/agents", headers={"Authorization": f"Bearer {admin}"},
                               json={"name": "research-assistant", "framework": "custom"})
        assert conflict.status_code == 409 and conflict.json()["code"] == "CONFLICT"
