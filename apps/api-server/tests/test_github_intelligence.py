import json

import pytest
from contextlib import contextmanager
from fastapi.testclient import TestClient

import app.github_intelligence as github_module
from app.config import settings
from app.main import app
from app.database import Base, engine


from contextlib import contextmanager

@contextmanager
def owner_client(monkeypatch):
    monkeypatch.setattr(settings, "owner_bootstrap_key", "test-bootstrap-secret")
    monkeypatch.setattr(settings, "session_cookie_secure", False)
    with owner_client(monkeypatch) as client:
        response = client.post("/api/v1/auth/bootstrap", json={
            "bootstrap_key": "test-bootstrap-secret", "username": "owner",
            "password": "long-test-password-123",
        })
        assert response.status_code == 201
        yield client

def setup_function():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


class FakeResponse:
    def __init__(self, value):
        self.raw = json.dumps(value).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return self.raw[:limit]


def test_github_status_is_unconfigured_without_server_token(monkeypatch):
    monkeypatch.setattr(settings, "github_token", "")
    with TestClient(app) as client:
        response = client.get("/api/v1/integrations/github/status", headers={"X-API-Key": settings.api_key})
    assert response.status_code == 200
    assert response.json()["configured"] is False


def test_github_status_never_returns_token(monkeypatch):
    monkeypatch.setattr(settings, "github_token", "server-secret")
    monkeypatch.setattr(github_module, "urlopen", lambda request, timeout: FakeResponse({"login": "owner"}))
    with TestClient(app) as client:
        response = client.get("/api/v1/integrations/github/status", headers={"X-API-Key": settings.api_key})
    assert response.status_code == 200
    assert response.json() == {"configured": True, "authenticated": True, "login": "owner"}
    assert "server-secret" not in response.text


def test_repository_list_is_sanitized(monkeypatch):
    monkeypatch.setattr(settings, "github_token", "server-secret")
    monkeypatch.setattr(github_module, "urlopen", lambda request, timeout: FakeResponse([{
        "full_name": "owner/repo", "private": True, "html_url": "https://github.com/owner/repo",
        "description": "A project", "default_branch": "main", "updated_at": "2027-01-01T00:00:00Z",
        "open_issues_count": 3, "permissions": {"admin": True}, "clone_url": "secret-data",
    }]))
    with TestClient(app) as client:
        response = client.get("/api/v1/integrations/github/repositories", headers={"X-API-Key": settings.api_key})
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["full_name"] == "owner/repo"
    assert "permissions" not in item
    assert "clone_url" not in item


def test_repository_path_rejects_traversal(monkeypatch):
    monkeypatch.setattr(settings, "github_token", "server-secret")
    with TestClient(app) as client:
        response = client.get("/api/v1/integrations/github/repositories/../repo/branches",
                              headers={"X-API-Key": settings.api_key})
    assert response.status_code in {404, 422}
