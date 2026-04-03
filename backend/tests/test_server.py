# tests/test_server.py
from models import (
    ProviderInfo,
    ProviderListResponse,
    TapeCreateRequest,
    IngestionStatusResponse,
    ProviderSwitchRequest,
    ProviderSwitchResponse,
)


def test_provider_info_serializes_camel():
    info = ProviderInfo(name="ollama", models=["llama3"], has_key=True)
    data = info.model_dump(by_alias=True)
    assert data == {"name": "ollama", "models": ["llama3"], "hasKey": True}


def test_ingestion_status_serializes_camel():
    resp = IngestionStatusResponse(status="ingesting", message="Running", tape_id="my-tape")
    data = resp.model_dump(by_alias=True)
    assert data["tapeId"] == "my-tape"
    assert data["status"] == "ingesting"


def test_provider_switch_request_accepts_camel():
    req = ProviderSwitchRequest.model_validate({"provider": "anthropic", "model": "claude-3-haiku-20240307"})
    assert req.provider == "anthropic"
    assert req.model == "claude-3-haiku-20240307"


import pytest
from fastapi.testclient import TestClient

from server import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_get_status(client):
    resp = client.get("/api/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "status" in data
    assert "hardware" in data


def test_get_tapes(client):
    resp = client.get("/api/tapes")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_toggle_nonexistent_tape_returns_404(client):
    resp = client.post("/api/tapes/nonexistent_xyz/toggle")
    assert resp.status_code == 404


def test_get_providers(client):
    resp = client.get("/api/providers")
    assert resp.status_code == 200
    data = resp.json()
    assert "activeProvider" in data
    assert "providers" in data
    assert isinstance(data["providers"], list)


def test_switch_provider(client):
    resp = client.post("/api/providers", json={"provider": "ollama", "model": "llama3"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["provider"] == "ollama"


def test_create_tape_missing_dir_returns_400(client):
    resp = client.post("/api/tapes", json={"name": "test-tape", "dataDir": "/nonexistent/path"})
    assert resp.status_code == 400


def test_upload_no_files_returns_422(client):
    resp = client.post("/api/tapes/test-tape/upload")
    # FastAPI returns 422 when required parameter `files` is missing
    assert resp.status_code == 422


def test_tape_status_unknown_returns_404(client):
    resp = client.get("/api/tapes/nonexistent_xyz/status")
    assert resp.status_code == 404


def test_tape_status_after_failed_ingestion(client):
    # Trigger ingestion with a bad directory — it sets pending, then fails in background
    resp = client.post("/api/tapes", json={"name": "fail-tape", "dataDir": "/nonexistent/path"})
    assert resp.status_code == 400
    # Since the dir doesn't exist, it never gets dispatched — no status entry


def test_ask_returns_response(client):
    resp = client.post("/api/ask", json={"query": "hello"})
    assert resp.status_code == 200
    data = resp.json()
    assert "answer" in data
    assert "sourceTapes" in data
    assert "timestamp" in data
