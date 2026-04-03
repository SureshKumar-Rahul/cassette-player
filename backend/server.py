"""FastAPI server implementing the Cassette AI API contract."""

import asyncio
import logging
import shutil
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from cassette_core import CassetteEngine
from models import (
    AskRequest,
    AskResponse,
    ApiError,
    IngestionStatusResponse,
    ProviderListResponse,
    ProviderSwitchRequest,
    ProviderSwitchResponse,
    SystemStatusResponse,
    TapeCreateRequest,
    TapeModuleResponse,
    TapeStatusResponse,
    TapeToggleResponse,
)

logger = logging.getLogger("CassetteAI")

app = FastAPI(title="Cassette AI", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

engine = CassetteEngine()


# ── System ──


@app.get("/api/status", response_model=SystemStatusResponse)
async def get_status():
    return engine.get_status()


# ── Tapes ──


@app.get("/api/tapes", response_model=list[TapeModuleResponse])
async def get_tapes():
    return engine.get_tapes()


@app.post(
    "/api/tapes/{tape_id}/toggle",
    response_model=TapeToggleResponse,
    responses={404: {"model": ApiError}},
)
async def toggle_tape(tape_id: str):
    result = engine.toggle_tape(tape_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "TAPE_NOT_FOUND", "message": f"Tape '{tape_id}' not found"},
        )
    return result


# ── Tape Ingestion (Background) ──


@app.post(
    "/api/tapes",
    response_model=IngestionStatusResponse,
    status_code=202,
)
async def create_tape(request: TapeCreateRequest):
    """Ingest documents from a server-side directory into a new tape. Non-blocking."""
    tape_name = request.name.strip()
    if not tape_name:
        raise HTTPException(status_code=400, detail={"code": "INVALID_NAME", "message": "Tape name cannot be empty"})

    data_path = Path(request.data_dir)
    if not data_path.exists():
        raise HTTPException(
            status_code=400,
            detail={"code": "DIR_NOT_FOUND", "message": f"Directory '{request.data_dir}' not found on server"},
        )

    # Mark as pending before dispatching the background task
    engine.ingestion_tasks[tape_name] = {"status": "pending", "error": None}

    # Run blocking ingestion in a separate thread to avoid event loop starvation.
    # CassetteRecorder uses ProcessPoolExecutor internally, which is safe to call
    # from a thread — the child processes don't share the asyncio event loop.
    asyncio.get_event_loop().create_task(
        asyncio.to_thread(engine.ingest_directory, tape_name, request.data_dir)
    )

    return {
        "status": "ingesting",
        "message": f"Tape '{tape_name}' creation started in background",
        "tape_id": tape_name,
    }


@app.post(
    "/api/tapes/{tape_id}/upload",
    response_model=IngestionStatusResponse,
    status_code=202,
)
async def upload_to_tape(tape_id: str, files: list[UploadFile]):
    """Upload files and ingest them into a tape. Non-blocking."""
    if not files:
        raise HTTPException(status_code=400, detail={"code": "NO_FILES", "message": "No files provided"})

    # Mark as pending before dispatching the background task
    engine.ingestion_tasks[tape_id] = {"status": "pending", "error": None}

    # Write uploaded files to a secure temp directory
    tmp_dir = tempfile.mkdtemp(prefix=f"cassette_{tape_id}_")
    for upload in files:
        dest = Path(tmp_dir) / upload.filename
        with open(dest, "wb") as f:
            shutil.copyfileobj(upload.file, f)

    async def _ingest_and_cleanup():
        try:
            await asyncio.to_thread(engine.ingest_files, tape_id, tmp_dir)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    asyncio.get_event_loop().create_task(_ingest_and_cleanup())

    return {
        "status": "ingesting",
        "message": f"Uploading {len(files)} file(s) to tape '{tape_id}' in background",
        "tape_id": tape_id,
    }


# ── Tape Status ──


@app.get(
    "/api/tapes/{tape_id}/status",
    response_model=TapeStatusResponse,
    responses={404: {"model": ApiError}},
)
async def get_tape_status(tape_id: str):
    result = engine.get_tape_status(tape_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "TAPE_NOT_FOUND", "message": f"Tape '{tape_id}' not found"},
        )
    return result


# ── Providers ──


@app.get("/api/providers", response_model=ProviderListResponse)
async def get_providers():
    return engine.get_providers()


@app.post("/api/providers", response_model=ProviderSwitchResponse)
async def switch_provider(request: ProviderSwitchRequest):
    result = engine.switch_provider(request.provider, request.model)
    return result


# ── Chat / RAG ──


@app.post("/api/ask", response_model=AskResponse)
async def ask(request: AskRequest):
    # Run synchronously but in a thread so the blocking LLM call
    # doesn't freeze the event loop for other concurrent requests.
    history = None
    if request.chat_history:
        history = [{"role": e.role, "content": e.content} for e in request.chat_history]

    result = await asyncio.to_thread(
        engine.generate_response,
        query=request.query,
        tape_ids=request.tape_ids,
        chat_history=history,
    )
    return result
