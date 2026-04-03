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
