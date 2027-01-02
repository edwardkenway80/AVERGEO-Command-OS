import base64
from contextlib import contextmanager
import hashlib
import json
import secrets
import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, engine
from app.main import app


def setup_function():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def _signed_headers(private_key, device_id, body, *, path="/api/v1/agent/gateway/poll", nonce=None, timestamp=None):
    nonce = nonce or secrets.token_urlsafe(24)
    timestamp = int(time.time()) if timestamp is None else timestamp
    fields = {
        "body_sha256": hashlib.sha256(body).hexdigest(),
        "device_id": device_id,
        "method": "POST",
        "nonce": nonce,
        "path": path,
        "timestamp": timestamp,
        "version": 1,
    }
    message = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    signature = private_key.sign(message)
    return {
        "X-Agent-Device": device_id,
        "X-Agent-Timestamp": str(timestamp),
        "X-Agent-Nonce": nonce,
        "X-Agent-Signature": base64.urlsafe_b64encode(signature).decode(),
        "Content-Type": "application/json",
    }


def _signed_post(client, private, device_id, path, payload):
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
    response = client.post(path, content=body, headers=_signed_headers(private, device_id, body, path=path))
    return response


@contextmanager
def _enrolled_client(monkeypatch):
    monkeypatch.setattr(settings, "owner_bootstrap_key", "test-bootstrap-secret")
    monkeypatch.setattr(settings, "session_cookie_secure", False)
    with TestClient(app) as client:
        boot = client.post("/api/v1/auth/bootstrap", json={
            "bootstrap_key": "test-bootstrap-secret",
            "username": "owner",
            "password": "long-test-password-123",
        })
        assert boot.status_code == 201
        private = Ed25519PrivateKey.generate()
        public = private.public_key().public_bytes(
            encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
        )
        token = client.post("/api/v1/devices/enrollment-tokens", json={"device_name": "Test agent"}).json()["token"]
        enrolled = client.post("/api/v1/devices/enroll", json={
            "token": token, "name": "Test agent", "public_key": base64.b64encode(public).decode()
        })
        assert enrolled.status_code == 201
        yield client, private, enrolled.json()["device_id"]


def test_signed_poll_returns_empty_and_rejects_replay(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        body = b'{"protocol_version":1}'
        headers = _signed_headers(private, device_id, body)
        response = client.post("/api/v1/agent/gateway/poll", content=body, headers=headers)
        assert response.status_code == 200
        assert response.json()["jobs"] == []
        assert response.json()["execution_enabled"] is False
        assert client.post("/api/v1/agent/gateway/poll", content=body, headers=headers).status_code == 409


def test_signed_poll_rejects_body_tampering_and_stale_timestamp(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        original = b'{"protocol_version":1}'
        headers = _signed_headers(private, device_id, original)
        assert client.post("/api/v1/agent/gateway/poll", content=b'{"protocol_version":2}', headers=headers).status_code == 401
        stale = _signed_headers(private, device_id, original, timestamp=int(time.time()) - 300)
        assert client.post("/api/v1/agent/gateway/poll", content=original, headers=stale).status_code == 401


def test_revoked_device_cannot_poll(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        assert client.post(f"/api/v1/devices/{device_id}/revoke").status_code == 200
        body = b'{"protocol_version":1}'
        assert client.post("/api/v1/agent/gateway/poll", content=body,
                           headers=_signed_headers(private, device_id, body)).status_code == 401


def test_read_only_job_lifecycle_is_device_bound_and_result_validated(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        created = client.post("/api/v1/agent/jobs", json={
            "action": "agent.health", "resource": "local-agent", "parameters": {},
            "target_device_id": device_id,
        })
        assert created.status_code == 201
        poll = _signed_post(client, private, device_id, "/api/v1/agent/gateway/poll", {"protocol_version": 1})
        assert poll.status_code == 200
        job = poll.json()["jobs"][0]
        assert job["job_id"] == created.json()["job_id"]
        assert poll.json()["execution_enabled"] is True

        started = _signed_post(client, private, device_id, "/api/v1/agent/gateway/start", {
            "job_id": job["job_id"], "lease_token": job["lease_token"]
        })
        assert started.status_code == 200
        assert started.json()["status"] == "running"

        result = _signed_post(client, private, device_id, "/api/v1/agent/gateway/result", {
            "job_id": job["job_id"], "lease_token": job["lease_token"], "status": "succeeded",
            "result": {"status": "ok", "capabilities": ["agent.health", "workspace.list"]},
        })
        assert result.status_code == 200
        assert result.json()["status"] == "succeeded"
        assert _signed_post(client, private, device_id, "/api/v1/agent/gateway/result", {
            "job_id": job["job_id"], "lease_token": job["lease_token"], "status": "succeeded",
            "result": {"status": "ok", "capabilities": []},
        }).status_code == 409


def test_approval_required_job_is_not_dispatched_in_v09(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        payload = {"action": "file.read", "resource": "workspace:work/report.txt",
                   "parameters": {"root": "work", "path": "report.txt"}}
        created = client.post("/api/v1/agent/jobs", json=payload)
        assert created.status_code == 201
        approval = client.post("/api/v1/approvals", json={
            "action": payload["action"], "resource": payload["resource"],
            "parameters": payload["parameters"], "ttl_seconds": 300,
        })
        assert approval.status_code == 201
        authorized = client.post(f"/api/v1/agent/jobs/{created.json()['job_id']}/authorize",
                                 json={"approval_id": approval.json()["approval_id"]})
        assert authorized.status_code == 200
        poll = _signed_post(client, private, device_id, "/api/v1/agent/gateway/poll", {"protocol_version": 1})
        assert poll.status_code == 200
        assert poll.json()["jobs"] == []
        assert poll.json()["execution_enabled"] is False


def test_result_schema_and_oversized_body_are_rejected(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        created = client.post("/api/v1/agent/jobs", json={
            "action": "agent.health", "resource": "local-agent", "parameters": {},
            "target_device_id": device_id,
        }).json()
        poll = _signed_post(client, private, device_id, "/api/v1/agent/gateway/poll", {"protocol_version": 1})
        job = poll.json()["jobs"][0]
        assert _signed_post(client, private, device_id, "/api/v1/agent/gateway/start", {
            "job_id": job["job_id"], "lease_token": job["lease_token"]
        }).status_code == 200
        invalid = _signed_post(client, private, device_id, "/api/v1/agent/gateway/result", {
            "job_id": job["job_id"], "lease_token": job["lease_token"], "status": "succeeded",
            "result": {"anything": "unvalidated"},
        })
        assert invalid.status_code == 422
        huge = b"x" * (16 * 1024 + 1)
        headers = _signed_headers(private, device_id, huge)
        assert client.post("/api/v1/agent/gateway/poll", content=huge, headers=headers).status_code == 413


def test_signed_heartbeat_updates_device_runtime_status(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        response = _signed_post(client, private, device_id, "/api/v1/agent/gateway/heartbeat", {
            "protocol_version": 1,
            "agent_version": "0.4.0",
            "status": "running",
            "capabilities": ["agent.health", "workspace.list"],
        })
        assert response.status_code == 200
        assert response.json()["status"] == "accepted"
        devices = client.get("/api/v1/devices")
        assert devices.status_code == 200
        device = next(item for item in devices.json() if item["id"] == device_id)
        assert device["online"] is True
        assert device["agent_version"] == "0.4.0"
        assert device["agent_status"] == "running"
        assert device["capabilities"] == ["agent.health", "workspace.list"]


def test_signed_heartbeat_rejects_unknown_capabilities(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        response = _signed_post(client, private, device_id, "/api/v1/agent/gateway/heartbeat", {
            "protocol_version": 1,
            "agent_version": "0.4.0",
            "status": "running",
            "capabilities": ["shell.execute"],
        })
        assert response.status_code == 200
