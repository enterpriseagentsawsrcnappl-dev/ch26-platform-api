"""HTTP control-plane API. Swagger UI at /docs, OpenAPI 3.1 at /openapi.json.

Every route except /health/* and POST /v1/auth/login needs a bearer token (deny by default). Each
protected route also checks a named permission and is rate limited per tenant.
"""

import logging
import re
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import agent as agent_runner
from app import tools
from app.config import Settings, get_settings
from app.errors import AppError, error_body
from app.schemas import (
    AgentIn,
    AgentOut,
    AgentPage,
    AgentPatch,
    ErrorOut,
    HealthOut,
    KnowledgeSourceIn,
    KnowledgeSourceOut,
    KnowledgeSourcePage,
    KnowledgeSourcePatch,
    LoginIn,
    MeOut,
    ReadyOut,
    RunIn,
    RunOut,
    RunPage,
    RunPatch,
    TokenOut,
    ToolIn,
    ToolOut,
    ToolPage,
    ToolPatch,
    UserIn,
    UserOut,
    UserPage,
    UserPatch,
)
from app.security import Principal, RateLimiter
from app.seed import seed_demo
from app.store import Store, build_store

log = logging.getLogger("platform.api")
_TRACE_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")

DESCRIPTION = """
Control plane for agents, tools, knowledge sources, runs and users.

**Authentication.** `POST /v1/auth/login` returns a bearer token. Send `Authorization: Bearer <token>` on every
other `/v1` call. Tenant scope comes only from the verified token, never from a request body.

**Authorization.** Role permissions gate each route (deny by default). Knowledge sources above the caller's
clearance return 404.

**Errors.** Every error is `{code, message, details}`.

**Idempotency.** `POST /v1/agents/{agent_id}/runs` requires an `Idempotency-Key` header. A replay with the same
key and body returns the original run (200). The same key with a different body returns 409.

**Pagination.** List endpoints return `{items, next_cursor}`. Pass `cursor` back unchanged.

**Tracing.** Each response carries `X-Trace-Id`. Send your own `X-Trace-Id` to correlate calls.
"""

TAGS = [
    {"name": "Health", "description": "Liveness and readiness probes."},
    {"name": "Identity", "description": "Login and the current principal."},
    {"name": "Agents", "description": "Agent catalogue: draft, active and disabled agents."},
    {"name": "Runs", "description": "Queued runs: create with an idempotency key, read, cancel, delete."},
    {"name": "Tools", "description": "Registered tools, their risk level and enablement."},
    {"name": "Knowledge sources", "description": "Knowledge sources filtered by data classification."},
    {"name": "Users", "description": "Platform users and their roles. Emails are masked on read."},
]

_AUTH_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorOut, "description": "No or invalid bearer token."},
    403: {"model": ErrorOut, "description": "Role lacks the permission, or the tenant is inactive."},
    429: {"model": ErrorOut, "description": "Tenant rate limit exceeded."},
}
_bearer = HTTPBearer(auto_error=False, description="Bearer token from POST /v1/auth/login")


# ---- dependencies -------------------------------------------------------------------------
def get_store(request: Request) -> Store:
    return request.app.state.store


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def current_principal(request: Request,
                      credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if credentials is None:
        raise AppError(401, "UNAUTHENTICATED", "A bearer token is required")
    return tools.resolve_principal(request.app.state.settings, request.app.state.store, credentials.credentials)


def rate_limited(request: Request, response: Response, principal: Principal = Depends(current_principal)) -> Principal:
    limit = request.app.state.settings.rate_limit_per_minute
    allowed, remaining = request.app.state.limiter.hit(f"tenant:{principal.tenant_id}", limit)
    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    if not allowed:
        raise AppError(429, "RATE_LIMITED", "Tenant request rate limit exceeded", {"limit_per_minute": limit},
                       headers={"X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": "0", "Retry-After": "60"})
    return principal


def require(permission: str):  # noqa: ANN201 - FastAPI dependency factory
    def dependency(principal: Principal = Depends(rate_limited)) -> Principal:
        if not principal.has(permission):
            raise AppError(403, "FORBIDDEN", "Your role does not allow this action",
                           {"required_permission": permission})
        return principal

    return dependency


def idempotency_key(value: str | None = Header(default=None, alias="Idempotency-Key",
                                              description="Unique per logical request, 8-128 characters.")) -> str:
    if not value or not 8 <= len(value) <= 128:
        raise AppError(400, "IDEMPOTENCY_KEY_REQUIRED", "The Idempotency-Key header is required (8-128 characters)")
    return value


def _protected(prefix: str, tag: str) -> APIRouter:
    return APIRouter(prefix=prefix, tags=[tag], responses=_AUTH_RESPONSES)


health_router = APIRouter(tags=["Health"])
auth_router = APIRouter(prefix="/v1/auth", tags=["Identity"])
agents_router = _protected("/v1/agents", "Agents")
runs_router = _protected("/v1/runs", "Runs")
tools_router = _protected("/v1/tools", "Tools")
sources_router = _protected("/v1/knowledge-sources", "Knowledge sources")
users_router = _protected("/v1/users", "Users")


# ---- health and identity ----------------------------------------------------------------------
@health_router.get("/health/live", response_model=HealthOut, summary="Liveness probe")
def live() -> HealthOut:
    return HealthOut(status="ok")


@health_router.get("/health/ready", response_model=ReadyOut, summary="Readiness probe",
                   responses={503: {"model": ReadyOut, "description": "The store is unreachable."}})
def ready(response: Response, store: Store = Depends(get_store),
          settings: Settings = Depends(get_settings_dep)) -> ReadyOut:
    try:
        ok = store.ping()
    except Exception:  # noqa: BLE001 - report the failure, do not leak the driver error
        ok = False
    if not ok:
        response.status_code = 503
    return ReadyOut(status="ok" if ok else "degraded",
                    checks={"store": "ok" if ok else "unavailable", "environment": settings.environment})


@auth_router.post("/login", response_model=TokenOut, summary="Exchange a username and password for a bearer token",
                  responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def login(body: LoginIn, settings: Settings = Depends(get_settings_dep), store: Store = Depends(get_store)) -> dict:
    return tools.login(settings, store, body.username, body.password.get_secret_value())


@auth_router.get("/me", response_model=MeOut, summary="Return the verified caller",
                 dependencies=[Depends(rate_limited)], responses=_AUTH_RESPONSES)
def me(principal: Principal = Depends(current_principal)) -> dict:
    return tools.me(principal)


# ---- agents -------------------------------------------------------------------------------------
@agents_router.get("", response_model=AgentPage, summary="List agents in the caller's tenant")
def list_agents(limit: int = Query(20, ge=1, le=tools.PAGE_MAX), cursor: str | None = Query(None, max_length=12),
                status: str | None = Query(None, pattern="^(draft|active|disabled)$"),
                principal: Principal = Depends(require("agents:read")), store: Store = Depends(get_store)) -> dict:
    return tools.list_agents(store, principal, limit=limit, cursor=cursor, status=status)


@agents_router.post("", response_model=AgentOut, status_code=201, summary="Create an agent",
                    responses={409: {"model": ErrorOut}})
def create_agent(body: AgentIn, principal: Principal = Depends(require("agents:write")),
                 store: Store = Depends(get_store)) -> dict:
    return tools.create_agent(store, principal, body)


@agents_router.get("/{agent_id}", response_model=AgentOut, summary="Get one agent",
                   responses={404: {"model": ErrorOut}})
def get_agent(agent_id: UUID, principal: Principal = Depends(require("agents:read")),
              store: Store = Depends(get_store)) -> dict:
    return tools.get_agent(store, principal, str(agent_id))


@agents_router.patch("/{agent_id}", response_model=AgentOut, summary="Update an agent",
                     responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def update_agent(agent_id: UUID, body: AgentPatch, principal: Principal = Depends(require("agents:write")),
                 store: Store = Depends(get_store)) -> dict:
    return tools.update_agent(store, principal, str(agent_id), body)


@agents_router.delete("/{agent_id}", status_code=204, summary="Delete an agent with no runs",
                      responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def delete_agent(agent_id: UUID, principal: Principal = Depends(require("agents:delete")),
                 store: Store = Depends(get_store)) -> Response:
    tools.delete_agent(store, principal, str(agent_id))
    return Response(status_code=204)


@agents_router.post("/{agent_id}/runs", response_model=RunOut, status_code=202,
                    summary="Queue a run for an active agent (idempotent)",
                    responses={200: {"model": RunOut, "description": "Replay of an earlier request."},
                               409: {"model": ErrorOut}})
def create_run(agent_id: UUID, body: RunIn, background: BackgroundTasks, response: Response,
               principal: Principal = Depends(require("runs:write")), key: str = Depends(idempotency_key),
               store: Store = Depends(get_store)) -> dict:
    run, created = tools.create_run(store, principal, str(agent_id), body, key)
    if created:
        background.add_task(agent_runner.execute_run, store, run["id"], principal.tenant_id)
    else:
        response.status_code = 200
        response.headers["Idempotent-Replayed"] = "true"
    return run


# ---- tools --------------------------------------------------------------------------------------
@tools_router.get("", response_model=ToolPage, summary="List registered tools")
def list_tools(limit: int = Query(50, ge=1, le=tools.PAGE_MAX), cursor: str | None = Query(None, max_length=12),
               principal: Principal = Depends(require("tools:read")), store: Store = Depends(get_store)) -> dict:
    return tools.list_tools(store, principal, limit=limit, cursor=cursor)


@tools_router.post("", response_model=ToolOut, status_code=201, summary="Register a tool",
                   responses={409: {"model": ErrorOut}})
def create_tool(body: ToolIn, principal: Principal = Depends(require("tools:write")),
                store: Store = Depends(get_store)) -> dict:
    return tools.create_tool(store, principal, body)


@tools_router.get("/{tool_id}", response_model=ToolOut, summary="Get one tool", responses={404: {"model": ErrorOut}})
def get_tool(tool_id: UUID, principal: Principal = Depends(require("tools:read")),
             store: Store = Depends(get_store)) -> dict:
    return tools.get_tool(store, principal, str(tool_id))


@tools_router.patch("/{tool_id}", response_model=ToolOut, summary="Update a tool",
                    responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def update_tool(tool_id: UUID, body: ToolPatch, principal: Principal = Depends(require("tools:write")),
                store: Store = Depends(get_store)) -> dict:
    return tools.update_tool(store, principal, str(tool_id), body)


@tools_router.delete("/{tool_id}", status_code=204, summary="Remove a tool from the registry",
                     responses={404: {"model": ErrorOut}})
def delete_tool(tool_id: UUID, principal: Principal = Depends(require("tools:delete")),
                store: Store = Depends(get_store)) -> Response:
    tools.delete_tool(store, principal, str(tool_id))
    return Response(status_code=204)


# ---- knowledge sources -------------------------------------------------------------------------
@sources_router.get("", response_model=KnowledgeSourcePage, summary="List knowledge sources at or below your clearance")
def list_sources(limit: int = Query(20, ge=1, le=tools.PAGE_MAX), cursor: str | None = Query(None, max_length=12),
                 principal: Principal = Depends(require("knowledge:read")), store: Store = Depends(get_store)) -> dict:
    return tools.list_sources(store, principal, limit=limit, cursor=cursor)


@sources_router.post("", response_model=KnowledgeSourceOut, status_code=201,
                     summary="Register a knowledge source", responses={403: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def create_source(body: KnowledgeSourceIn, principal: Principal = Depends(require("knowledge:write")),
                  store: Store = Depends(get_store)) -> dict:
    return tools.create_source(store, principal, body)


@sources_router.get("/{source_id}", response_model=KnowledgeSourceOut, summary="Get one knowledge source",
                    responses={404: {"model": ErrorOut}})
def get_source(source_id: UUID, principal: Principal = Depends(require("knowledge:read")),
               store: Store = Depends(get_store)) -> dict:
    return tools.get_source(store, principal, str(source_id))


@sources_router.patch("/{source_id}", response_model=KnowledgeSourceOut, summary="Update a knowledge source",
                      responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def update_source(source_id: UUID, body: KnowledgeSourcePatch,
                  principal: Principal = Depends(require("knowledge:write")), store: Store = Depends(get_store)) -> dict:
    return tools.update_source(store, principal, str(source_id), body)


@sources_router.delete("/{source_id}", status_code=204, summary="Delete a knowledge source",
                       responses={404: {"model": ErrorOut}})
def delete_source(source_id: UUID, principal: Principal = Depends(require("knowledge:write")),
                  store: Store = Depends(get_store)) -> Response:
    tools.delete_source(store, principal, str(source_id))
    return Response(status_code=204)


# ---- runs ----------------------------------------------------------------------------------------
@runs_router.get("", response_model=RunPage, summary="List runs in the caller's tenant")
def list_runs(limit: int = Query(20, ge=1, le=tools.PAGE_MAX), cursor: str | None = Query(None, max_length=12),
              agent_id: str | None = Query(None, max_length=36),
              status: str | None = Query(None, pattern="^(queued|running|succeeded|failed|cancelled)$"),
              principal: Principal = Depends(require("runs:read")), store: Store = Depends(get_store)) -> dict:
    return tools.list_runs(store, principal, limit=limit, cursor=cursor, agent_id=agent_id, status=status)


@runs_router.get("/{run_id}", response_model=RunOut, summary="Get one run", responses={404: {"model": ErrorOut}})
def get_run(run_id: UUID, principal: Principal = Depends(require("runs:read")), store: Store = Depends(get_store)) -> dict:
    return tools.get_run(store, principal, str(run_id))


@runs_router.patch("/{run_id}", response_model=RunOut, summary="Cancel a run",
                   responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def cancel_run(run_id: UUID, body: RunPatch, principal: Principal = Depends(require("runs:write")),
               store: Store = Depends(get_store)) -> dict:
    return tools.cancel_run(store, principal, str(run_id), body)


@runs_router.delete("/{run_id}", status_code=204, summary="Delete a finished run",
                    responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def delete_run(run_id: UUID, principal: Principal = Depends(require("runs:delete")),
               store: Store = Depends(get_store)) -> Response:
    tools.delete_run(store, principal, str(run_id))
    return Response(status_code=204)


# ---- users -----------------------------------------------------------------------------------------
@users_router.get("", response_model=UserPage, summary="List users in the caller's tenant")
def list_users(limit: int = Query(20, ge=1, le=tools.PAGE_MAX), cursor: str | None = Query(None, max_length=12),
               principal: Principal = Depends(require("users:read")), store: Store = Depends(get_store)) -> dict:
    return tools.list_users(store, principal, limit=limit, cursor=cursor)


@users_router.post("", response_model=UserOut, status_code=201, summary="Create a user",
                   responses={409: {"model": ErrorOut}})
def create_user(body: UserIn, principal: Principal = Depends(require("users:write")),
                store: Store = Depends(get_store)) -> dict:
    return tools.create_user(store, principal, body)


@users_router.get("/{user_id}", response_model=UserOut, summary="Get one user", responses={404: {"model": ErrorOut}})
def get_user(user_id: UUID, principal: Principal = Depends(require("users:read")),
             store: Store = Depends(get_store)) -> dict:
    return tools.get_user(store, principal, str(user_id))


@users_router.patch("/{user_id}", response_model=UserOut, summary="Update a user",
                    responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def update_user(user_id: UUID, body: UserPatch, principal: Principal = Depends(require("users:write")),
                store: Store = Depends(get_store)) -> dict:
    return tools.update_user(store, principal, str(user_id), body)


@users_router.delete("/{user_id}", status_code=204, summary="Delete a user (not yourself)",
                     responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def delete_user(user_id: UUID, principal: Principal = Depends(require("users:delete")),
                store: Store = Depends(get_store)) -> Response:
    tools.delete_user(store, principal, str(user_id))
    return Response(status_code=204)


# ---- application factory ----------------------------------------------------------------------------
def _install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, str(exc), exc.details),
                            headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Only location and message are returned. The input is never echoed, so a password cannot leak.
        details = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content=error_body("VALIDATION_ERROR", "Request validation failed", details))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        codes = {400: "BAD_REQUEST", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}
        return JSONResponse(status_code=exc.status_code,
                            content=error_body(codes.get(exc.status_code, "HTTP_ERROR"), str(exc.detail)))


def create_app(settings: Settings | None = None, store: Store | None = None) -> FastAPI:
    settings = settings or get_settings()
    store = store if store is not None else build_store(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # type: ignore[no-untyped-def]
        if app.state.settings.demo_seed:
            seed_demo(app.state.store, app.state.settings)  # refuses production itself
        yield

    app = FastAPI(
        title="Agentic AI Platform Control-Plane API (ch26)",
        version=settings.app_version,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.store = store
    app.state.limiter = RateLimiter()

    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    if origins:
        from fastapi.middleware.cors import CORSMiddleware

        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def trace_and_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        incoming = request.headers.get("x-trace-id", "")
        trace_id = incoming if _TRACE_ID.fullmatch(incoming) else uuid.uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        response.headers.setdefault("X-Trace-Id", trace_id)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.url.path.startswith("/v1/"):
            response.headers.setdefault("Cache-Control", "no-store")
        # Access log: method, path, status, timing and trace id. No tokens, usernames or bodies.
        log.info("request method=%s path=%s status=%s duration_ms=%.1f trace_id=%s", request.method,
                 request.url.path, response.status_code, (time.perf_counter() - started) * 1000, trace_id)
        return response

    _install_error_handlers(app)
    for router in (health_router, auth_router, agents_router, runs_router, tools_router, sources_router,
                   users_router):
        app.include_router(router)
    return app


app = create_app()
