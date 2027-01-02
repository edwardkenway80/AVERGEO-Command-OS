from contextlib import contextmanager

from fastapi.testclient import TestClient

from app.agent_policy import evaluate_action
from app.config import settings
from app.database import Base, engine
from app.main import app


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


def test_policy_automatic_read_action():
    assert evaluate_action("project.list").decision == "automatic"


def test_policy_requires_approval_for_writes():
    assert evaluate_action("file.write").decision == "approval_required"
    assert evaluate_action("deployment.run").decision == "approval_required"


def test_policy_denies_dangerous_and_unknown_actions():
    assert evaluate_action("shell.execute").decision == "denied"
    assert evaluate_action("secret.modify").decision == "denied"
    assert evaluate_action("unregistered.action").decision == "denied"


def test_policy_endpoint_requires_owner_session():
    with TestClient(app) as client:
        response = client.get("/api/v1/agent/policies")
    assert response.status_code == 401


def test_policy_evaluation_endpoint(monkeypatch):
    with owner_client(monkeypatch) as client:
        response = client.post("/api/v1/agent/policies/evaluate", json={
            "action": "deployment.run", "resource": "production"
        })
    assert response.status_code == 200
    assert response.json()["decision"] == "approval_required"
