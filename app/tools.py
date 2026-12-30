"""Domain operations shared by the REST routes and the MCP tools.

Tenant scope always comes from the verified Principal, never from a request body. Each function checks
the permission it needs before it reads or writes (deny by default). Inputs are the validated models
from schemas.py, so HTTP and MCP callers get the same rules. Nothing here calls a network service.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import SecretStr

from app.config import Settings
from app.errors import AppError
from app.schemas import (
    AgentIn,
    AgentPatch,
    KnowledgeSourceIn,
    KnowledgeSourcePatch,
    RunIn,
    RunPatch,
    ToolIn,
    ToolPatch,
    UserIn,
    UserPatch,
)
from app.security import (
    Principal,
    TokenError,
    allowed_classifications,
    decode_token,
    hash_password,
    issue_token,
    mask_email,
    mask_payload,
    permissions_for,
    verify_password,
)
from app.store import DuplicateKey, Store

PAGE_MAX = 100
TERMINAL_RUN_STATUSES = frozenset({"succeeded", "failed", "cancelled"})
_UNAUTHENTICATED = "The bearer token is not valid or has expired"


def _now() -> datetime:
    return datetime.now(UTC)


def _pick(row: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    return {f: row.get(f) for f in fields}


def _require(principal: Principal, permission: str) -> None:
    if not principal.has(permission):
        raise AppError(403, "FORBIDDEN", "Your role does not allow this action",
                       {"required_permission": permission})


def _uuid_text(value: str) -> str | None:
    try:
        return str(UUID(str(value)))
    except ValueError:
        return None


def _lookup(store: Store, table: str, record_id: str, principal: Principal, label: str) -> dict[str, Any]:
    key = _uuid_text(record_id)
    row = store.get(table, key, principal.tenant_id) if key else None
    if row is None:
        raise AppError(404, "NOT_FOUND", f"{label} not found")
    return row


def _conflict(message: str) -> AppError:
    return AppError(409, "CONFLICT", message)


def _cursor_offset(cursor: str | None) -> int:
    if cursor is None:
        return 0
    if not cursor.isdigit() or len(cursor) > 9:
        raise AppError(400, "INVALID_CURSOR", "The cursor is not valid")
    return int(cursor)


def _page(store: Store, table: str, principal: Principal, *, limit: int, cursor: str | None,
          present: Any, where: dict[str, Any] | None = None,
          where_in: dict[str, list[Any]] | None = None) -> dict[str, Any]:
    offset = _cursor_offset(cursor)
    rows = store.select(table, tenant_id=principal.tenant_id, where=where, where_in=where_in,
                        limit=limit + 1, offset=offset)
    return {
        "items": [present(r) for r in rows[:limit]],
        "next_cursor": str(offset + limit) if len(rows) > limit else None,
    }


# ---- presenters: the only fields a caller ever sees ----------------------------------
AGENT_FIELDS = ("id", "name", "description", "framework", "status", "version", "configuration",
                "created_at", "updated_at")
TOOL_FIELDS = ("id", "name", "version", "description", "risk", "enabled", "required_permissions",
               "timeout_ms", "created_at", "updated_at")
SOURCE_FIELDS = ("id", "name", "kind", "uri", "classification", "collection", "embedding_model",
                 "status", "created_at", "updated_at")
RUN_FIELDS = ("id", "agent_id", "status", "input", "output", "error_code", "created_by", "started_at",
              "completed_at", "created_at", "updated_at")


def _agent_view(row: dict[str, Any]) -> dict[str, Any]:
    return _pick(row, AGENT_FIELDS)


def _tool_view(row: dict[str, Any]) -> dict[str, Any]:
    return _pick(row, TOOL_FIELDS)


def _source_view(row: dict[str, Any]) -> dict[str, Any]:
    return _pick(row, SOURCE_FIELDS)


def _run_view(row: dict[str, Any]) -> dict[str, Any]:
    return _pick(row, RUN_FIELDS)


def _user_view(row: dict[str, Any]) -> dict[str, Any]:
    view = _pick(row, ("id", "username", "display_name", "roles", "created_at", "updated_at"))
    view["email"] = mask_email(row.get("email"))  # the password hash is never presented
    return view


# ---- authentication -------------------------------------------------------------------
def login(settings: Settings, store: Store, username: str, password: str) -> dict[str, Any]:
    matches = store.select("users", where={"username": username}, limit=1)
    if not matches or not verify_password(password, matches[0]["password_hash"]):
        raise AppError(401, "INVALID_CREDENTIALS", "Username or password is incorrect")
    user = matches[0]
    tenant = store.get("tenants", str(user["tenant_id"]))
    if tenant is None or tenant["status"] != "active":
        raise AppError(403, "TENANT_INACTIVE", "The tenant is suspended or does not exist")
    token, ttl = issue_token(settings, user_id=str(user["id"]), tenant_id=str(user["tenant_id"]))
    return {"access_token": token, "token_type": "bearer", "expires_in": ttl}


def resolve_principal(settings: Settings, store: Store, token: str) -> Principal:
    """Verify a bearer token and rebuild the caller from the current user record."""
    try:
        claims = decode_token(settings, token)
    except TokenError as exc:
        raise AppError(401, "TOKEN_INVALID", _UNAUTHENTICATED) from exc
    user_id = _uuid_text(claims.get("sub", ""))
    user = store.get("users", user_id) if user_id else None
    if user is None or str(user["tenant_id"]) != claims.get("tid"):
        raise AppError(401, "TOKEN_INVALID", _UNAUTHENTICATED)
    tenant = store.get("tenants", str(user["tenant_id"]))
    if tenant is None or tenant["status"] != "active":
        raise AppError(403, "TENANT_INACTIVE", "The tenant is suspended or does not exist")
    roles = tuple(user["roles"])
    return Principal(
        user_id=str(user["id"]),
        username=user["username"],
        tenant_id=str(user["tenant_id"]),
        roles=roles,
        permissions=permissions_for(roles),
        clearance=allowed_classifications(roles),
    )


def me(principal: Principal) -> dict[str, Any]:
    return {
        "user_id": principal.user_id,
        "username": principal.username,
        "tenant_id": principal.tenant_id,
        "roles": list(principal.roles),
        "permissions": sorted(principal.permissions),
        "clearance": list(principal.clearance),
    }


# ---- agents ----------------------------------------------------------------------------
def list_agents(store: Store, principal: Principal, *, limit: int = 20, cursor: str | None = None,
                status: str | None = None) -> dict[str, Any]:
    _require(principal, "agents:read")
    where = {"status": status} if status else None
    return _page(store, "agents", principal, limit=limit, cursor=cursor, present=_agent_view, where=where)


def get_agent(store: Store, principal: Principal, agent_id: str) -> dict[str, Any]:
    _require(principal, "agents:read")
    return _agent_view(_lookup(store, "agents", agent_id, principal, "Agent"))


def create_agent(store: Store, principal: Principal, data: AgentIn) -> dict[str, Any]:
    _require(principal, "agents:write")
    try:
        row = store.insert("agents", {
            "tenant_id": principal.tenant_id, "name": data.name, "description": data.description,
            "framework": data.framework, "status": data.status, "configuration": data.configuration,
            "version": 1,
        })
    except DuplicateKey as exc:
        raise _conflict("An agent with this name already exists") from exc
    return _agent_view(row)


def update_agent(store: Store, principal: Principal, agent_id: str, patch: AgentPatch) -> dict[str, Any]:
    _require(principal, "agents:write")
    current = _lookup(store, "agents", agent_id, principal, "Agent")
    changes = patch.model_dump(exclude_unset=True)
    if not changes:
        return _agent_view(current)
    if "configuration" in changes and changes["configuration"] != current["configuration"]:
        changes["version"] = int(current["version"]) + 1
    try:
        row = store.update("agents", current["id"], changes, principal.tenant_id)
    except DuplicateKey as exc:
        raise _conflict("An agent with this name already exists") from exc
    return _agent_view(row or current)


def delete_agent(store: Store, principal: Principal, agent_id: str) -> None:
    _require(principal, "agents:delete")
    current = _lookup(store, "agents", agent_id, principal, "Agent")
    if store.select("agent_runs", tenant_id=principal.tenant_id, where={"agent_id": current["id"]}, limit=1):
        raise AppError(409, "AGENT_HAS_RUNS", "This agent has runs. Disable it instead of deleting it.")
    store.delete("agents", current["id"], principal.tenant_id)


# ---- tools -----------------------------------------------------------------------------
def list_tools(store: Store, principal: Principal, *, limit: int = 50, cursor: str | None = None) -> dict[str, Any]:
    _require(principal, "tools:read")
    return _page(store, "tools", principal, limit=limit, cursor=cursor, present=_tool_view)


def get_tool(store: Store, principal: Principal, tool_id: str) -> dict[str, Any]:
    _require(principal, "tools:read")
    return _tool_view(_lookup(store, "tools", tool_id, principal, "Tool"))


def create_tool(store: Store, principal: Principal, data: ToolIn) -> dict[str, Any]:
    _require(principal, "tools:write")
    try:
        row = store.insert("tools", {"tenant_id": principal.tenant_id, **data.model_dump()})
    except DuplicateKey as exc:
        raise _conflict("A tool with this name already exists") from exc
    return _tool_view(row)


def update_tool(store: Store, principal: Principal, tool_id: str, patch: ToolPatch) -> dict[str, Any]:
    _require(principal, "tools:write")
    current = _lookup(store, "tools", tool_id, principal, "Tool")
    changes = patch.model_dump(exclude_unset=True)
    try:
        row = store.update("tools", current["id"], changes, principal.tenant_id) if changes else current
    except DuplicateKey as exc:
        raise _conflict("A tool with this name already exists") from exc
    return _tool_view(row or current)


def delete_tool(store: Store, principal: Principal, tool_id: str) -> None:
    _require(principal, "tools:delete")
    current = _lookup(store, "tools", tool_id, principal, "Tool")
    store.delete("tools", current["id"], principal.tenant_id)


# ---- knowledge sources (clearance-filtered) -----------------------------------------------
def _readable(principal: Principal, row: dict[str, Any]) -> dict[str, Any]:
    if row["classification"] not in principal.clearance:
        raise AppError(404, "NOT_FOUND", "Knowledge source not found")  # do not reveal that it exists
    return row


def list_sources(store: Store, principal: Principal, *, limit: int = 20, cursor: str | None = None) -> dict[str, Any]:
    _require(principal, "knowledge:read")
    return _page(store, "knowledge_sources", principal, limit=limit, cursor=cursor, present=_source_view,
                 where_in={"classification": list(principal.clearance)})


def get_source(store: Store, principal: Principal, source_id: str) -> dict[str, Any]:
    _require(principal, "knowledge:read")
    return _source_view(_readable(principal, _lookup(store, "knowledge_sources", source_id, principal, "Knowledge source")))


def _check_clearance(principal: Principal, classification: str) -> None:
    if classification not in principal.clearance:
        raise AppError(403, "CLEARANCE_EXCEEDED", "Your role cannot handle this classification",
                       {"classification": classification})


def create_source(store: Store, principal: Principal, data: KnowledgeSourceIn) -> dict[str, Any]:
    _require(principal, "knowledge:write")
    _check_clearance(principal, data.classification)
    try:
        row = store.insert("knowledge_sources", {"tenant_id": principal.tenant_id, **data.model_dump(), "status": "pending"})
    except DuplicateKey as exc:
        raise _conflict("A knowledge source with this name already exists") from exc
    return _source_view(row)


def update_source(store: Store, principal: Principal, source_id: str, patch: KnowledgeSourcePatch) -> dict[str, Any]:
    _require(principal, "knowledge:write")
    current = _readable(principal, _lookup(store, "knowledge_sources", source_id, principal, "Knowledge source"))
    changes = patch.model_dump(exclude_unset=True)
    if "classification" in changes:
        _check_clearance(principal, changes["classification"])
    try:
        row = store.update("knowledge_sources", current["id"], changes, principal.tenant_id) if changes else current
    except DuplicateKey as exc:
        raise _conflict("A knowledge source with this name already exists") from exc
    return _source_view(row or current)


def delete_source(store: Store, principal: Principal, source_id: str) -> None:
    _require(principal, "knowledge:write")
    current = _readable(principal, _lookup(store, "knowledge_sources", source_id, principal, "Knowledge source"))
    store.delete("knowledge_sources", current["id"], principal.tenant_id)


# ---- runs (idempotent create) ----------------------------------------------------------------
def _digest(agent_id: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps({"agent_id": agent_id, "input": payload}, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def create_run(store: Store, principal: Principal, agent_id: str, data: RunIn,
               idempotency_key: str) -> tuple[dict[str, Any], bool]:
    """Queue a run. Returns (run, created). A replayed key returns the original run with created=False."""
    _require(principal, "runs:write")
    agent = _lookup(store, "agents", agent_id, principal, "Agent")
    digest = _digest(str(agent["id"]), data.input)
    replay = store.select("agent_runs", tenant_id=principal.tenant_id,
                          where={"idempotency_key": idempotency_key}, limit=1)
    if replay:
        if replay[0]["request_digest"] != digest:
            raise AppError(409, "IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was used for a different request")
        return _run_view(replay[0]), False
    if agent["status"] != "active":
        raise AppError(409, "AGENT_NOT_ACTIVE", "Only active agents can run")
    try:
        row = store.insert("agent_runs", {
            "tenant_id": principal.tenant_id,
            "agent_id": agent["id"],
            "idempotency_key": idempotency_key,
            "request_digest": digest,
            "status": "queued",
            "input": mask_payload(data.input),
            "output": None,
            "error_code": None,
            "created_by": principal.user_id,
            "started_at": None,
            "completed_at": None,
        })
    except DuplicateKey as exc:
        raise _conflict("This Idempotency-Key is already in use") from exc
    return _run_view(row), True


def list_runs(store: Store, principal: Principal, *, limit: int = 20, cursor: str | None = None,
              agent_id: str | None = None, status: str | None = None) -> dict[str, Any]:
    _require(principal, "runs:read")
    where: dict[str, Any] = {}
    if agent_id:
        agent_key = _uuid_text(agent_id)
        if agent_key is None:  # not a UUID, so no run can match: an empty page, not a database error
            return {"items": [], "next_cursor": None}
        where["agent_id"] = agent_key
    if status:
        where["status"] = status
    return _page(store, "agent_runs", principal, limit=limit, cursor=cursor, present=_run_view,
                 where=where or None)


def get_run(store: Store, principal: Principal, run_id: str) -> dict[str, Any]:
    _require(principal, "runs:read")
    return _run_view(_lookup(store, "agent_runs", run_id, principal, "Run"))


def cancel_run(store: Store, principal: Principal, run_id: str, patch: RunPatch) -> dict[str, Any]:
    _require(principal, "runs:write")
    current = _lookup(store, "agent_runs", run_id, principal, "Run")
    if current["status"] in TERMINAL_RUN_STATUSES:
        raise AppError(409, "INVALID_TRANSITION", "A finished run cannot be cancelled",
                       {"status": current["status"]})
    row = store.update("agent_runs", current["id"], {"status": patch.status, "completed_at": _now()},
                       principal.tenant_id)
    return _run_view(row or current)


def delete_run(store: Store, principal: Principal, run_id: str) -> None:
    _require(principal, "runs:delete")
    current = _lookup(store, "agent_runs", run_id, principal, "Run")
    if current["status"] not in TERMINAL_RUN_STATUSES:
        raise AppError(409, "RUN_IN_PROGRESS", "Cancel the run before deleting it", {"status": current["status"]})
    store.delete("agent_runs", current["id"], principal.tenant_id)


# ---- users ------------------------------------------------------------------------------------
def list_users(store: Store, principal: Principal, *, limit: int = 20, cursor: str | None = None) -> dict[str, Any]:
    _require(principal, "users:read")
    return _page(store, "users", principal, limit=limit, cursor=cursor, present=_user_view)


def get_user(store: Store, principal: Principal, user_id: str) -> dict[str, Any]:
    _require(principal, "users:read")
    return _user_view(_lookup(store, "users", user_id, principal, "User"))


def create_user(store: Store, principal: Principal, data: UserIn) -> dict[str, Any]:
    _require(principal, "users:write")
    try:
        row = store.insert("users", {
            "tenant_id": principal.tenant_id,
            "username": data.username,
            "display_name": data.display_name,
            "email": data.email,
            "roles": list(data.roles),
            "password_hash": hash_password(data.password.get_secret_value()),
        })
    except DuplicateKey as exc:
        raise _conflict("A user with this username already exists") from exc
    return _user_view(row)


def update_user(store: Store, principal: Principal, user_id: str, patch: UserPatch) -> dict[str, Any]:
    _require(principal, "users:write")
    current = _lookup(store, "users", user_id, principal, "User")
    changes = patch.model_dump(exclude_unset=True)
    password = changes.pop("password", None)
    if isinstance(password, SecretStr):
        changes["password_hash"] = hash_password(password.get_secret_value())
    if current["id"] == principal.user_id and "roles" in changes and "platform_admin" not in changes["roles"]:
        raise AppError(409, "SELF_LOCKOUT", "You cannot remove your own platform_admin role")
    row = store.update("users", current["id"], changes, principal.tenant_id) if changes else current
    return _user_view(row or current)


def delete_user(store: Store, principal: Principal, user_id: str) -> None:
    _require(principal, "users:delete")
    current = _lookup(store, "users", user_id, principal, "User")
    if current["id"] == principal.user_id:
        raise AppError(409, "SELF_DELETE_FORBIDDEN", "You cannot delete your own account")
    store.delete("users", current["id"], principal.tenant_id)
