from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from avergeo_agent.capabilities import CapabilityRuntime
from avergeo_agent.executor import JobExecutor, ExecutionRejected
from avergeo_agent.journal import ExecutionJournal
from avergeo_agent.runner import AgentRunner
from avergeo_agent.secret_protection import SecretProtector
from avergeo_agent.transport import AgentTransportError


class MemoryProtector(SecretProtector):
    def protect(self, value: bytes) -> bytes:
        return b"test:" + value

    def unprotect(self, value: bytes) -> bytes:
        assert value.startswith(b"test:")
        return value[5:]


class FakeTransport:
    device_id = "device-test"

    def __init__(self, *, fail_result_once: bool = False):
        self.calls = []
        self.fail_result_once = fail_result_once

    def post(self, path, payload):
        self.calls.append((path, dict(payload)))
        if path.endswith("/result") and self.fail_result_once:
            self.fail_result_once = False
            raise AgentTransportError("temporary network failure")
        if path.endswith("/heartbeat"):
            return {"device_id": self.device_id, "status": "accepted"}
        if path.endswith("/poll"):
            return {"protocol_version": 1, "device_id": self.device_id, "jobs": []}
        if path.endswith("/start"):
            return {"job_id": payload["job_id"], "status": "running"}
        if path.endswith("/result"):
            return {"job_id": payload["job_id"], "status": payload["status"]}
        raise AssertionError(path)


def make_job(action="agent.health"):
    expiry = (datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat()
    return {"job_id": "job-001", "action": action, "resource": "agent",
            "parameters": {}, "lease_token": "L" * 48, "lease_expires_at": expiry}


def make_runner(tmp_path: Path, transport: FakeTransport):
    journal = ExecutionJournal(tmp_path / "journal.sqlite3", MemoryProtector())
    runtime = CapabilityRuntime(())
    return AgentRunner(transport, JobExecutor(runtime), journal, poll_interval=2), journal


def test_runner_completes_signed_gateway_lifecycle(tmp_path):
    transport = FakeTransport()
    runner, journal = make_runner(tmp_path, transport)
    runner.process_job(make_job())
    paths = [path for path, _ in transport.calls]
    assert paths == ["/api/v1/agent/gateway/start", "/api/v1/agent/gateway/result"]
    result_payload = transport.calls[-1][1]
    assert result_payload["status"] == "succeeded"
    assert result_payload["result"]["status"] == "ok"
    assert journal.pending_count() == 0


def test_result_submission_retries_identical_payload_without_reexecution(tmp_path):
    transport = FakeTransport(fail_result_once=True)
    runner, journal = make_runner(tmp_path, transport)
    runner.process_job(make_job())
    assert journal.pending_count() == 1
    first = transport.calls[-1][1]
    runner._flush_pending()
    second = transport.calls[-1][1]
    assert first == second
    assert len([path for path, _ in transport.calls if path.endswith("/start")]) == 1
    assert journal.pending_count() == 0


def test_restart_never_reexecutes_an_interrupted_job(tmp_path):
    path = tmp_path / "journal.sqlite3"
    first = ExecutionJournal(path, MemoryProtector())
    assert first.reserve("job-crash", "A" * 48) == ("execute", None)
    restarted = ExecutionJournal(path, MemoryProtector())
    state, cached = restarted.reserve("job-crash", "B" * 48)
    assert state == "retry"
    assert cached == {"status": "failed", "result": {
        "error": "ExecutionInterrupted",
        "message": "A prior execution attempt was interrupted; it was not repeated.",
    }}


def test_expired_lease_is_not_started(tmp_path):
    transport = FakeTransport()
    runner, journal = make_runner(tmp_path, transport)
    job = make_job()
    job["lease_expires_at"] = (datetime.now(timezone.utc) + timedelta(seconds=2)).isoformat()
    runner.process_job(job)
    assert not any(path.endswith("/start") for path, _ in transport.calls)
    assert journal.pending_count() == 0


def test_executor_rejects_shell_and_unknown_actions(tmp_path):
    executor = JobExecutor(CapabilityRuntime(()))
    job = make_job("shell.execute")
    job["action"] = "shell.execute"
    try:
        executor.execute({key: job[key] for key in ("job_id", "action", "resource", "parameters")})
    except ExecutionRejected:
        pass
    else:
        raise AssertionError("shell action must be rejected")

def test_reissued_lease_uses_cached_result_without_second_execution(tmp_path):
    transport = FakeTransport()
    runner, journal = make_runner(tmp_path, transport)
    path = tmp_path / "journal.sqlite3"
    # Simulate a process crash after the first durable reservation.
    assert journal.reserve("job-reissued", "A" * 48) == ("execute", None)
    job = make_job()
    job["job_id"] = "job-reissued"
    job["lease_token"] = "B" * 48
    runner.process_job(job)
    starts = [payload for endpoint, payload in transport.calls if endpoint.endswith("/start")]
    results = [payload for endpoint, payload in transport.calls if endpoint.endswith("/result")]
    assert len(starts) == 1
    assert len(results) == 1
    assert results[0]["status"] == "failed"
    assert results[0]["result"]["error"] == "ExecutionInterrupted"


def test_runner_sends_signed_heartbeat_with_supported_capabilities(tmp_path):
    transport = FakeTransport()
    runner, _ = make_runner(tmp_path, transport)
    runner.send_heartbeat()
    path, payload = transport.calls[0]
    assert path == "/api/v1/agent/gateway/heartbeat"
    assert payload == {
        "protocol_version": 1,
        "agent_version": "0.4.0",
        "status": "running",
        "capabilities": ["agent.health", "workspace.list"],
    }
