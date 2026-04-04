"""Pydantic models mirroring the frontend TypeScript interfaces in api.ts."""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Base model that serializes Python snake_case fields as camelCase JSON."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )


# ─── System ───


class SystemStatusResponse(CamelModel):
    status: str
    hardware: str
    needs_setup: bool = False
    provider: str | None = None
    model: str | None = None


# ─── Memory / Tapes ───


class TapeModuleResponse(CamelModel):
    id: str
    name: str
    description: str
    is_loaded: bool


class TapeToggleResponse(CamelModel):
    id: str
    is_loaded: bool


# ─── Chat / RAG ───


class ChatHistoryEntry(CamelModel):
    role: str
    content: str


class AskRequest(CamelModel):
    query: str
    tape_ids: list[str] | None = None
    chat_history: list[ChatHistoryEntry] | None = None
    omni_mode: bool = False
    top_k: int = 5
    use_hyde: bool = False
    temperature: float = 0.1
    use_reranker: bool = True
    max_tokens: int = 8192


class AskResponse(CamelModel):
    answer: str
    source_tapes: list[str]
    timestamp: str


# ─── Error ───


class ApiError(CamelModel):
    code: str
    message: str


# ─── Providers ───


class ProviderInfo(CamelModel):
    name: str
    models: list[str]
    has_key: bool


class ProviderListResponse(CamelModel):
    active_provider: str
    active_model: str
    providers: list[ProviderInfo]


class ProviderSwitchRequest(CamelModel):
    provider: str
    model: str | None = None


class ProviderSwitchResponse(CamelModel):
    provider: str
    model: str


# ─── Tape Ingestion ───


class TapeCreateRequest(CamelModel):
    name: str
    data_dir: str


class IngestionStatusResponse(CamelModel):
    status: str
    message: str
    tape_id: str | None = None


class TapeStatusResponse(CamelModel):
    status: str
    error: str | None = None


# ─── Evaluation ───


class EvaluationResponse(CamelModel):
    status: str
    faithfulness: float | None = None
    answer_relevancy: float | None = None
    context_precision: float | None = None
    error: str | None = None
