"""FastAPI server implementing the Cassette AI API contract."""

import asyncio
import logging
import os
import signal
import warnings
from contextlib import asynccontextmanager

# Suppress leaked semaphore warning from ProcessPoolExecutor on shutdown.
os.environ["PYTHONWARNINGS"] = "ignore::UserWarning:multiprocessing.resource_tracker"
warnings.filterwarnings("ignore", category=UserWarning, module="multiprocessing.resource_tracker")

# Pre-flight: kill zombies and clean semaphores before any imports touch the port
from preflight import perform_cleanup
perform_cleanup()

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from cassette_core import CassetteEngine
from database import engine as db_engine, init_db
from models import (
    AskRequest,
    AskResponse,
    ApiError,
    EvaluationResponse,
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
from storage_provider import LocalStorageProvider

logger = logging.getLogger("CassetteAI")

storage = LocalStorageProvider()
engine = CassetteEngine()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup ──
    init_db()
    logger.info("Cassette AI server started.")

    # Register signal handlers for immediate graceful shutdown
    # Guarded: signal handlers can only be set in the main thread
    try:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, lambda s=sig: asyncio.create_task(_shutdown(s, loop)))
    except (RuntimeError, NotImplementedError):
        pass  # test context or Windows — skip signal registration

    yield

    # ── Shutdown ──
    logger.info("Shutting down — releasing resources...")

    # Dispose SQLAlchemy connection pool
    db_engine.dispose()

    # Release the Cross-Encoder reranker model and CUDA/MPS memory
    if engine.player and engine.player.reranker is not None:
        del engine.player.reranker
        engine.player.reranker = None

    # Release synthesizer client
    if engine.synthesizer:
        engine.synthesizer.client = None

    # Flush pending async tasks
    await asyncio.sleep(0.1)

    logger.info("Cleanup complete.")


async def _shutdown(sig: signal.Signals, loop: asyncio.AbstractEventLoop):
    """Handle SIGINT/SIGTERM by cancelling all running tasks."""
    logger.info(f"Received {sig.name} — initiating shutdown...")
    tasks = [t for t in asyncio.all_tasks(loop) if t is not asyncio.current_task()]
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    loop.stop()


limiter = Limiter(key_func=get_remote_address)

app = FastAPI(title="Cassette AI", version="0.3.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, lambda req, exc: JSONResponse(
    status_code=429,
    content={"code": "RATE_LIMITED", "message": "Too many requests. Please slow down."},
))

_default_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
_cors_origins = os.environ.get("CORS_ORIGINS", "").split(",") if os.environ.get("CORS_ORIGINS") else _default_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    import time
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = (time.perf_counter() - start) * 1000
    logger.info(f"{request.method} {request.url.path} → {response.status_code} ({elapsed:.0f}ms)")
    return response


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

    from pathlib import Path

    data_path = Path(request.data_dir)
    if not data_path.exists():
        raise HTTPException(
            status_code=400,
            detail={"code": "DIR_NOT_FOUND", "message": f"Directory '{request.data_dir}' not found on server"},
        )

    engine.create_ingestion_task(tape_name)

    asyncio.get_event_loop().create_task(
        asyncio.to_thread(engine.ingest_directory, tape_name, request.data_dir)
    )

    return {
        "status": "ingesting",
        "message": f"Tape '{tape_name}' creation started in background",
        "tape_id": tape_name,
    }


MAX_UPLOAD_SIZE = 50 * 1024 * 1024  # 50 MB per file


@app.post(
    "/api/tapes/{tape_id}/upload",
    response_model=IngestionStatusResponse,
    status_code=202,
)
@limiter.limit("5/minute")
async def upload_to_tape(request: Request, tape_id: str, files: list[UploadFile]):
    """Upload files and ingest them into a tape. Non-blocking."""
    if not files:
        raise HTTPException(status_code=400, detail={"code": "NO_FILES", "message": "No files provided"})

    engine.create_ingestion_task(tape_id)

    for upload in files:
        content = await upload.read()
        if len(content) > MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=413,
                detail={"code": "FILE_TOO_LARGE", "message": f"File '{upload.filename}' exceeds 50MB limit"},
            )
        storage.save_upload(tape_id, upload.filename, content)

    upload_dir = str(storage.get_tape_dir(tape_id))

    async def _ingest_and_cleanup():
        try:
            await asyncio.to_thread(engine.ingest_files, tape_id, upload_dir)
        finally:
            storage.cleanup(tape_id)

    asyncio.get_event_loop().create_task(_ingest_and_cleanup())

    return {
        "status": "ingesting",
        "message": f"Uploading {len(files)} file(s) to tape '{tape_id}' in background",
        "tape_id": tape_id,
    }


# ── Tape Deletion ──


@app.delete(
    "/api/tapes/{tape_id}",
    responses={404: {"model": ApiError}},
)
async def delete_tape(tape_id: str):
    """Delete a tape and all its indexed data from ChromaDB."""
    deleted = engine.delete_tape(tape_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail={"code": "TAPE_NOT_FOUND", "message": f"Tape '{tape_id}' not found"},
        )
    return {"status": "deleted", "message": f"Tape '{tape_id}' deleted", "tape_id": tape_id}


# ── Tape Re-ingestion (Background) ──


@app.post(
    "/api/tapes/{tape_id}/reingest",
    response_model=IngestionStatusResponse,
    status_code=202,
    responses={404: {"model": ApiError}},
)
async def reingest_tape(tape_id: str, files: list[UploadFile]):
    """Delete existing tape data, upload new files, and re-ingest. Non-blocking."""
    if not files:
        raise HTTPException(status_code=400, detail={"code": "NO_FILES", "message": "No files provided"})

    # Delete existing data first
    engine.delete_tape(tape_id)

    engine.create_ingestion_task(tape_id)

    for upload in files:
        content = await upload.read()
        storage.save_upload(tape_id, upload.filename, content)

    upload_dir = str(storage.get_tape_dir(tape_id))

    async def _ingest_and_cleanup():
        try:
            await asyncio.to_thread(engine.ingest_files, tape_id, upload_dir)
        finally:
            storage.cleanup(tape_id)

    asyncio.get_event_loop().create_task(_ingest_and_cleanup())

    return {
        "status": "ingesting",
        "message": f"Re-ingesting tape '{tape_id}' with {len(files)} file(s) in background",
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


# ── Evaluation ──


@app.post(
    "/api/tapes/{tape_id}/evaluate",
    response_model=IngestionStatusResponse,
    status_code=202,
    responses={404: {"model": ApiError}},
)
async def evaluate_tape(tape_id: str):
    """Trigger RAGAS evaluation for a tape. Non-blocking."""
    if tape_id not in engine.tape_toggle:
        raise HTTPException(
            status_code=404,
            detail={"code": "TAPE_NOT_FOUND", "message": f"Tape '{tape_id}' not found"},
        )

    engine.start_evaluation(tape_id)

    asyncio.get_event_loop().create_task(
        asyncio.to_thread(engine.run_evaluation, tape_id)
    )

    return {
        "status": "running",
        "message": f"RAGAS evaluation started for tape '{tape_id}'",
        "tape_id": tape_id,
    }


@app.get(
    "/api/tapes/{tape_id}/evaluation",
    response_model=EvaluationResponse,
    responses={404: {"model": ApiError}},
)
async def get_evaluation(tape_id: str):
    result = engine.get_evaluation(tape_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "NO_EVALUATION", "message": f"No evaluation found for tape '{tape_id}'"},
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
@limiter.limit("30/minute")
async def ask(request: Request, body: AskRequest):  # noqa: request required by slowapi
    history = None
    if body.chat_history:
        history = [{"role": e.role, "content": e.content} for e in body.chat_history]

    result = await asyncio.to_thread(
        engine.generate_response,
        query=body.query,
        tape_ids=body.tape_ids,
        chat_history=history,
        omni_mode=body.omni_mode,
        top_k=body.top_k,
        use_hyde=body.use_hyde,
        use_reranker=body.use_reranker,
        max_tokens=body.max_tokens,
        temperature=body.temperature,
    )
    return result
