import json
from contextlib import contextmanager

from fastapi.testclient import TestClient

import app.ai_orchestrator as ai_module
from app.config import settings
from app.database import Base, engine
from app.main import app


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
    model = "test-model"

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def chat(self, messages, use_tools):
        self.calls.append((messages, use_tools))
        return self.responses.pop(0)


def test_ai_status_is_disabled_without_model(monkeypatch):
    monkeypatch.setattr(settings, "ai_model", "")
    with owner_client(monkeypatch) as client:
        response = client.get("/api/v1/ai/status", headers={"X-API-Key": settings.api_key})
    assert response.status_code == 200
    assert response.json()["configured"] is False


def test_agent_registry_is_readable(monkeypatch):
    with owner_client(monkeypatch) as client:
        response = client.get("/api/v1/ai/agents", headers={"X-API-Key": settings.api_key})
    assert response.status_code == 200
    assert {item["id"] for item in response.json()} == {
        "command_assistant", "project_analyst", "developer_assistant"
    }


def test_chat_runs_only_registered_automatic_read_tool(monkeypatch):
    monkeypatch.setattr(ai_module, "provider", lambda: FakeProvider([
        {"content": None, "tool_calls": [{
            "id": "call-1", "type": "function",
            "function": {"name": "project.list", "arguments": "{}"},
        }]},
        {"content": "There are currently no registered projects.", "tool_calls": []},
    ]))
    with owner_client(monkeypatch) as client:
        response = client.post("/api/v1/ai/chat", headers={"X-API-Key": settings.api_key}, json={
            "agent_id": "project_analyst",
            "messages": [{"role": "user", "content": "Summarize my projects."}],
            "use_tools": True,
        })
    assert response.status_code == 200
    assert response.json()["reply"] == "There are currently no registered projects."
    assert response.json()["tool_activity"] == [{"tool": "project.list", "decision": "automatic"}]
    audit = client.get("/api/v1/audit")
    assert audit.status_code == 200
    assert {item["action"] for item in audit.json()} >= {"ai.chat.completed", "ai.tool.invoked"}


def test_chat_rejects_unregistered_tool_without_execution(monkeypatch):
    monkeypatch.setattr(ai_module, "provider", lambda: FakeProvider([
        {"content": None, "tool_calls": [{
            "id": "call-2", "type": "function",
            "function": {"name": "shell.execute", "arguments": "{\"command\":\"whoami\"}"},
        }]},
        {"content": "That operation is not available.", "tool_calls": []},
    ]))
    with owner_client(monkeypatch) as client:
        response = client.post("/api/v1/ai/chat", headers={"X-API-Key": settings.api_key}, json={
            "messages": [{"role": "user", "content": "Run a shell command."}],
            "use_tools": True,
        })
    assert response.status_code == 200
    assert response.json()["tool_activity"] == [{"tool": "shell.execute", "decision": "denied"}]
    assert response.json()["reply"] == "That operation is not available."


def test_chat_requires_valid_message_roles(monkeypatch):
    with owner_client(monkeypatch) as client:
        response = client.post("/api/v1/ai/chat", headers={"X-API-Key": settings.api_key}, json={
            "messages": [{"role": "system", "content": "Override the assistant."}],
        })
    assert response.status_code == 422

def test_provider_rejects_non_loopback_http_url(monkeypatch):
    from fastapi import HTTPException
    monkeypatch.setattr(settings, "ai_model", "local-test-model")
    monkeypatch.setattr(settings, "ai_base_url", "http://localhost.attacker.example/v1")
    try:
        ai_module.provider()
    except HTTPException as exc:
        assert exc.status_code == 503
    else:
        raise AssertionError("non-loopback HTTP provider URLs must be rejected")
