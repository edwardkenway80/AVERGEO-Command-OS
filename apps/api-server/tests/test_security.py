from contextlib import contextmanager

from fastapi.testclient import TestClient
from app.main import app
from app.config import settings
from app.database import Base, engine


def setup_function():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


@contextmanager
def owner_client(monkeypatch):
    monkeypatch.setattr(settings, "owner_bootstrap_key", "test-bootstrap-secret")
    monkeypatch.setattr(settings, "session_cookie_secure", False)
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/bootstrap", json={
            "bootstrap_key": "test-bootstrap-secret", "username": "owner",
            "password": "long-test-password-123",
        })
        assert response.status_code == 201
        yield client


def test_business_routes_reject_api_key_without_owner_session():
    with TestClient(app) as client:
        response = client.get("/api/v1/projects", headers={"X-API-Key": settings.api_key})
    assert response.status_code == 401


def test_business_routes_accept_owner_session(monkeypatch):
    with owner_client(monkeypatch) as client:
        response = client.get("/api/v1/projects")
    assert response.status_code == 200


def test_auth_status_reports_bootstrap_state(monkeypatch):
    monkeypatch.setattr(settings, "owner_bootstrap_key", "test-bootstrap-secret")
    with TestClient(app) as client:
        response = client.get("/api/v1/auth/status")
    assert response.status_code == 200
    assert response.json() == {"initialized": False, "bootstrap_enabled": True}


def test_approval_rejects_denied_action(monkeypatch):
    with owner_client(monkeypatch) as client:
        response = client.post("/api/v1/approvals", json={
            "action": "shell.execute", "resource": "host", "parameters": {"command": "id"}
        })
    assert response.status_code == 403


def test_approval_accepts_only_approval_required_action(monkeypatch):
    with owner_client(monkeypatch) as client:
        response = client.post("/api/v1/approvals", json={
            "action": "file.write", "resource": "workspace:/report.txt",
            "parameters": {"content_sha256": "a" * 64}, "ttl_seconds": 120,
        })
    assert response.status_code == 201
