from fastapi.testclient import TestClient

from app.agent_policy import evaluate_action
from app.config import settings
from app.main import app


def test_policy_automatic_read_action():
    assert evaluate_action("project.list").decision == "automatic"


def test_policy_requires_approval_for_writes():
    assert evaluate_action("file.write").decision == "approval_required"
    assert evaluate_action("deployment.run").decision == "approval_required"


def test_policy_denies_dangerous_and_unknown_actions():
    assert evaluate_action("shell.execute").decision == "denied"
    assert evaluate_action("secret.modify").decision == "denied"
    assert evaluate_action("unregistered.action").decision == "denied"


def test_policy_endpoint_requires_api_key():
    with TestClient(app) as client:
        response = client.get("/api/v1/agent/policies")
    assert response.status_code == 401


def test_policy_evaluation_endpoint():
    with TestClient(app) as client:
        response = client.post("/api/v1/agent/policies/evaluate", json={"action": "deployment.run", "resource": "production"}, headers={"X-API-Key": settings.api_key})
    assert response.status_code == 200
    assert response.json()["decision"] == "approval_required"
