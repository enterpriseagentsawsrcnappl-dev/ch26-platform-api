"""Persistence behind one small protocol.

MemoryStore backs the unit tests and quick local runs. PostgresStore backs the compose stack and the
integration test. Both enforce the same unique keys, so a duplicate write fails the same way in both.
Table and column names are checked against a whitelist before they reach SQL.
"""

from __future__ import annotations

import re
import threading
import uuid
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from app.config import Settings

TABLES = frozenset({"tenants", "users", "agents", "tools", "knowledge_sources", "agent_runs"})
UNIQUE_KEYS: dict[str, tuple[str, ...]] = {
    "tenants": ("slug",),
    "users": ("username",),
    "agents": ("tenant_id", "name"),
    "tools": ("tenant_id", "name"),
    "knowledge_sources": ("tenant_id", "name"),
    "agent_runs": ("tenant_id", "idempotency_key"),
}
_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")


class DuplicateKey(Exception):
    """A row would break a unique key."""


class Store(Protocol):
    def ping(self) -> bool: ...
    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]: ...
    def get(self, table: str, record_id: str, tenant_id: str | None = None) -> dict[str, Any] | None: ...
    def select(self, table: str, *, tenant_id: str | None = None, where: dict[str, Any] | None = None,
               where_in: dict[str, list[Any]] | None = None, limit: int | None = None,
               offset: int = 0) -> list[dict[str, Any]]: ...
    def update(self, table: str, record_id: str, changes: dict[str, Any],
               tenant_id: str | None = None) -> dict[str, Any] | None: ...
    def delete(self, table: str, record_id: str, tenant_id: str | None = None) -> bool: ...


def _check_table(table: str) -> None:
    if table not in TABLES:
        raise ValueError(f"unknown table: {table}")


def _check_columns(columns: list[str]) -> None:
    for column in columns:
        if not _IDENT.match(column):
            raise ValueError(f"invalid column name: {column}")


def _now() -> datetime:
    return datetime.now(UTC)


class MemoryStore:
    """Dictionary-backed store. Thread-safe; returns copies so callers cannot mutate stored rows."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._tables: dict[str, dict[str, dict[str, Any]]] = {t: {} for t in TABLES}

    def ping(self) -> bool:
        return True

    def _check_unique(self, table: str, row: dict[str, Any]) -> None:
        keys = UNIQUE_KEYS.get(table, ())
        for other in self._tables[table].values():
            if other["id"] != row["id"] and all(other.get(k) == row.get(k) for k in keys):
                raise DuplicateKey(f"{table} unique key {keys} already in use")

    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        _check_table(table)
        with self._lock:
            rec = deepcopy(row)
            rec.setdefault("id", str(uuid.uuid4()))
            rec.setdefault("created_at", _now())
            rec.setdefault("updated_at", rec["created_at"])
            self._check_unique(table, rec)
            self._tables[table][rec["id"]] = rec
            return deepcopy(rec)

    def get(self, table: str, record_id: str, tenant_id: str | None = None) -> dict[str, Any] | None:
        _check_table(table)
        with self._lock:
            rec = self._tables[table].get(str(record_id))
            if rec is None or (tenant_id is not None and rec.get("tenant_id") != tenant_id):
                return None
            return deepcopy(rec)

    def select(self, table: str, *, tenant_id: str | None = None, where: dict[str, Any] | None = None,
               where_in: dict[str, list[Any]] | None = None, limit: int | None = None,
               offset: int = 0) -> list[dict[str, Any]]:
        _check_table(table)
        with self._lock:
            rows = []
            for rec in self._tables[table].values():
                if tenant_id is not None and rec.get("tenant_id") != tenant_id:
                    continue
                if where and any(rec.get(k) != v for k, v in where.items()):
                    continue
                if where_in and any(rec.get(k) not in v for k, v in where_in.items()):
                    continue
                rows.append(deepcopy(rec))
        end = None if limit is None else offset + limit
        return rows[offset:end]

    def update(self, table: str, record_id: str, changes: dict[str, Any],
               tenant_id: str | None = None) -> dict[str, Any] | None:
        _check_table(table)
        with self._lock:
            current = self._tables[table].get(str(record_id))
            if current is None or (tenant_id is not None and current.get("tenant_id") != tenant_id):
                return None
            candidate = deepcopy(current)
            candidate.update(deepcopy(changes))
            candidate["updated_at"] = _now()
            self._check_unique(table, candidate)
            self._tables[table][str(record_id)] = candidate
            return deepcopy(candidate)

    def delete(self, table: str, record_id: str, tenant_id: str | None = None) -> bool:
        _check_table(table)
        with self._lock:
            current = self._tables[table].get(str(record_id))
            if current is None or (tenant_id is not None and current.get("tenant_id") != tenant_id):
                return False
            del self._tables[table][str(record_id)]
            return True


def _normalize(row: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in row.items()}


class PostgresStore:  # pragma: no cover - exercised by the compose stack and the PostgreSQL integration test
    """PostgreSQL store (psycopg 3). One connection, serialised by a lock; each statement autocommits."""

    def __init__(self, database_url: str) -> None:
        import psycopg
        from psycopg.rows import dict_row

        self._psycopg = psycopg
        self._conn = psycopg.connect(database_url, autocommit=True, row_factory=dict_row)
        self._lock = threading.Lock()

    @staticmethod
    def _adapt(value: Any) -> Any:
        if isinstance(value, dict):
            from psycopg.types.json import Jsonb

            return Jsonb(value)
        return value

    def _rows(self, sql: str, params: list[Any]) -> list[dict[str, Any]]:
        with self._lock:
            try:
                cur = self._conn.execute(sql, params)
                rows = cur.fetchall() if cur.description else []
            except self._psycopg.errors.UniqueViolation as exc:
                raise DuplicateKey(str(exc)) from exc
        return [_normalize(r) for r in rows]

    def ping(self) -> bool:
        return bool(self._rows("SELECT 1 AS ok", []))

    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        _check_table(table)
        columns = list(row)
        _check_columns(columns)
        placeholders = ", ".join(["%s"] * len(columns))
        sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) RETURNING *"
        return self._rows(sql, [self._adapt(row[c]) for c in columns])[0]

    def get(self, table: str, record_id: str, tenant_id: str | None = None) -> dict[str, Any] | None:
        _check_table(table)
        sql = f"SELECT * FROM {table} WHERE id = %s"
        params: list[Any] = [str(record_id)]
        if tenant_id is not None:
            sql += " AND tenant_id = %s"
            params.append(tenant_id)
        rows = self._rows(sql, params)
        return rows[0] if rows else None

    def select(self, table: str, *, tenant_id: str | None = None, where: dict[str, Any] | None = None,
               where_in: dict[str, list[Any]] | None = None, limit: int | None = None,
               offset: int = 0) -> list[dict[str, Any]]:
        _check_table(table)
        clauses: list[str] = []
        params: list[Any] = []
        if tenant_id is not None:
            clauses.append("tenant_id = %s")
            params.append(tenant_id)
        for column, value in (where or {}).items():
            _check_columns([column])
            clauses.append(f"{column} = %s")
            params.append(value)
        for column, values in (where_in or {}).items():
            _check_columns([column])
            clauses.append(f"{column} = ANY(%s)")
            params.append(list(values))
        sql = f"SELECT * FROM {table}"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY created_at, id"
        if limit is not None:
            sql += " LIMIT %s OFFSET %s"
            params += [limit, offset]
        return self._rows(sql, params)

    def update(self, table: str, record_id: str, changes: dict[str, Any],
               tenant_id: str | None = None) -> dict[str, Any] | None:
        _check_table(table)
        if not changes:
            return self.get(table, record_id, tenant_id)
        columns = list(changes)
        _check_columns(columns)
        assignments = [f"{c} = %s" for c in columns] + ["updated_at = now()"]
        sql = f"UPDATE {table} SET {', '.join(assignments)} WHERE id = %s"
        params: list[Any] = [self._adapt(changes[c]) for c in columns] + [str(record_id)]
        if tenant_id is not None:
            sql += " AND tenant_id = %s"
            params.append(tenant_id)
        rows = self._rows(sql + " RETURNING *", params)
        return rows[0] if rows else None

    def delete(self, table: str, record_id: str, tenant_id: str | None = None) -> bool:
        _check_table(table)
        sql = f"DELETE FROM {table} WHERE id = %s"
        params: list[Any] = [str(record_id)]
        if tenant_id is not None:
            sql += " AND tenant_id = %s"
            params.append(tenant_id)
        return bool(self._rows(sql + " RETURNING id", params))


def build_store(settings: Settings) -> Store:
    if settings.database_url:
        return PostgresStore(settings.database_url)
    return MemoryStore()
