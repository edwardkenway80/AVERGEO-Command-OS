from __future__ import annotations

import json
from typing import Any

from avergeo_agent.capabilities import CapabilityDenied, CapabilityRuntime

MAX_RESULT_BYTES = 8 * 1024
EXECUTABLE_ACTIONS = {
    "agent.health": "agent.health",
    "workspace.list": "workspace.list",
}


class ExecutionRejected(PermissionError):
    """A job is outside the local agent's deliberately small execution surface."""


class JobExecutor:
    """Execute only fixed, read-only capabilities; never interpret jobs as commands."""

    def __init__(self, runtime: CapabilityRuntime):
        self._runtime = runtime

    def execute(self, job: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(job, dict):
            raise ExecutionRejected("Job must be an object")
        if set(job) != {"job_id", "action", "resource", "parameters"}:
            raise ExecutionRejected("Unexpected job envelope fields")
        job_id = job["job_id"]
        action = job["action"]
        resource = job["resource"]
        parameters = job["parameters"]
        if not isinstance(job_id, str) or not 1 <= len(job_id) <= 36:
            raise ExecutionRejected("Invalid job identifier")
        if not isinstance(resource, str) or not 1 <= len(resource) <= 300:
            raise ExecutionRejected("Invalid job resource")
        if not isinstance(parameters, dict):
            raise ExecutionRejected("Job parameters must be an object")
        capability = EXECUTABLE_ACTIONS.get(action)
        if capability is None:
            raise ExecutionRejected("Action is not executable by this agent version")
        try:
            result = self._runtime.invoke(capability, parameters)
            encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
            if len(encoded) > MAX_RESULT_BYTES:
                raise ExecutionRejected("Capability result exceeds the configured limit")
            return {"job_id": job_id, "status": "succeeded", "result": result}
        except (CapabilityDenied, OSError, ValueError) as exc:
            return {
                "job_id": job_id,
                "status": "failed",
                "result": {"error": type(exc).__name__, "message": "Capability execution failed"},
            }
