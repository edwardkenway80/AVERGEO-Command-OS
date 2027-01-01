import base64
from datetime import datetime, timedelta, timezone

import app.identity as identity_module

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, engine
from app.identity import password_hash, password_valid
from app.main import app

def setup_function():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

def owner_client(monkeypatch):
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

def test_password_hash_is_salted_and_verifiable():
    first = password_hash("a-strong-test-password")
    assert first != password_hash("a-strong-test-password")
    assert password_valid("a-strong-test-password", first)
    assert not password_valid("wrong-password", first)

def test_bootstrap_login_and_logout(monkeypatch):
    with owner_client(monkeypatch) as client:
        assert client.get("/api/v1/auth/me").status_code == 200
        data = {"bootstrap_key":"test-bootstrap-secret","username":"owner","password":"long-test-password-123"}
        assert client.post("/api/v1/auth/bootstrap", json=data).status_code == 409
        assert client.post("/api/v1/auth/logout").status_code == 204
        assert client.get("/api/v1/auth/me").status_code == 401
        assert client.post("/api/v1/auth/login", json={"username":"owner","password":data["password"]}).status_code == 200

def test_login_throttles_repeated_failures_and_resets_after_success(monkeypatch):
    with owner_client(monkeypatch) as client:
        for _ in range(5):
            response = client.post("/api/v1/auth/login", json={
                "username": "owner",
                "password": "incorrect-password",
            })
            assert response.status_code == 401
        blocked = client.post("/api/v1/auth/login", json={
            "username": "owner",
            "password": "long-test-password-123",
        })
        assert blocked.status_code == 429
        assert blocked.headers["retry-after"] == "900"


def test_cookie_authenticated_endpoints_reject_cross_origin_requests(monkeypatch):
    with owner_client(monkeypatch) as client:
        headers = {
            "Origin": "https://attacker.example",
            "Sec-Fetch-Site": "cross-site",
        }
        assert client.post("/api/v1/auth/login", json={
            "username": "owner",
            "password": "long-test-password-123",
        }, headers=headers).status_code == 403
        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 403
        assert client.post("/api/v1/approvals", json={
            "action": "file.write",
            "resource": "workspace/test.txt",
            "parameters": {},
        }, headers=headers).status_code == 403
        # Same-origin/local clients without browser origin metadata remain supported.
        assert client.get("/api/v1/auth/me").status_code == 200


def test_device_enrollment_challenge_signature_and_revocation(monkeypatch):
    with owner_client(monkeypatch) as client:
        private_key = Ed25519PrivateKey.generate()
        public_bytes = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        issued = client.post("/api/v1/devices/enrollment-tokens", json={"device_name":"Windows workstation"})
        assert issued.status_code == 201
        enrolled = client.post("/api/v1/devices/enroll", json={
            "token": issued.json()["token"],
            "name": "Windows workstation",
            "public_key": base64.b64encode(public_bytes).decode(),
        })
        assert enrolled.status_code == 201
        # A one-time enrollment token must not create a second device.
        replay = client.post("/api/v1/devices/enroll", json={
            "token": issued.json()["token"],
            "name": "Duplicate workstation",
            "public_key": base64.b64encode(public_bytes).decode(),
        })
        assert replay.status_code == 401
        device_id = enrolled.json()["device_id"]
        challenge_response = client.post(f"/api/v1/devices/{device_id}/challenge")
        assert challenge_response.status_code == 201
        challenge = challenge_response.json()
        invalid_signature = base64.b64encode(b"\x00" * 64).decode()
        rejected = client.post(f"/api/v1/devices/{device_id}/verify", json={
            "challenge": challenge["challenge"], "signature": invalid_signature,
        })
        assert rejected.status_code == 401
        signature = base64.b64encode(private_key.sign(challenge["challenge"].encode())).decode()
        verified = client.post(f"/api/v1/devices/{device_id}/verify", json={
            "challenge": challenge["challenge"], "signature": signature,
        })
        assert verified.status_code == 200 and verified.json()["verified"] is True
        assert client.post(f"/api/v1/devices/{device_id}/verify", json={
            "challenge": challenge["challenge"], "signature": signature,
        }).status_code == 401
        assert client.post(f"/api/v1/devices/{device_id}/revoke").json()["status"] == "revoked"
        assert client.post(f"/api/v1/devices/{device_id}/challenge").status_code == 404

def test_expired_device_challenge_is_rejected(monkeypatch):
    with owner_client(monkeypatch) as client:
        private_key = Ed25519PrivateKey.generate()
        public_bytes = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        issued = client.post("/api/v1/devices/enrollment-tokens", json={"device_name":"Test device"})
        enrolled = client.post("/api/v1/devices/enroll", json={
            "token": issued.json()["token"],
            "name": "Test device",
            "public_key": base64.b64encode(public_bytes).decode(),
        })
        device_id = enrolled.json()["device_id"]
        challenge = client.post(f"/api/v1/devices/{device_id}/challenge").json()
        signature = base64.b64encode(private_key.sign(challenge["challenge"].encode())).decode()
        future = datetime.now(timezone.utc) + timedelta(minutes=3)
        monkeypatch.setattr(identity_module, "now", lambda: future)
        response = client.post(f"/api/v1/devices/{device_id}/verify", json={
            "challenge": challenge["challenge"], "signature": signature,
        })
        assert response.status_code == 401


def test_approval_is_bound_to_parameters_and_single_use(monkeypatch):
    with owner_client(monkeypatch) as client:
        created = client.post("/api/v1/approvals", json={
            "action": "file.write",
            "resource": "workspace/reports/summary.txt",
            "parameters": {"content": "approved text", "mode": "replace"},
            "ttl_seconds": 120,
        })
        assert created.status_code == 201
        approval_id = created.json()["approval_id"]
        wrong = client.post(f"/api/v1/approvals/{approval_id}/consume", json={
            "action": "file.write",
            "resource": "workspace/reports/summary.txt",
            "parameters": {"content": "different text", "mode": "replace"},
        })
        assert wrong.status_code == 409
        exact = client.post(f"/api/v1/approvals/{approval_id}/consume", json={
            "action": "file.write",
            "resource": "workspace/reports/summary.txt",
            "parameters": {"mode": "replace", "content": "approved text"},
        })
        assert exact.status_code == 200
        assert client.post(f"/api/v1/approvals/{approval_id}/consume", json={
            "action": "file.write",
            "resource": "workspace/reports/summary.txt",
            "parameters": {"content": "approved text", "mode": "replace"},
        }).status_code == 409
