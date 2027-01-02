import json
from contextlib import contextmanager

from fastapi.testclient import TestClient
from app.config import settings
from app.database import Base, engine, SessionLocal
from app.main import app
from app.agent_jobs import AgentJob
import app.agent_plans as plans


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


def setup_function():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


class FakeProvider:
    def __init__(self, content):
        self.content = content

    def chat(self, messages, use_tools):
        assert use_tools is False
        return {"content": self.content}


def install_plan(monkeypatch):
    monkeypatch.setattr(plans, "provider", lambda: FakeProvider(json.dumps({
        "summary": "Inspect first, then prepare a controlled file update.",
        "steps": [
            {"title": "Check local agent", "description": "Read-only health check.",
             "action": "agent.health", "resource": "local-agent", "parameters": {},
             "dependencies": [], "estimated_minutes": 2, "impact": "low", "risk": "low"},
            {"title": "Prepare report", "description": "Requires separate owner approval.",
             "action": "file.write", "resource": "workspace:/reports/status.txt",
             "parameters": {"mode": "create", "content": "status"},
             "dependencies": [0], "estimated_minutes": 10, "impact": "medium", "risk": "high"},
        ]
    })))


def test_draft_classifies_steps_and_does_not_create_jobs(monkeypatch):
    install_plan(monkeypatch)
    with owner_client(monkeypatch) as client:
        response = client.post("/api/v1/agent/plans/draft", json={"goal": "Prepare a project status report safely."})
        assert response.status_code == 201
        plan = response.json()
        assert plan["status"] == "draft"
        assert [step["policy_decision"] for step in plan["steps"]] == ["automatic", "approval_required"]
        assert client.get("/api/v1/agent/jobs").json() == []


def test_plan_approval_queues_only_first_step_and_gates_dependency(monkeypatch):
    install_plan(monkeypatch)
    with owner_client(monkeypatch) as client:
        plan = client.post("/api/v1/agent/plans/draft", json={"goal": "Prepare a project status report safely."}).json()
        approved = client.post(f"/api/v1/agent/plans/{plan['plan_id']}/approve")
        assert approved.status_code == 200
        steps = approved.json()["steps"]
        assert steps[0]["status"] == "queued"
        assert steps[1]["status"] == "waiting_dependency"
        assert len(client.get("/api/v1/agent/jobs").json()) == 1
        advance = client.post(f"/api/v1/agent/plans/{plan['plan_id']}/advance")
        assert advance.status_code == 200
        assert advance.json()["queued_steps"] == 0

        db = SessionLocal()
        try:
            job = db.get(AgentJob, steps[0]["job_id"])
            job.status = "succeeded"
            db.commit()
        finally:
            db.close()
        advance = client.post(f"/api/v1/agent/plans/{plan['plan_id']}/advance")
        assert advance.status_code == 200
        assert advance.json()["queued_steps"] == 1
        assert advance.json()["plan"]["steps"][1]["status"] == "awaiting_approval"
        jobs = client.get("/api/v1/agent/jobs").json()
        sensitive = next(job for job in jobs if job["action"] == "file.write")
        assert sensitive["status"] == "pending_approval"


def test_denied_actions_are_blocked_even_after_plan_approval(monkeypatch):
    monkeypatch.setattr(plans, "provider", lambda: FakeProvider(json.dumps({
        "summary": "Unsafe request blocked.",
        "steps": [{"title": "Run shell", "description": "Not permitted.",
                   "action": "shell.execute", "resource": "host",
                   "parameters": {}, "dependencies": [], "estimated_minutes": 1,
                   "impact": "high", "risk": "critical"}]
    })))
    with owner_client(monkeypatch) as client:
        plan = client.post("/api/v1/agent/plans/draft", json={"goal": "Run a forbidden shell command for testing."}).json()
        approved = client.post(f"/api/v1/agent/plans/{plan['plan_id']}/approve")
        assert approved.status_code == 200
        assert approved.json()["steps"][0]["status"] == "blocked"
        assert client.get("/api/v1/agent/jobs").json() == []
