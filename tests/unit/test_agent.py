from app import agent
from app.llm import OfflineModel
from app.schemas import RunIn, RunPatch
from app import tools
from tests.unit.conftest import agent_id, principal_for


class FailingModel:
    name = "failing"

    def complete(self, *, system: str, user: str) -> str:
        raise TimeoutError("model did not answer")


class CancellingModel:
    """Simulates a user cancelling the run while the model is still working."""

    name = "cancelling"

    def __init__(self, store, run_id, tenant_id):
        self.store, self.run_id, self.tenant_id = store, run_id, tenant_id

    def complete(self, *, system: str, user: str) -> str:
        self.store.update("agent_runs", self.run_id, {"status": "cancelled"}, self.tenant_id)
        return "late answer"


def _queue(settings, store, key="exec-key-00001", name="research-assistant"):
    dev = principal_for(settings, store, "dev")
    run, _ = tools.create_run(store, dev, agent_id(store, name), RunIn(input={"question": "hi"}), key)
    return dev, run


def test_queued_run_executes_to_succeeded_with_offline_output(settings, store):
    dev, run = _queue(settings, store)
    done = agent.execute_run(store, run["id"], dev.tenant_id)
    assert done["status"] == "succeeded"
    assert done["output"]["model"] == OfflineModel.name
    assert done["output"]["input_fields"] == ["question"]
    assert "No external model was called" in done["output"]["summary"]
    assert done["started_at"] is not None and done["completed_at"] is not None


def test_offline_model_is_deterministic():
    model = OfflineModel()
    first = model.complete(system="a", user="same input")
    assert first == model.complete(system="a", user="same input")
    assert first != model.complete(system="a", user="other input")


def test_run_fails_with_a_code_when_the_agent_was_disabled_after_queueing(settings, store):
    dev, run = _queue(settings, store, key="exec-key-00002")
    store.update("agents", str(run["agent_id"]), {"status": "disabled"}, dev.tenant_id)
    done = agent.execute_run(store, run["id"], dev.tenant_id)
    assert done["status"] == "failed" and done["error_code"] == "AGENT_NOT_ACTIVE"


def test_model_error_is_recorded_as_failure_never_success(settings, store):
    dev, run = _queue(settings, store, key="exec-key-00003")
    done = agent.execute_run(store, run["id"], dev.tenant_id, model=FailingModel())
    assert done["status"] == "failed" and done["error_code"] == "MODEL_ERROR"
    assert done["output"] is None


def test_run_cancelled_before_start_is_not_executed(settings, store):
    dev, run = _queue(settings, store, key="exec-key-00004")
    tools.cancel_run(store, dev, run["id"], RunPatch(status="cancelled"))
    done = agent.execute_run(store, run["id"], dev.tenant_id)
    assert done["status"] == "cancelled" and done["output"] is None


def test_cancel_during_execution_is_not_overwritten(settings, store):
    dev, run = _queue(settings, store, key="exec-key-00005")
    model = CancellingModel(store, run["id"], dev.tenant_id)
    done = agent.execute_run(store, run["id"], dev.tenant_id, model=model)
    assert done["status"] == "cancelled" and done["output"] is None


def test_unknown_run_returns_none(settings, store):
    dev = principal_for(settings, store, "dev")
    assert agent.execute_run(store, "00000000-0000-0000-0000-000000000000", dev.tenant_id) is None
