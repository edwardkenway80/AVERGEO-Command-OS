import base64
import hashlib
import json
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


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _enroll_device(client):
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    token = client.post("/api/v1/devices/enrollment-tokens", json={"device_name": "Test agent"}).json()["token"]
    response = client.post("/api/v1/devices/enroll", json={
        "token": token,
        "name": "Test agent",
        "public_key": base64.b64encode(public).decode(),
    })
    assert response.status_code == 201
    return response.json()["device_id"], private


def _headers(private, device_id, body, *, timestamp=None, nonce="nonce-unique-001"):
    timestamp = int(time.time()) if timestamp is None else timestamp
    signed_fields = {
        "body_sha256": hashlib.sha256(body).hexdigest(),
        "device_id": device_id,
        "method": "POST",
        "nonce": nonce,
        "path": "/api/v1/agent/poll",
        "timestamp": timestamp,
        "version": 1,
    }
    signature = private.sign(_canonical(signed_fields))
    return {
        "X-Device-ID": device_id,
        "X-Device-Timestamp": str(timestamp),
        "X-Device-Nonce": nonce,
        "X-Device-Signature": base64.urlsafe_b64encode(signature).decode(),
        "Content-Type": "application/json",
    }


def _owner_client(monkeypatch):
    monkeypatch.setattr(settings, "owner_bootstrap_key", "test-bootstrap-secret")
    monkeypatch.setattr(settings, "session_cookie_secure", False)
    client = TestClient(app)
    response = client.post("/api/v1/auth/bootstrap", json={
        "bootstrap_key": "test-bootstrap-secret",
        "username": "owner",
        "password": "long-test-password-123",
    })
    assert response.status_code == 201
    return client


def test_signed_poll_accepts_enrolled_device_and_returns_no_commands(monkeypatch):
    with _owner_client(monkeypatch) as client:
        device_id, private = _enroll_device(client)
        body = b'{"agent_version":"0.1.0"}'
        response = client.post("/api/v1/agent/poll", content=body,
                               headers=_headers(private, device_id, body))
        assert response.status_code == 200
        assert response.json()["device_id"] == device_id
        assert response.json()["commands"] == []


def test_signed_poll_rejects_replayed_nonce(monkeypatch):
    with _owner_client(monkeypatch) as client:
        device_id, private = _enroll_device(client)
        body = b"{}"
        headers = _headers(private, device_id, body, nonce="replay-nonce-001")
        assert client.post("/api/v1/agent/poll", content=body, headers=headers).status_code == 200
        replay = client.post("/api/v1/agent/poll", content=body, headers=headers)
        assert replay.status_code == 409


def test_signed_poll_rejects_body_tampering_without_consuming_nonce(monkeypatch):
    with _owner_client(monkeypatch) as client:
        device_id, private = _enroll_device(client)
        body = b'{"agent_version":"0.1.0"}'
        headers = _headers(private, device_id, body, nonce="tamper-nonce-001")
        tampered = client.post("/api/v1/agent/poll", content=b'{"agent_version":"evil"}', headers=headers)
        assert tampered.status_code == 401
        valid = client.post("/api/v1/agent/poll", content=body, headers=headers)
        assert valid.status_code == 200


def test_signed_poll_rejects_stale_requests_and_revoked_devices(monkeypatch):
    with _owner_client(monkeypatch) as client:
        device_id, private = _enroll_device(client)
        body = b"{}"
        stale_headers = _headers(private, device_id, body, timestamp=int(time.time()) - 300,
                                 nonce="stale-nonce-001")
        assert client.post("/api/v1/agent/poll", content=body, headers=stale_headers).status_code == 401
        assert client.post(f"/api/v1/devices/{device_id}/revoke").status_code == 200
        revoked_headers = _headers(private, device_id, body, nonce="revoked-nonce-001")
        assert client.post("/api/v1/agent/poll", content=body, headers=revoked_headers).status_code == 401


def test_signed_poll_requires_authentication_headers(monkeypatch):
    with _owner_client(monkeypatch) as client:
        assert client.post("/api/v1/agent/poll", content=b"{}").status_code == 401
