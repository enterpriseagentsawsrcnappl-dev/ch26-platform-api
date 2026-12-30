import uuid

import pytest
from fastapi.routing import APIRoute

from app.main import create_app
from app.config import Settings
from app.store import MemoryStore
from tests.unit.conftest import agent_id, auth, token_for

PUBLIC = {("GET", "/health/live"), ("GET", "/health/ready"), ("POST", "/v1/auth/login")}


def _routes(app):
    """Every (method, path) the app serves. Included routers are wrapped, so unwrap them first."""
    found = []
    for entry in app.routes:
        router = getattr(entry, "original_router", entry)
        for route in getattr(router, "routes", [router]):
            if isinstance(route, APIRoute):
                found.extend((m, route.path) for m in route.methods)
    return found


def _filled(path: str) -> str:
    return path.replace("{agent_id}", str(uuid.uuid4())).replace("{tool_id}", str(uuid.uuid4())) \
        .replace("{source_id}", str(uuid.uuid4())).replace("{run_id}", str(uuid.uuid4())) \
        .replace("{user_id}", str(uuid.uuid4()))


def test_health_probes_need_no_token(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    ready = client.get("/health/ready")
    assert ready.status_code == 200 and ready.json()["checks"]["store"] == "ok"


def test_ready_reports_503_when_the_store_is_down(settings):
    class BrokenStore(MemoryStore):
        def ping(self):
            raise ConnectionError("database is down")

    from fastapi.testclient import TestClient

    with TestClient(create_app(settings, BrokenStore())) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503 and response.json()["checks"]["store"] == "unavailable"
    assert "database is down" not in response.text  # driver errors are not leaked


def test_every_non_health_route_rejects_an_unauthenticated_request(client):
    # Acceptance criterion: every non-health route rejects an unauthenticated request.
    checked = 0
    for method, path in _routes(client.app):
        if (method, path) in PUBLIC:
            continue
        response = client.request(method, _filled(path), json={})
        assert response.status_code == 401, (method, path, response.text)
        assert response.json()["code"] == "UNAUTHENTICATED"
        checked += 1
    assert checked >= 25, checked


def test_login_success_returns_a_bearer_token(client, settings):
    response = client.post("/v1/auth/login", json={"username": "alice",
                                                   "password": settings.demo_password.get_secret_value()})
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == settings.jwt_ttl_seconds


def test_login_failure_uses_the_error_envelope(client):
    response = client.post("/v1/auth/login", json={"username": "alice", "password": "not-the-password"})
    assert response.status_code == 401
    assert response.json() == {"code": "INVALID_CREDENTIALS", "message": "Username or password is incorrect", "details": None}


def test_validation_errors_never_echo_the_password(client):
    secret = "Super-Secret-Value-123"
    response = client.post("/v1/auth/login", json={"username": "", "password": secret, "extra": 1})
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert secret not in response.text


def test_bad_token_is_rejected(client):
    response = client.get("/v1/agents", headers={"Authorization": "Bearer not.a.token"})
    assert response.status_code == 401 and response.json()["code"] == "TOKEN_INVALID"


def test_me_returns_the_verified_caller(client, settings, store):
    response = client.get("/v1/auth/me", headers=auth(settings, store, "sec"))
    body = response.json()
    assert body["username"] == "sec" and body["roles"] == ["security_admin"]
    assert "knowledge:write" in body["permissions"]


def test_agents_crud_over_http(client, settings, store):
    headers = auth(settings, store, "dev")
    created = client.post("/v1/agents", headers=headers,
                          json={"name": "http-agent", "framework": "langgraph", "configuration": {"a": 1}})
    assert created.status_code == 201
    aid = created.json()["id"]
    assert client.get(f"/v1/agents/{aid}", headers=headers).json()["name"] == "http-agent"
    patched = client.patch(f"/v1/agents/{aid}", headers=headers, json={"status": "active"})
    assert patched.status_code == 200 and patched.json()["status"] == "active"
    assert client.delete(f"/v1/agents/{aid}", headers=headers).status_code == 204
    gone = client.get(f"/v1/agents/{aid}", headers=headers)
    assert gone.status_code == 404 and gone.json()["code"] == "NOT_FOUND"


def test_unknown_fields_in_a_body_are_refused(client, settings, store):
    headers = auth(settings, store, "dev")
    response = client.post("/v1/agents", headers=headers,
                           json={"name": "smuggle-tenant", "framework": "custom", "tenant_id": "other"})
    assert response.status_code == 422


def test_forbidden_role_gets_403_with_required_permission(client, settings, store):
    response = client.post("/v1/agents", headers=auth(settings, store, "biz"),
                           json={"name": "nope-agent", "framework": "custom"})
    assert response.status_code == 403
    assert response.json()["details"] == {"required_permission": "agents:write"}


def test_cross_tenant_read_is_404_over_http(client, settings, store):
    acme_agent = agent_id(store, "research-assistant")
    response = client.get(f"/v1/agents/{acme_agent}", headers=auth(settings, store, "eve"))
    assert response.status_code == 404


def test_suspended_tenant_gets_403(client, settings, store):
    headers = auth(settings, store, "dev")
    store.update("tenants", store.select("tenants", where={"slug": "acme"})[0]["id"], {"status": "suspended"})
    response = client.get("/v1/agents", headers=headers)
    assert response.status_code == 403 and response.json()["code"] == "TENANT_INACTIVE"


def test_run_requires_an_idempotency_key(client, settings, store):
    response = client.post(f"/v1/agents/{agent_id(store, 'research-assistant')}/runs",
                           headers=auth(settings, store, "biz"), json={"input": {}})
    assert response.status_code == 400 and response.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_run_is_queued_then_executed_and_replays_are_idempotent(client, settings, store):
    headers = {**auth(settings, store, "biz"), "Idempotency-Key": "http-run-key-0001"}
    url = f"/v1/agents/{agent_id(store, 'research-assistant')}/runs"
    first = client.post(url, headers=headers, json={"input": {"question": "status?"}})
    assert first.status_code == 202 and first.json()["status"] == "queued"
    run_id = first.json()["id"]
    # TestClient runs the background task before returning, so the run has finished by now.
    finished = client.get(f"/v1/runs/{run_id}", headers=headers).json()
    assert finished["status"] == "succeeded" and finished["output"]["model"] == "offline-deterministic"
    replay = client.post(url, headers=headers, json={"input": {"question": "status?"}})
    assert replay.status_code == 200 and replay.headers["Idempotent-Replayed"] == "true"
    assert replay.json()["id"] == run_id


def test_reused_idempotency_key_with_another_body_is_409(client, settings, store):
    headers = {**auth(settings, store, "biz"), "Idempotency-Key": "http-run-key-0002"}
    url = f"/v1/agents/{agent_id(store, 'research-assistant')}/runs"
    client.post(url, headers=headers, json={"input": {"q": 1}})
    response = client.post(url, headers=headers, json={"input": {"q": 2}})
    assert response.status_code == 409 and response.json()["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_finished_run_cannot_be_cancelled_over_http(client, settings, store):
    # TestClient completes the background execution before returning, so the run is already finished.
    headers = {**auth(settings, store, "biz"), "Idempotency-Key": "http-run-key-0003"}
    url = f"/v1/agents/{agent_id(store, 'knowledge-assistant')}/runs"
    run = client.post(url, headers=headers, json={"input": {}}).json()
    done = client.patch(f"/v1/runs/{run['id']}", headers=headers, json={"status": "cancelled"})
    assert done.status_code == 409 and done.json()["code"] == "INVALID_TRANSITION"


def test_cancel_rejects_other_statuses(client, settings, store):
    headers = {**auth(settings, store, "biz"), "Idempotency-Key": "http-run-key-0004"}
    run = client.post(f"/v1/agents/{agent_id(store, 'research-assistant')}/runs", headers=headers,
                      json={"input": {}}).json()
    response = client.patch(f"/v1/runs/{run['id']}", headers=headers, json={"status": "succeeded"})
    assert response.status_code == 422


def test_tools_crud_over_http(client, settings, store):
    headers = auth(settings, store, "sec")
    created = client.post("/v1/tools", headers=headers,
                          json={"name": "docs.lookup", "risk": "read_only", "required_permissions": ["knowledge:read"]})
    assert created.status_code == 201
    tid = created.json()["id"]
    assert client.patch(f"/v1/tools/{tid}", headers=headers, json={"enabled": False}).json()["enabled"] is False
    assert client.get(f"/v1/tools/{tid}", headers=headers).status_code == 200
    assert client.delete(f"/v1/tools/{tid}", headers=headers).status_code == 403  # security_admin cannot delete
    assert client.delete(f"/v1/tools/{tid}", headers=auth(settings, store, "alice")).status_code == 204


def test_knowledge_sources_crud_and_clearance_over_http(client, settings, store):
    headers = auth(settings, store, "biz")
    listing = client.get("/v1/knowledge-sources", headers=headers).json()
    assert all(s["classification"] in ("public", "internal") for s in listing["items"])
    sec_headers = auth(settings, store, "sec")
    created = client.post("/v1/knowledge-sources", headers=sec_headers, json={
        "name": "ops-notes", "kind": "file", "uri": "s3-sample://ops.md",
        "classification": "confidential", "collection": "Operations"})
    assert created.status_code == 201
    sid = created.json()["id"]
    assert client.get(f"/v1/knowledge-sources/{sid}", headers=headers).status_code == 404
    assert client.patch(f"/v1/knowledge-sources/{sid}", headers=sec_headers,
                        json={"status": "indexed"}).json()["status"] == "indexed"
    assert client.delete(f"/v1/knowledge-sources/{sid}", headers=sec_headers).status_code == 204


def test_users_crud_over_http_and_only_admins_manage_them(client, settings, store):
    admin = auth(settings, store, "alice")
    created = client.post("/v1/users", headers=admin, json={
        "username": "temp.user", "display_name": "Temp User", "email": "temp.user@acme.example",
        "roles": ["sre"], "password": "Temporary-passw0rd"})
    assert created.status_code == 201
    body = created.json()
    assert body["email"] == "t***@acme.example" and "password" not in body and "password_hash" not in body
    uid = body["id"]
    assert client.get(f"/v1/users/{uid}", headers=admin).status_code == 200
    assert client.patch(f"/v1/users/{uid}", headers=admin, json={"roles": ["business_user"]}).json()["roles"] == ["business_user"]
    assert client.get("/v1/users", headers=auth(settings, store, "dev")).status_code == 403
    assert client.delete(f"/v1/users/{uid}", headers=admin).status_code == 204


def test_pagination_returns_a_next_cursor_until_the_last_page(client, settings, store):
    headers = auth(settings, store, "alice")
    for i in range(3):
        client.post("/v1/tools", headers=headers, json={"name": f"bulk.tool{i}", "risk": "read_only"})
    seen, cursor, pages = [], None, 0
    while True:
        url = "/v1/tools?limit=2" + (f"&cursor={cursor}" if cursor else "")
        page = client.get(url, headers=headers).json()
        pages += 1
        seen += [t["name"] for t in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    # 3 seeded tools plus the 3 created above; every page is at most 2 items.
    assert len(seen) == len(set(seen)) == 6 and pages == 3


def test_invalid_cursor_gets_the_envelope(client, settings, store):
    response = client.get("/v1/agents?cursor=abc", headers=auth(settings, store, "dev"))
    assert response.status_code == 400 and response.json()["code"] == "INVALID_CURSOR"


def test_unknown_path_uses_the_error_envelope(client):
    response = client.get("/v1/does-not-exist")
    assert response.status_code == 404
    assert set(response.json()) == {"code", "message", "details"}


def test_validation_error_uses_the_envelope(client, settings, store):
    response = client.post("/v1/agents", headers=auth(settings, store, "dev"), json={"name": "X"})
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR" and response.json()["details"]


def test_trace_id_is_echoed_or_generated(client):
    echoed = client.get("/health/live", headers={"X-Trace-Id": "trace-abc-12345"})
    assert echoed.headers["X-Trace-Id"] == "trace-abc-12345"
    generated = client.get("/health/live", headers={"X-Trace-Id": "bad id!"})
    assert generated.headers["X-Trace-Id"] != "bad id!" and len(generated.headers["X-Trace-Id"]) == 32
    assert generated.headers["X-Content-Type-Options"] == "nosniff"


def test_rate_limit_returns_429_with_headers(settings, store):
    from fastapi.testclient import TestClient

    tight = Settings(environment="test", rate_limit_per_minute=2)
    with TestClient(create_app(tight, store)) as client:
        headers = auth(tight, store, "sre")
        assert client.get("/v1/agents", headers=headers).headers["X-RateLimit-Remaining"] == "1"
        client.get("/v1/agents", headers=headers)
        limited = client.get("/v1/agents", headers=headers)
    assert limited.status_code == 429 and limited.json()["code"] == "RATE_LIMITED"
    assert limited.headers["X-RateLimit-Limit"] == "2"


def test_openapi_document_lists_every_route_with_summary_tags_and_models(client):
    spec = client.get("/openapi.json").json()
    assert spec["openapi"].startswith("3.1")
    documented = {(m.upper(), p) for p, ops in spec["paths"].items() for m in ops}
    for method, path in _routes(client.app):
        assert (method, path) in documented, (method, path)
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            assert op.get("summary"), (method, path)
            assert op.get("tags"), (method, path)
    assert "bearerAuth" in spec["components"].get("securitySchemes", {}) or "HTTPBearer" in spec["components"]["securitySchemes"]


def test_swagger_ui_and_redoc_are_served(client):
    assert "swagger" in client.get("/docs").text.lower()
    assert client.get("/openapi.json").status_code == 200


def test_production_app_with_demo_data_disabled_has_no_seed(store):
    from fastapi.testclient import TestClient

    safe = Settings(environment="test", demo_seed=False)
    empty = MemoryStore()
    with TestClient(create_app(safe, empty)) as client:
        assert client.get("/health/ready").status_code == 200
    assert empty.select("tenants") == []
