import json
from contextlib import contextmanager

from fastapi.testclient import TestClient

import app.ai_orchestrator as ai_module
from app.config import settings
from app.database import Base, engine
from app.main import app


@contextmanager
def owner_client(monkeypatch):
    monkeypatch.setattr(settings, "owner_bootstrap_key", "knowledge-test-secret")
    monkeypatch.setattr(settings, "session_cookie_secure", False)
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/bootstrap", json={
            "bootstrap_key": "knowledge-test-secret", "username": "owner",
            "password": "long-test-password-123",
        })
        assert response.status_code == 201
        yield client


def setup_function():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def test_knowledge_create_search_update_and_archive(monkeypatch):
    with owner_client(monkeypatch) as client:
        created = client.post("/api/v1/knowledge", json={
            "title": "Agent lease recovery decision",
            "content": "Keep retry policy bounded and preserve device binding.",
            "kind": "decision", "category": "engineering",
            "tags": ["agent", "recovery"], "ai_context": True,
        })
        assert created.status_code == 201
        item = created.json()
        assert item["ai_context"] is True
        found = client.get("/api/v1/knowledge", params={"q": "device binding"})
        assert found.status_code == 200
        assert [x["id"] for x in found.json()] == [item["id"]]
        updated = client.patch(f"/api/v1/knowledge/{item['id']}", json={
            "status": "archived", "ai_context": False,
        })
        assert updated.status_code == 200
        assert client.get("/api/v1/knowledge").json() == []
        assert len(client.get("/api/v1/knowledge", params={"status": "all"}).json()) == 1


def test_knowledge_rejects_invalid_kind_and_unknown_fields(monkeypatch):
    with owner_client(monkeypatch) as client:
        response = client.post("/api/v1/knowledge", json={
            "title": "Invalid entry", "content": "Some content",
            "kind": "unrestricted", "unexpected": "field",
        })
        assert response.status_code == 422


def test_ai_knowledge_search_excludes_items_without_explicit_consent(monkeypatch):
    with owner_client(monkeypatch) as client:
        allowed = client.post("/api/v1/knowledge", json={
            "title": "Approved agent retry context",
            "content": "Use bounded retry and preserve signed device identity.",
            "kind": "runbook", "category": "engineering", "ai_context": True,
        }).json()
        private = client.post("/api/v1/knowledge", json={
            "title": "Private operator note",
            "content": "Do not expose this internal note to AI context.",
            "kind": "note", "category": "security", "ai_context": False,
        }).json()
        class FakeProvider:
            model = "test-model"
            def __init__(self):
                self.calls = []
            def chat(self, messages, use_tools):
                self.calls.append(messages)
                if len(self.calls) == 1:
                    return {"content": None, "tool_calls": [{
                        "id": "knowledge-call", "type": "function",
                        "function": {"name": "knowledge.search", "arguments": json.dumps({"query": "agent retry"})},
                    }]}
                return {"content": "I found the approved runbook.", "tool_calls": []}
        fake = FakeProvider()
        monkeypatch.setattr(ai_module, "provider", lambda: fake)
        response = client.post("/api/v1/ai/chat", json={
            "messages": [{"role": "user", "content": "Find the agent retry context."}],
            "use_tools": True,
        })
        assert response.status_code == 200
        tool_messages = [m for m in fake.calls[1] if m.get("role") == "tool"]
        assert len(tool_messages) == 1
        payload = json.loads(tool_messages[0]["content"])
        assert [x["id"] for x in payload["items"]] == [allowed["id"]]
        assert private["id"] not in tool_messages[0]["content"]



def test_ai_knowledge_search_rejects_malformed_category_without_server_error(monkeypatch):
    class FakeProvider:
        model = "test-model"
        def chat(self, messages, use_tools):
            if not any(message.get("role") == "tool" for message in messages):
                return {"content": None, "tool_calls": [{
                    "id": "malformed-category", "type": "function",
                    "function": {"name": "knowledge.search", "arguments": json.dumps({
                        "query": "agent", "category": []
                    })},
                }]}
            return {"content": "The category filter was rejected.", "tool_calls": []}
    monkeypatch.setattr(ai_module, "provider", lambda: FakeProvider())
    with owner_client(monkeypatch) as client:
        response = client.post("/api/v1/ai/chat", json={
            "messages": [{"role": "user", "content": "Search knowledge."}],
            "use_tools": True,
        })
        assert response.status_code == 200
        assert response.json()["tool_activity"] == [
            {"tool": "knowledge.search", "decision": "rejected"}
        ]
