import pytest
from fastapi.testclient import TestClient

from app import tools
from app.config import Settings
from app.main import create_app
from app.security import issue_token
from app.seed import seed_demo
from app.store import MemoryStore


@pytest.fixture
def settings() -> Settings:
    return Settings(environment="test", rate_limit_per_minute=10_000)


@pytest.fixture
def store(settings: Settings) -> MemoryStore:
    memory = MemoryStore()
    seed_demo(memory, settings)
    return memory


@pytest.fixture
def client(settings: Settings, store: MemoryStore):
    with TestClient(create_app(settings, store)) as test_client:
        yield test_client


def user_id(store: MemoryStore, username: str) -> str:
    return store.select("users", where={"username": username}, limit=1)[0]["id"]


def tenant_id(store: MemoryStore, slug: str) -> str:
    return store.select("tenants", where={"slug": slug}, limit=1)[0]["id"]


def token_for(settings: Settings, store: MemoryStore, username: str) -> str:
    """Issue a token directly (no password hashing), as the login route would for this user."""
    user = store.select("users", where={"username": username}, limit=1)[0]
    token, _ = issue_token(settings, user_id=str(user["id"]), tenant_id=str(user["tenant_id"]))
    return token


def principal_for(settings: Settings, store: MemoryStore, username: str):
    return tools.resolve_principal(settings, store, token_for(settings, store, username))


def agent_id(store: MemoryStore, name: str, slug: str = "acme") -> str:
    tid = tenant_id(store, slug)
    return store.select("agents", tenant_id=tid, where={"name": name}, limit=1)[0]["id"]


def auth(settings: Settings, store: MemoryStore, username: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token_for(settings, store, username)}"}
