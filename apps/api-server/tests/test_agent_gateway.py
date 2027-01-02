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


def test_signed_poll_returns_no_jobs_and_rejects_replay(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        body = b'{"protocol_version":1}'
        headers = _signed_headers(private, device_id, body)
        response = client.post("/api/v1/agent/gateway/poll", content=body, headers=headers)
        assert response.status_code == 200
        assert response.json()["jobs"] == []
        assert response.json()["execution_enabled"] is False
        replay = client.post("/api/v1/agent/gateway/poll", content=body, headers=headers)
        assert replay.status_code == 409


def test_signed_poll_rejects_body_tampering_and_stale_timestamp(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        original = b'{"protocol_version":1}'
        headers = _signed_headers(private, device_id, original)
        tampered = client.post("/api/v1/agent/gateway/poll",
                               content=b'{"protocol_version":2}', headers=headers)
        assert tampered.status_code == 401
        stale_headers = _signed_headers(private, device_id, original, timestamp=int(time.time()) - 300)
        stale = client.post("/api/v1/agent/gateway/poll", content=original, headers=stale_headers)
        assert stale.status_code == 401


def test_revoked_device_cannot_poll(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        assert client.post(f"/api/v1/devices/{device_id}/revoke").status_code == 200
        body = b'{"protocol_version":1}'
        response = client.post("/api/v1/agent/gateway/poll", content=body,
                               headers=_signed_headers(private, device_id, body))
        assert response.status_code == 401



def test_approved_job_is_leased_once_and_acknowledged_without_execution(monkeypatch):
    with _enrolled_client(monkeypatch) as (client, private, device_id):
        created = client.post("/api/v1/agent/jobs", json={
            "action": "system.health", "resource": "api", "parameters": {},
            "target_device_id": device_id,
        })
        assert created.status_code == 201
        body = b'{"protocol_version":1}'
        poll = client.post("/api/v1/agent/gateway/poll", content=body,
                           headers=_signed_headers(private, device_id, body))
        assert poll.status_code == 200
        jobs = poll.json()["jobs"]
        assert len(jobs) == 1
        assert jobs[0]["job_id"] == created.json()["job_id"]
        assert jobs[0]["lease_token"]
        assert poll.json()["execution_enabled"] is False

        second_poll = client.post("/api/v1/agent/gateway/poll", content=body,
                                  headers=_signed_headers(private, device_id, body))
        assert second_poll.status_code == 200
        assert second_poll.json()["jobs"] == []

        complete_body = json.dumps({
            "job_id": jobs[0]["job_id"], "lease_token": jobs[0]["lease_token"]
        }, separators=(",", ":")).encode()
        complete = client.post("/api/v1/agent/gateway/complete", content=complete_body,
                               headers=_signed_headers(
                                   private, device_id, complete_body,
                                   path="/api/v1/agent/gateway/complete"
                               ))
        assert complete.status_code == 200
        assert complete.json()["status"] == "completed"
        assert complete.json()["executed"] is False
