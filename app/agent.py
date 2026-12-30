"""Offline run executor. The control plane records runs; this function moves one queued run to an end state.

It is a plain function, not a graph: the platform has no multi-step workflow or approval gate of its own.
A real runtime would replace execute_run without changing the API. Failures are recorded with an error
code and never reported as success. A run cancelled while it was running keeps its cancelled status.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from app.llm import Model, OfflineModel
from app.store import Store


def _now() -> datetime:
    return datetime.now(UTC)


def _finish(store: Store, run_id: str, tenant_id: str, status: str, *,
            output: dict[str, Any] | None = None, error_code: str | None = None) -> dict[str, Any] | None:
    current = store.get("agent_runs", run_id, tenant_id)
    if current is None or current["status"] != "running":
        return current  # cancelled while running: do not overwrite the cancellation
    return store.update("agent_runs", run_id, {
        "status": status, "output": output, "error_code": error_code, "completed_at": _now(),
    }, tenant_id)


def execute_run(store: Store, run_id: str, tenant_id: str, model: Model | None = None) -> dict[str, Any] | None:
    model = model or OfflineModel()
    run = store.get("agent_runs", run_id, tenant_id)
    if run is None or run["status"] != "queued":
        return run  # already started, finished or cancelled
    store.update("agent_runs", run_id, {"status": "running", "started_at": _now()}, tenant_id)
    agent = store.get("agents", str(run["agent_id"]), tenant_id)
    if agent is None or agent["status"] != "active":
        return _finish(store, run_id, tenant_id, "failed", error_code="AGENT_NOT_ACTIVE")
    try:
        text = model.complete(system=agent["name"], user=json.dumps(run["input"], sort_keys=True))
    except Exception:  # noqa: BLE001 - any model failure becomes a recorded failure, never a success
        return _finish(store, run_id, tenant_id, "failed", error_code="MODEL_ERROR")
    output = {"summary": text, "input_fields": sorted(run["input"]), "model": model.name}
    return _finish(store, run_id, tenant_id, "succeeded", output=output)
