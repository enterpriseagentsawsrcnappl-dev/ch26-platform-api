from pathlib import Path

import pytest

from scripts import migrate

MIGRATIONS = Path(__file__).resolve().parents[2] / "database" / "migrations"


def test_every_version_has_an_up_and_a_down_file():
    # Forward and backward migrations are both required, so every version can be rolled back.
    versions = migrate.discover(MIGRATIONS)
    assert [m.version for m in versions] == ["0001_platform_core", "0002_agent_runs"]
    for m in versions:
        assert m.up.exists() and m.down.exists()


def test_up_files_create_and_down_files_drop_each_table():
    up = (MIGRATIONS / "0001_platform_core.up.sql").read_text()
    down = (MIGRATIONS / "0001_platform_core.down.sql").read_text()
    for table in ("tenants", "users", "agents", "tools", "knowledge_sources"):
        assert f"CREATE TABLE {table} " in up
        assert f"DROP TABLE IF EXISTS {table};" in down
    run_up = (MIGRATIONS / "0002_agent_runs.up.sql").read_text()
    assert "UNIQUE (tenant_id, idempotency_key)" in run_up
    assert "DROP TABLE IF EXISTS agent_runs;" in (MIGRATIONS / "0002_agent_runs.down.sql").read_text()


def test_discover_rejects_a_version_missing_its_down_file(tmp_path: Path):
    (tmp_path / "0001_a.up.sql").write_text("SELECT 1;")
    (tmp_path / "0001_a.down.sql").write_text("SELECT 1;")
    (tmp_path / "0002_b.up.sql").write_text("SELECT 1;")
    with pytest.raises(ValueError, match="0002_b"):
        migrate.discover(tmp_path)


def test_discover_ignores_unrelated_files(tmp_path: Path):
    (tmp_path / "README.md").write_text("x")
    (tmp_path / "0001_a.up.sql").write_text("SELECT 1;")
    (tmp_path / "0001_a.down.sql").write_text("SELECT 1;")
    assert [m.version for m in migrate.discover(tmp_path)] == ["0001_a"]


def test_pending_skips_applied_versions():
    versions = migrate.discover(MIGRATIONS)
    assert [m.version for m in migrate.pending(versions, {"0001_platform_core"})] == ["0002_agent_runs"]


def test_rollback_plan_is_newest_first_and_respects_steps():
    versions = migrate.discover(MIGRATIONS)
    applied = {"0001_platform_core", "0002_agent_runs"}
    assert [m.version for m in migrate.rollback_plan(versions, applied, 1)] == ["0002_agent_runs"]
    assert [m.version for m in migrate.rollback_plan(versions, applied, None)] == ["0002_agent_runs", "0001_platform_core"]
    assert migrate.rollback_plan(versions, set(), None) == []
    with pytest.raises(ValueError):
        migrate.rollback_plan(versions, applied, 0)


def test_cli_requires_a_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit):
        migrate.main(["status"])


def test_cli_rejects_unknown_command():
    with pytest.raises(SystemExit):
        migrate.main(["sideways"])
