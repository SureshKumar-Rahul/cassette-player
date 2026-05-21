# Cassette AI

A local RAG system with a web UI. You load documents into "tapes" (knowledge bases) and query them with an LLM. Defaults to fully offline through Ollama. Cloud providers (OpenAI, Anthropic, Groq, Gemini) are opt-in and hot-swappable at runtime.

![Cassette AI chat interface](docs/screenshots/chat.png)

## Stack

- Frontend: React 19, Vite, Tailwind CSS 4
- Backend: Python 3.11, FastAPI, Uvicorn
- Vectors: ChromaDB (embedded, persistent)
- Metadata: SQLite via SQLModel
- Embeddings: Sentence-Transformers
- Re-ranking: Cross-Encoder
- Doc parsing: PyMuPDF4LLM, LangChain splitters
- Evaluation: RAGAS
- Infra: Docker Compose, Nginx
- Packaging: `uv` (backend), npm (frontend)

## What's interesting about it

- Hierarchical chunking with parent and child chunks plus document and tape-level summaries. The retrieval layer routes broad questions to summaries and precise questions to child chunks.
- HyDE for retrieval. The model writes a hypothetical answer first, then we embed that instead of the raw query.
- Cross-encoder re-ranking on top of ANN search.
- Omni-Search runs federated retrieval across every loaded tape at once.
- MD5-based incremental sync. Re-ingestion only touches files that actually changed, with a dead-letter queue for chunks that fail.
- RAGAS scoring built into the UI: faithfulness, answer relevancy, context precision. Results are stored in SQLite.
- Providers are hot-swappable. You can switch from Ollama to Gemini mid-session without restarting.

## Architecture

Four engines orchestrated by `CassetteEngine`:

- `CassetteRecorder` parses PDFs and text, runs parent/child chunking and summary generation, then embeds and writes to ChromaDB. Concurrent via `ProcessPoolExecutor`.
- `CassettePlayer` handles retrieval: ANN search, optional HyDE, cross-encoder re-ranking, intent classification.
- `CassetteSynthesizer` does query rewriting, provider routing, context assembly, and citation insertion.
- `CassetteEvaluator` runs RAGAS and persists results to SQLite.

![Tape sidebar and upload flow](docs/screenshots/tapes.png)

## Quick start

Docker:

```bash
docker compose up --build
```

Open http://localhost:5173. Docker and Ollama need to be running on the host.

Local dev:

```bash
cd backend && uv sync
cd frontend && npm install
make dev
```

`make dev` starts both servers, waits on the backend health check, configures the provider, and ingests anything found in `raw_data/`. Ctrl-C tears it down.

Override the defaults:

```bash
make dev PROVIDER=gemini MODEL=gemini-2.5-flash TAPE=research DATA_DIR=/path/to/docs
```

CLI only:

```bash
cd backend && uv run cassette
```

## First boot

1. The settings modal opens automatically. Pick a provider and model.
2. Click Create Tape in the sidebar and upload `.txt`, `.pdf`, or `.md` files.
3. Start chatting. Toggle Omni-Search to query across every tape at once.

![Provider settings modal](docs/screenshots/settings.png)

## API

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET    | `/api/status` | System health and hardware info |
| GET    | `/api/tapes` | List tapes |
| POST   | `/api/tapes/{id}/upload` | Upload files to a tape (returns 202) |
| POST   | `/api/tapes/{id}/toggle` | Enable or disable a tape |
| GET    | `/api/tapes/{id}/status` | Poll ingestion status |
| POST   | `/api/tapes/{id}/evaluate` | Run RAGAS evaluation (returns 202) |
| GET    | `/api/tapes/{id}/evaluation` | Fetch scores |
| GET    | `/api/providers` | List providers and models |
| POST   | `/api/providers` | Switch provider or model |
| POST   | `/api/ask` | Query the RAG pipeline |

Swagger UI at http://localhost:8000/docs.

![RAGAS evaluation results](docs/screenshots/evaluation.png)

## Configuration

API keys resolve in this order: environment variables, then project `.env`, then `~/.config/cassette-ai/config`. With Ollama selected, nothing leaves the machine.

## Make targets

| Target | What it does |
|--------|--------------|
| `make dev` | Start everything with auto-setup |
| `make init` | Re-run provider and tape setup |
| `make stop` | Kill processes on ports 8000 and 5173 |
| `make clean` | Stop and remove cache artifacts |
| `make clean-sys` | Kill all uvicorn and vite processes, purge semaphores |
