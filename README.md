# 📼 Cassette AI: The Cassette-Player (V3 Web UI)

A fast, modular, local RAG system with hot-swappable "tapes" of knowledge. Powered by ChromaDB, a universal LLM router (Ollama, OpenAI, Anthropic, Groq, Gemini), and a React + FastAPI web interface.

## Quick Start

### Docker (Recommended)

```bash
docker compose up --build
```

Open **http://localhost:5173**. Requires Docker and Ollama running on the host.

### Local Development

```bash
# Backend
cd backend && uv sync

# Frontend
cd frontend && npm install

# Run both (recommended)
make dev
```

`make dev` starts both servers, waits for the health check, auto-configures the provider, and ingests documents from `raw_data/` if present. Ctrl-C shuts everything down.

```bash
# Override defaults
make dev PROVIDER=gemini MODEL=gemini-2.5-flash TAPE=research DATA_DIR=/path/to/docs
```

### CLI Only

```bash
cd backend && uv run cassette
```

## First Boot (Web UI)

1. Settings modal auto-opens — select a provider and model.
2. Click **Create Tape** in the sidebar to upload `.txt`, `.pdf`, `.md` files.
3. Start chatting. Toggle **Omni-Search** to query across all tapes at once.

## Features

- **Multi-Provider LLM Support** — Ollama, OpenAI, Anthropic, Groq, and Gemini, switchable at runtime
- **Drag-and-Drop Upload** — create tapes by uploading `.txt`, `.pdf`, `.md` files directly from the browser
- **Omni-Search** — federated retrieval across all tapes simultaneously
- **HyDE** — hypothetical document embeddings for smarter semantic retrieval
- **Neural Re-Ranking** — cross-encoder re-ranking via sentence-transformers (toggleable)
- **Hierarchical RAG** — document and tape-level summaries for broad queries, child chunks for precise ones
- **True Sync** — MD5-based change detection with automatic pruning and dead letter queue
- **RAGAS Evaluation** — web-triggered scientific scoring (faithfulness, relevancy, precision)
- **Inline Citations** — every answer cites source file and page number
- **Markdown Rendering** — GitHub-flavored markdown with syntax-highlighted code blocks
- **100% Offline by Default** — all data stays local with Ollama; cloud providers are opt-in

## Architecture

| Engine | Role |
|--------|------|
| **CassetteRecorder** | Ingestion — parallel parsing, parent/child chunking, hierarchical summaries, MD5-based sync |
| **CassettePlayer** | Retrieval — ANN search, cross-encoder re-ranking, HyDE, omni-search, intent classification |
| **CassetteSynthesizer** | Generation — multi-provider LLM routing, inline citations, query rewriting, dynamic context windows |
| **CassetteEngine** | Orchestrator — FastAPI server, background ingestion, runtime provider switching, graceful shutdown |
| **CassetteEvaluator** | Testing — RAGAS scoring (faithfulness, relevancy, precision), web-triggered, stored in SQLite |

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/status` | System status and hardware info |
| `GET` | `/api/tapes` | List all tapes |
| `POST` | `/api/tapes/{id}/upload` | Upload files to a tape (202) |
| `POST` | `/api/tapes/{id}/toggle` | Toggle tape on/off |
| `GET` | `/api/tapes/{id}/status` | Poll ingestion status |
| `POST` | `/api/tapes/{id}/evaluate` | Trigger RAGAS evaluation (202) |
| `GET` | `/api/tapes/{id}/evaluation` | Fetch evaluation scores |
| `GET` | `/api/providers` | List providers and models |
| `POST` | `/api/providers` | Switch provider/model |
| `POST` | `/api/ask` | Query the RAG pipeline |

Swagger docs at **http://localhost:8000/docs**.

## Configuration

API keys are resolved in order: environment variables → project `.env` → `~/.config/cassette-ai/config`.

Defaults to **100% offline** using local Ollama. No data leaves your machine unless you select a cloud provider.

## Make Targets

| Target | Description |
|--------|-------------|
| `make dev` | Start everything with auto-setup |
| `make init` | Re-run provider + tape setup |
| `make stop` | Kill processes on ports 8000/5173 |
| `make clean` | Stop + remove cache artifacts |
| `make clean-sys` | Kill all uvicorn/vite + purge semaphores |
