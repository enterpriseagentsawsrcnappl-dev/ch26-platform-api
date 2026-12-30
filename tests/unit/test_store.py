import pytest

from app.config import Settings
from app.store import DuplicateKey, MemoryStore, _check_columns, build_store


def test_memory_store_crud_and_tenant_isolation():
    store = MemoryStore()
    row = store.insert("agents", {"tenant_id": "t1", "name": "a-one", "framework": "custom"})
    assert store.get("agents", row["id"], "t1")["name"] == "a-one"
    assert store.get("agents", row["id"], "t2") is None  # other tenant cannot see it
    assert store.update("agents", row["id"], {"name": "a-two"}, "t2") is None
    assert store.update("agents", row["id"], {"name": "a-two"}, "t1")["name"] == "a-two"
    assert store.delete("agents", row["id"], "t2") is False
    assert store.delete("agents", row["id"], "t1") is True
    assert store.get("agents", row["id"]) is None


def test_memory_store_enforces_unique_keys_like_postgres():
    store = MemoryStore()
    store.insert("agents", {"tenant_id": "t1", "name": "dup-agent", "framework": "custom"})
    with pytest.raises(DuplicateKey):
        store.insert("agents", {"tenant_id": "t1", "name": "dup-agent", "framework": "custom"})
    # Same name in another tenant is allowed.
    store.insert("agents", {"tenant_id": "t2", "name": "dup-agent", "framework": "custom"})


def test_memory_store_unique_violation_on_update():
    store = MemoryStore()
    store.insert("tools", {"tenant_id": "t1", "name": "a.one"})
    second = store.insert("tools", {"tenant_id": "t1", "name": "b.two"})
    with pytest.raises(DuplicateKey):
        store.update("tools", second["id"], {"name": "a.one"}, "t1")


def test_memory_store_returns_copies():
    store = MemoryStore()
    row = store.insert("users", {"tenant_id": "t", "username": "copy-user", "roles": ["sre"]})
    row["roles"].append("platform_admin")
    assert store.get("users", row["id"])["roles"] == ["sre"]


def test_select_supports_where_in_and_pagination():
    store = MemoryStore()
    for i in range(5):
        store.insert("knowledge_sources", {"tenant_id": "t", "name": f"s-{i}", "classification": "public" if i % 2 else "restricted"})
    public = store.select("knowledge_sources", tenant_id="t", where_in={"classification": ["public"]})
    assert len(public) == 2
    page = store.select("knowledge_sources", tenant_id="t", limit=2, offset=2)
    assert len(page) == 2 and page[0]["name"] == "s-2"


def test_unknown_table_is_rejected():
    store = MemoryStore()
    with pytest.raises(ValueError):
        store.select("pg_user")


def test_column_names_are_checked_before_sql():
    with pytest.raises(ValueError):
        _check_columns(["name; DROP TABLE users"])
    _check_columns(["tenant_id", "created_at"])


def test_ping_and_default_store_is_memory():
    store = build_store(Settings(environment="test"))
    assert isinstance(store, MemoryStore)
    assert store.ping() is True
