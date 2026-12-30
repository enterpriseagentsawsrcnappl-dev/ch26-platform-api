import pytest
from pydantic import ValidationError

from app import tools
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
from app.store import MemoryStore
from tests.unit.conftest import agent_id, principal_for, tenant_id, user_id

DEV_PASSWORD = "Strong-passw0rd-dev"


def _agent_in(name="unit-agent", **kw):
    return AgentIn(name=name, framework="custom", **kw)


def _acme_dev(settings, store):
    return principal_for(settings, store, "dev")


def test_agent_crud_and_version_bumps_when_configuration_changes(settings, store):
    dev = _acme_dev(settings, store)
    created = tools.create_agent(store, dev, _agent_in())
    assert created["version"] == 1 and created["status"] == "draft"
    same = tools.update_agent(store, dev, created["id"], AgentPatch(configuration={}))
    assert same["version"] == 1  # unchanged configuration: no new version
    bumped = tools.update_agent(store, dev, created["id"], AgentPatch(configuration={"k": 1}))
    assert bumped["version"] == 2
    tools.delete_agent(store, dev, created["id"])
    with pytest.raises(AppError) as err:
        tools.get_agent(store, dev, created["id"])
    assert err.value.status_code == 404


def test_agent_name_conflict_is_reported_as_409(settings, store):
    dev = _acme_dev(settings, store)
    with pytest.raises(AppError) as err:
        tools.create_agent(store, dev, _agent_in(name="research-assistant"))
    assert err.value.status_code == 409 and err.value.code == "CONFLICT"


def test_rename_to_existing_name_is_409(settings, store):
    dev = _acme_dev(settings, store)
    created = tools.create_agent(store, dev, _agent_in())
    with pytest.raises(AppError) as err:
        tools.update_agent(store, dev, created["id"], AgentPatch(name="knowledge-assistant"))
    assert err.value.status_code == 409


def test_business_user_cannot_create_agents(settings, store):
    biz = principal_for(settings, store, "biz")
    with pytest.raises(AppError) as err:
        tools.create_agent(store, biz, _agent_in())
    assert err.value.status_code == 403
    assert err.value.details == {"required_permission": "agents:write"}


def test_agent_with_runs_cannot_be_deleted(settings, store):
    dev = _acme_dev(settings, store)
    aid = agent_id(store, "research-assistant")
    tools.create_run(store, dev, aid, RunIn(input={"q": "x"}), "run-key-0001")
    with pytest.raises(AppError) as err:
        tools.delete_agent(store, dev, aid)
    assert err.value.code == "AGENT_HAS_RUNS"


def test_other_tenant_rows_are_invisible(settings, store):
    eve = principal_for(settings, store, "eve")  # globex
    acme_agent = agent_id(store, "research-assistant")
    with pytest.raises(AppError) as err:
        tools.get_agent(store, eve, acme_agent)
    assert err.value.status_code == 404
    names = [a["name"] for a in tools.list_agents(store, eve)["items"]]
    assert names == ["globex-helpdesk"]


def test_invalid_uuid_is_not_found_not_a_crash(settings, store):
    alice = principal_for(settings, store, "alice")
    with pytest.raises(AppError) as err:
        tools.get_agent(store, alice, "not-a-uuid")
    assert err.value.status_code == 404


def test_invalid_cursor_is_400(settings, store):
    alice = principal_for(settings, store, "alice")
    with pytest.raises(AppError) as err:
        tools.list_agents(store, alice, cursor="abc")
    assert err.value.code == "INVALID_CURSOR"


def test_run_create_is_idempotent_and_detects_reuse(settings, store):
    dev = _acme_dev(settings, store)
    aid = agent_id(store, "research-assistant")
    first, created = tools.create_run(store, dev, aid, RunIn(input={"q": "a"}), "same-key-1234")
    assert created is True and first["status"] == "queued"
    replay, created_again = tools.create_run(store, dev, aid, RunIn(input={"q": "a"}), "same-key-1234")
    assert created_again is False and replay["id"] == first["id"]
    with pytest.raises(AppError) as err:
        tools.create_run(store, dev, aid, RunIn(input={"q": "different"}), "same-key-1234")
    assert err.value.code == "IDEMPOTENCY_KEY_REUSED"


def test_run_is_refused_for_an_agent_that_is_not_active(settings, store):
    dev = _acme_dev(settings, store)
    draft = agent_id(store, "service-desk-triage")
    with pytest.raises(AppError) as err:
        tools.create_run(store, dev, draft, RunIn(input={}), "draft-key-0001")
    assert err.value.code == "AGENT_NOT_ACTIVE"


def test_run_input_is_masked_before_storage(settings, store):
    dev = _acme_dev(settings, store)
    aid = agent_id(store, "research-assistant")
    run, _ = tools.create_run(store, dev, aid, RunIn(input={"note": "mail bea@acme.example"}), "mask-key-00001")
    assert run["input"] == {"note": "mail b***@acme.example"}
    stored = store.get("agent_runs", run["id"])
    assert "bea@acme.example" not in str(stored["input"])


def test_cancel_queued_run_then_cannot_cancel_again(settings, store):
    dev = _acme_dev(settings, store)
    aid = agent_id(store, "research-assistant")
    run, _ = tools.create_run(store, dev, aid, RunIn(), "cancel-key-0001")
    cancelled = tools.cancel_run(store, dev, run["id"], RunPatch(status="cancelled"))
    assert cancelled["status"] == "cancelled" and cancelled["completed_at"] is not None
    with pytest.raises(AppError) as err:
        tools.cancel_run(store, dev, run["id"], RunPatch(status="cancelled"))
    assert err.value.code == "INVALID_TRANSITION"


def test_delete_run_only_when_finished(settings, store):
    dev = _acme_dev(settings, store)
    alice = principal_for(settings, store, "alice")  # deleting runs is platform_admin only
    aid = agent_id(store, "research-assistant")
    run, _ = tools.create_run(store, dev, aid, RunIn(), "delete-key-0001")
    with pytest.raises(AppError) as err:
        tools.delete_run(store, alice, run["id"])
    assert err.value.code == "RUN_IN_PROGRESS"
    tools.cancel_run(store, dev, run["id"], RunPatch(status="cancelled"))
    tools.delete_run(store, alice, run["id"])
    with pytest.raises(AppError):
        tools.get_run(store, dev, run["id"])


def test_list_runs_with_non_uuid_agent_filter_returns_empty_page(settings, store):
    dev = _acme_dev(settings, store)
    assert tools.list_runs(store, dev, agent_id="nope") == {"items": [], "next_cursor": None}


def test_knowledge_sources_above_clearance_are_hidden(settings, store):
    biz = principal_for(settings, store, "biz")  # internal clearance
    names = [s["name"] for s in tools.list_sources(store, biz)["items"]]
    assert "Security Standards" not in names and "Employee Handbook" in names
    restricted = store.select("knowledge_sources", where={"name": "Security Standards"})[0]["id"]
    with pytest.raises(AppError) as err:
        tools.get_source(store, biz, restricted)
    assert err.value.status_code == 404  # does not reveal that it exists


def test_cannot_create_a_source_above_your_clearance(settings, store):
    dev = _acme_dev(settings, store)  # agent_developer: confidential
    data = KnowledgeSourceIn(name="secret-notes", kind="file", uri="s3-sample://x.md",
                             classification="restricted", collection="Security")
    with pytest.raises(AppError) as err:
        tools.create_source(store, dev, data)
    assert err.value.code == "CLEARANCE_EXCEEDED"


def test_source_update_and_delete(settings, store):
    sec = principal_for(settings, store, "sec")
    sid = store.select("knowledge_sources", where={"name": "Employee Handbook"})[0]["id"]
    updated = tools.update_source(store, sec, sid, KnowledgeSourcePatch(status="indexed"))
    assert updated["status"] == "indexed"
    tools.delete_source(store, sec, sid)
    assert store.get("knowledge_sources", sid) is None


def test_source_uri_must_not_contain_credentials():
    with pytest.raises(ValidationError, match="credentials"):
        KnowledgeSourceIn(name="bad-source", kind="url", uri="https://user:pw@example.com/x",
                          classification="public", collection="Product")


def test_url_sources_must_use_https():
    with pytest.raises(ValidationError, match="https"):
        KnowledgeSourceIn(name="plain-source", kind="url", uri="http://example.com/x",
                          classification="public", collection="Product")


def test_tool_crud_and_permission_names_are_checked(settings, store):
    dev = _acme_dev(settings, store)
    created = tools.create_tool(store, dev, ToolIn(name="calendar.lookup", risk="read_only",
                                                   required_permissions=["knowledge:read"]))
    assert created["enabled"] is True
    patched = tools.update_tool(store, dev, created["id"], ToolPatch(enabled=False))
    assert patched["enabled"] is False
    alice = principal_for(settings, store, "alice")
    with pytest.raises(AppError) as err:
        tools.delete_tool(store, dev, created["id"])  # developers cannot remove tools
    assert err.value.status_code == 403
    tools.delete_tool(store, alice, created["id"])
    with pytest.raises(AppError):
        tools.get_tool(store, alice, created["id"])
    with pytest.raises(ValidationError, match="unknown permissions"):
        ToolIn(name="bad.tool", risk="read_only", required_permissions=["root:everything"])


def test_tool_name_must_be_dotted():
    with pytest.raises(ValidationError):
        ToolIn(name="notdotted", risk="read_only")


def test_patch_models_reject_empty_and_null_updates():
    with pytest.raises(ValidationError, match="at least one field"):
        AgentPatch()
    with pytest.raises(ValidationError, match="cannot be null"):
        AgentPatch(name=None)
    with pytest.raises(ValidationError, match="at least one field"):
        ToolPatch()
    with pytest.raises(ValidationError, match="at least one field"):
        UserPatch()


def test_create_user_masks_email_and_never_exposes_hash(settings, store):
    alice = principal_for(settings, store, "alice")
    view = tools.create_user(store, alice, UserIn(username="new.person", display_name="New Person",
                                                 email="new.person@acme.example", roles=["sre"],
                                                 password=DEV_PASSWORD))
    assert view["email"] == "n***@acme.example"
    assert "password_hash" not in view


def test_duplicate_username_is_409(settings, store):
    alice = principal_for(settings, store, "alice")
    with pytest.raises(AppError) as err:
        tools.create_user(store, alice, UserIn(username="dev", display_name="Dup", roles=["sre"],
                                               password=DEV_PASSWORD))
    assert err.value.status_code == 409


def test_user_password_change_rehashes_and_roles_update(settings, store):
    alice = principal_for(settings, store, "alice")
    uid = user_id(store, "biz")
    tools.update_user(store, alice, uid, UserPatch(password=DEV_PASSWORD, roles=["sre"]))
    row = store.get("users", uid)
    assert row["roles"] == ["sre"]
    from app.security import verify_password
    assert verify_password(DEV_PASSWORD, row["password_hash"])


def test_admin_cannot_remove_their_own_platform_admin_role(settings, store):
    alice = principal_for(settings, store, "alice")
    with pytest.raises(AppError) as err:
        tools.update_user(store, alice, alice.user_id, UserPatch(roles=["sre"]))
    assert err.value.code == "SELF_LOCKOUT"


def test_admin_cannot_delete_themselves(settings, store):
    alice = principal_for(settings, store, "alice")
    with pytest.raises(AppError) as err:
        tools.delete_user(store, alice, alice.user_id)
    assert err.value.code == "SELF_DELETE_FORBIDDEN"


def test_deleted_user_token_stops_working(settings, store):
    from tests.unit.conftest import token_for
    tok = token_for(settings, store, "sre")
    store.delete("users", user_id(store, "sre"))
    with pytest.raises(AppError) as err:
        tools.resolve_principal(settings, store, tok)
    assert err.value.status_code == 401


def test_suspended_tenant_is_denied(settings, store):
    from tests.unit.conftest import token_for
    tok = token_for(settings, store, "dev")
    store.update("tenants", tenant_id(store, "acme"), {"status": "suspended"})
    with pytest.raises(AppError) as err:
        tools.resolve_principal(settings, store, tok)
    assert err.value.status_code == 403 and err.value.code == "TENANT_INACTIVE"


def test_login_rejects_unknown_user_and_wrong_password(settings, store):
    with pytest.raises(AppError) as err:
        tools.login(settings, store, "nobody", "whatever-123")
    assert err.value.code == "INVALID_CREDENTIALS"
    with pytest.raises(AppError) as err:
        tools.login(settings, store, "alice", "wrong-password-1")
    assert err.value.code == "INVALID_CREDENTIALS"


def test_me_lists_permissions_and_clearance(settings, store):
    biz = principal_for(settings, store, "biz")
    view = tools.me(biz)
    assert "runs:write" in view["permissions"] and view["clearance"] == ["public", "internal"]
