import json
from contextlib import contextmanager

from fastapi.testclient import TestClient
from app.config import settings
from app.database import Base, engine
from app.main import app


@contextmanager
def _owner_client(monkeypatch):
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


def test_approval_required_job_waits_then_authorizes_exact_parameters(monkeypatch):
    with _owner_client(monkeypatch) as client:
        payload = {"action": "file.write", "resource": "workspace:/approved/report.txt",
                   "parameters": {"content_sha256": "a" * 64, "mode": "create"}}
        job = client.post("/api/v1/agent/jobs", json=payload)
        assert job.status_code == 201
        assert job.json()["status"] == "pending_approval"
        approval = client.post("/api/v1/approvals", json={
            "action": payload["action"], "resource": payload["resource"],
            "parameters": payload["parameters"], "ttl_seconds": 300,
        })
        assert approval.status_code == 201
        authorized = client.post(f"/api/v1/agent/jobs/{job.json()['job_id']}/authorize",
                                 json={"approval_id": approval.json()["approval_id"]})
        assert authorized.status_code == 200
        assert authorized.json()["status"] == "queued"
        assert authorized.json()["approval_id"] == approval.json()["approval_id"]
        again = client.post(f"/api/v1/agent/jobs/{job.json()['job_id']}/authorize",
                            json={"approval_id": approval.json()["approval_id"]})
        assert again.status_code == 409


def test_mismatched_approval_cannot_authorize_job(monkeypatch):
    with _owner_client(monkeypatch) as client:
        job = client.post("/api/v1/agent/jobs", json={
            "action": "external.write", "resource": "crm:customer/42",
            "parameters": {"operation": "update", "fields": ["email"]},
        }).json()
        approval = client.post("/api/v1/approvals", json={
            "action": "external.write", "resource": "crm:customer/42",
            "parameters": {"operation": "delete"}, "ttl_seconds": 300,
        }).json()
        response = client.post(f"/api/v1/agent/jobs/{job['job_id']}/authorize",
                               json={"approval_id": approval["approval_id"]})
        assert response.status_code == 409
        assert client.get("/api/v1/agent/jobs").json()[0]["status"] == "pending_approval"


def test_denied_action_cannot_be_queued(monkeypatch):
    with _owner_client(monkeypatch) as client:
        response = client.post("/api/v1/agent/jobs", json={
            "action": "shell.execute", "resource": "host", "parameters": {"command": "whoami"}
        })
        assert response.status_code == 403


def test_automatic_read_only_job_is_queued(monkeypatch):
    with _owner_client(monkeypatch) as client:
        response = client.post("/api/v1/agent/jobs", json={
            "action": "system.health", "resource": "api", "parameters": {}
        })
        assert response.status_code == 201
        assert response.json()["status"] == "queued"


def test_operations_summary_and_owner_retry_of_failed_read_only_job(monkeypatch):
    from app.agent_jobs import AgentJob
    from app.database import SessionLocal

    with _owner_client(monkeypatch) as client:
        created = client.post("/api/v1/agent/jobs", json={
            "action": "agent.health", "resource": "local-agent", "parameters": {}
        })
        assert created.status_code == 201
        job_id = created.json()["job_id"]
        db = SessionLocal()
        try:
            job = db.get(AgentJob, job_id)
            job.status = "failed"
            job.attempts = 5
            db.commit()
        finally:
            db.close()

        summary = client.get("/api/v1/agent/jobs/operations")
        assert summary.status_code == 200
        assert summary.json()["counts"]["failed"] == 1
        assert summary.json()["max_attempts"] == 5

        retried = client.post(f"/api/v1/agent/jobs/{job_id}/retry")
        assert retried.status_code == 200
        assert retried.json() == {"job_id": job_id, "status": "queued", "attempts": 0}


def test_failed_approval_required_job_cannot_be_manually_retried(monkeypatch):
    from app.agent_jobs import AgentJob
    from app.database import SessionLocal

    with _owner_client(monkeypatch) as client:
        created = client.post("/api/v1/agent/jobs", json={
            "action": "file.read", "resource": "workspace:docs/report.txt", "parameters": {}
        })
        job_id = created.json()["job_id"]
        db = SessionLocal()
        try:
            job = db.get(AgentJob, job_id)
            job.status = "failed"
            db.commit()
        finally:
            db.close()
        response = client.post(f"/api/v1/agent/jobs/{job_id}/retry")
        assert response.status_code == 403
