from __future__ import annotations

import random
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable

from avergeo_agent.executor import JobExecutor, ExecutionRejected
from avergeo_agent.journal import ExecutionJournal
from avergeo_agent.transport import AgentTransportError, SignedHTTPTransport

LEASE_SAFETY_SECONDS = 15
HEARTBEAT_INTERVAL_SECONDS = 30
AGENT_VERSION = "0.4.0"


def _lease_remaining(value: str) -> float:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return (parsed - datetime.now(timezone.utc)).total_seconds()


class AgentRunner:
    """Supervised, outbound-only poller. Serial execution prevents local overlap."""

    def __init__(self, transport: SignedHTTPTransport, executor: JobExecutor,
                 journal: ExecutionJournal, *, poll_interval: float = 10,
                 stop_event: threading.Event | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 random_value: Callable[[], float] = random.random):
        self.transport, self.executor, self.journal = transport, executor, journal
        self.poll_interval = max(2.0, poll_interval)
        self.stop_event = stop_event or threading.Event()
        self.sleep, self.random_value = sleep, random_value
        self._last_heartbeat = 0.0

    def send_heartbeat(self) -> None:
        response = self.transport.post("/api/v1/agent/gateway/heartbeat", {
            "protocol_version": 1,
            "agent_version": AGENT_VERSION,
            "status": "running",
            "capabilities": ["agent.health", "workspace.list"],
        })
        if response.get("device_id") != self.transport.device_id or response.get("status") != "accepted":
            raise AgentTransportError("Gateway heartbeat acknowledgement is invalid")
        self._last_heartbeat = time.monotonic()

    def _submit(self, job_id: str, lease_token: str, value: dict[str, Any]) -> bool:
        payload = {"job_id": job_id, "lease_token": lease_token,
                   "status": value["status"], "result": value["result"]}
        try:
            response = self.transport.post("/api/v1/agent/gateway/result", payload)
            if response.get("job_id") != job_id or response.get("status") != value["status"]:
                raise AgentTransportError("Agent gateway returned a mismatched result acknowledgement")
            self.journal.acknowledge(job_id)
            return True
        except AgentTransportError as exc:
            if exc.status == 409:
                self.journal.mark_delivery_unknown(job_id)
            return False

    def _flush_pending(self) -> None:
        for job_id, lease_token, value in self.journal.pending():
            if self.stop_event.is_set():
                return
            self._submit(job_id, lease_token, value)

    def process_job(self, job: dict[str, Any]) -> None:
        required = {"job_id", "action", "resource", "parameters", "lease_token", "lease_expires_at"}
        if not isinstance(job, dict) or set(job) != required:
            raise AgentTransportError("Polled job envelope is invalid")
        job_id, token = job["job_id"], job["lease_token"]
        if not isinstance(job_id, str) or not isinstance(token, str) or len(token) < 32:
            raise AgentTransportError("Polled job credentials are invalid")
        try:
            remaining = _lease_remaining(job["lease_expires_at"])
        except (KeyError, TypeError, ValueError) as exc:
            raise AgentTransportError("Polled job lease expiry is invalid") from exc
        if remaining <= LEASE_SAFETY_SECONDS:
            # Do not reserve or start a lease that is already too close to expiry.
            return
        state, cached = self.journal.reserve(job_id, token)
        if state == "acknowledged":
            return
        if state == "retry":
            try:
                started = self.transport.post("/api/v1/agent/gateway/start", {"job_id": job_id, "lease_token": token})
                if started.get("job_id") != job_id or started.get("status") != "running":
                    raise AgentTransportError("Server did not confirm job start")
            except AgentTransportError as exc:
                # HTTP 409 can mean this exact lease is already running; result validation remains authoritative.
                if exc.status != 409:
                    return
            self._submit(job_id, token, cached or {})
            return
        try:
            started = self.transport.post("/api/v1/agent/gateway/start", {"job_id": job_id, "lease_token": token})
            if started.get("job_id") != job_id or started.get("status") != "running":
                raise AgentTransportError("Server did not confirm job start")
        except AgentTransportError:
            # Reservation remains durable. If the job is leased again, it will never be re-executed.
            return
        try:
            result = self.executor.execute({key: job[key] for key in ("job_id", "action", "resource", "parameters")})
            status = result["status"]
            payload = result["result"]
        except (ExecutionRejected, ValueError, OSError):
            status, payload = "failed", {"error": "ExecutionRejected", "message": "The local capability rejected this job."}
        self.journal.save_result(job_id, token, status, payload)
        self._flush_pending()

    def run_forever(self) -> None:
        failures = 0
        while not self.stop_event.is_set():
            try:
                if time.monotonic() - self._last_heartbeat >= HEARTBEAT_INTERVAL_SECONDS:
                    self.send_heartbeat()
                self._flush_pending()
                response = self.transport.post("/api/v1/agent/gateway/poll", {"protocol_version": 1})
                if response.get("protocol_version") != 1 or response.get("device_id") != self.transport.device_id:
                    raise AgentTransportError("Gateway poll response identity or protocol mismatch")
                jobs = response.get("jobs")
                if not isinstance(jobs, list) or len(jobs) > 10:
                    raise AgentTransportError("Gateway poll job list is invalid")
                for job in jobs:
                    if self.stop_event.is_set():
                        break
                    self.process_job(job)
                failures = 0
                self.stop_event.wait(self.poll_interval)
            except AgentTransportError:
                failures += 1
                delay = min(300.0, self.poll_interval * (2 ** min(failures, 5)))
                delay *= 0.75 + self.random_value() * 0.5
                self.stop_event.wait(delay)
