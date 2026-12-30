"""Synthetic demo data for local runs and tests. Refused in production.

Every name, email and URI here is fake: the company names are invented, emails use the reserved
`.example` domain, and URLs use example.com. Demo passwords come from PLATFORM_DEMO_PASSWORD and
are a documented local credential only.

Demo accounts (password from PLATFORM_DEMO_PASSWORD):
  alice  platform_admin     acme
  dev    agent_developer    acme
  sec    security_admin     acme
  biz    business_user      acme
  sre    sre                acme
  eve    business_user      globex   (cross-tenant isolation checks)
"""

from __future__ import annotations

from app.config import Settings
from app.security import hash_password
from app.store import Store


class DemoSeedRefused(RuntimeError):
    """Raised instead of seeding when the environment is production."""


TENANTS = [("acme", "Acme Corp"), ("globex", "Globex Corp")]
USERS = [
    ("alice", "Alice Admin", "acme", ["platform_admin"], "alice@acme.example"),
    ("dev", "Dana Developer", "acme", ["agent_developer"], "dana@acme.example"),
    ("sec", "Sam Security", "acme", ["security_admin"], "sam@acme.example"),
    ("biz", "Bea Business", "acme", ["business_user"], "bea@acme.example"),
    ("sre", "Sid SRE", "acme", ["sre"], "sid@acme.example"),
    ("eve", "Eve Globex", "globex", ["business_user"], "eve@globex.example"),
]
AGENTS = [
    # name, description, framework, status, tenant
    ("research-assistant", "Answers multi-part research questions with citations.", "langgraph", "active", "acme"),
    ("service-desk-triage", "Triages service-desk requests. Not yet approved.", "langgraph", "draft", "acme"),
    ("knowledge-assistant", "Answers employee questions from approved knowledge.", "strands", "active", "acme"),
    ("globex-helpdesk", "Globex sample agent for isolation checks.", "custom", "active", "globex"),
]
TOOLS = [
    # name, risk, required permissions, enabled, timeout_ms
    ("knowledge.search", "read_only", ["knowledge:read"], True, 5000),
    ("ticket.create", "side_effect", ["runs:write"], True, 8000),
    ("payment.refund", "high_impact", ["runs:write"], False, 10000),
]
SOURCES = [
    # name, kind, uri, classification, collection
    ("Employee Handbook", "file", "s3-sample://handbook/employee-handbook.md", "internal", "Employee Handbook"),
    ("Public Product FAQ", "url", "https://example.com/faq", "public", "Product"),
    ("Security Standards", "file", "s3-sample://security/security-policy.md", "restricted", "Security"),
]


def seed_demo(store: Store, settings: Settings) -> bool:
    """Insert the demo tenants, users, agents, tools and sources once. Returns False if already present."""
    if settings.environment == "production":
        raise DemoSeedRefused("demo seed data is refused in production")
    if store.select("tenants", where={"slug": "acme"}, limit=1):
        return False

    tenant_ids: dict[str, str] = {}
    for slug, name in TENANTS:
        tenant_ids[slug] = str(store.insert("tenants", {"slug": slug, "name": name, "status": "active"})["id"])

    password_hash = hash_password(settings.demo_password.get_secret_value())
    for username, display, tenant, roles, email in USERS:
        store.insert("users", {
            "tenant_id": tenant_ids[tenant], "username": username, "display_name": display,
            "email": email, "roles": roles, "password_hash": password_hash,
        })

    acme = tenant_ids["acme"]
    for name, description, framework, status, tenant in AGENTS:
        store.insert("agents", {
            "tenant_id": tenant_ids[tenant], "name": name, "description": description,
            "framework": framework, "status": status, "version": 1,
            "configuration": {"template": framework, "max_tokens_per_run": 20000},
        })
    for name, risk, perms, enabled, timeout in TOOLS:
        store.insert("tools", {
            "tenant_id": acme, "name": name, "version": "1.0.0", "description": f"Demo tool {name}.",
            "risk": risk, "enabled": enabled, "required_permissions": perms, "timeout_ms": timeout,
        })
    for name, kind, uri, classification, collection in SOURCES:
        store.insert("knowledge_sources", {
            "tenant_id": acme, "name": name, "kind": kind, "uri": uri, "classification": classification,
            "collection": collection, "embedding_model": "unset", "status": "pending",
        })
    return True
