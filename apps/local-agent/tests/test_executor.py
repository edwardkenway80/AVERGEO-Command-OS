from pathlib import Path

import pytest

from avergeo_agent.capabilities import CapabilityRuntime, WorkspaceRoot
from avergeo_agent.executor import ExecutionRejected, JobExecutor


def test_executes_only_registered_read_only_capabilities(tmp_path: Path):
    (tmp_path / "project.txt").write_text("private contents", encoding="utf-8")
    executor = JobExecutor(CapabilityRuntime((WorkspaceRoot("work", tmp_path),)))

    health = executor.execute({
        "job_id": "job-1", "action": "agent.health", "resource": "local-agent", "parameters": {}
    })
    assert health["status"] == "succeeded"
    assert health["result"]["status"] == "ok"

    listing = executor.execute({
        "job_id": "job-2", "action": "workspace.list", "resource": "workspace:work",
        "parameters": {"root": "work"},
    })
    assert listing["status"] == "succeeded"
    assert "private contents" not in str(listing)


@pytest.mark.parametrize("job", [
    {"job_id": "x", "action": "shell.execute", "resource": "host", "parameters": {"command": "whoami"}},
    {"job_id": "x", "action": "file.write", "resource": "workspace:x", "parameters": {"content": "x"}},
    {"job_id": "x", "action": "agent.health", "resource": "host", "parameters": {}, "extra": True},
])
def test_rejects_unknown_or_malformed_jobs(tmp_path: Path, job):
    executor = JobExecutor(CapabilityRuntime((WorkspaceRoot("work", tmp_path),)))
    with pytest.raises(ExecutionRejected):
        executor.execute(job)


def test_workspace_listing_rejects_unapproved_root(tmp_path: Path):
    executor = JobExecutor(CapabilityRuntime((WorkspaceRoot("work", tmp_path),)))
    result = executor.execute({
        "job_id": "job-3", "action": "workspace.list", "resource": "workspace:other",
        "parameters": {"root": "other"},
    })
    assert result["status"] == "failed"
    assert result["result"]["error"] == "CapabilityDenied"
