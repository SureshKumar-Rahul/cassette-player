# 📼 Cassette AI: The Cassette-Player (V3 Omni-Engine)

**Cassette AI** is a fast, modular, and local Retrieval-Augmented Generation (RAG) system. It follows a "hot-swappable" memory metaphor, allowing you to create, update, and chat with different "tapes" of knowledge.

Powered by **ChromaDB** for local vector storage and a **Universal API Router** for synthesis, Cassette AI provides both a production-grade **CLI** and a **Web UI** (React + FastAPI) for chatting with your documents.

## 🎯 Aim

The primary goal of Cassette AI is to provide a clean, highly optimized, and modern foundation for local RAG applications. It focuses on:
- **Modularity:** Separation of ingestion ("Recording"), retrieval ("Playback"), and generation ("Synthesis").
- **Living Documents (True Upserts):** Unlike append-only FAISS systems, Cassette AI V3 uses ChromaDB to seamlessly update and overwrite documents as they change, preventing ghost data and hallucinations.
- **Unified Storage:** Vectors and metadata are stored atomically in a single embedded database, ensuring they never fall out of sync.
- **XDG Compliance & Security:** Clean configuration management (`~/.config/cassette-ai/`) and strict path sanitization.

## 📁 Architecture

The system is split into five primary engines:

1.  **`CassetteRecorder` (Ingestion):**
    - Reads `.txt`, `.md`, and `.pdf` files from `raw_data/` (or any custom directory).
    - Features **Parallel Parsing** using `ProcessPoolExecutor` with smart RAM-based worker scaling.
    - **Parent/Child Chunk Strategy:** Embeds small child chunks for precise retrieval, returns full parent chunks for richer context.
    - **Hierarchical Summarization:** Generates document-level and tape-level summaries during ingestion for broad queries.
    - **True Sync:** MD5 hash-based change detection, automatic pruning of deleted files, Dead Letter Queue for failed documents.

2.  **`CassettePlayer` (Retrieval):**
    - Performs Approximate Nearest Neighbor (ANN) searches with precise provenance metadata (Source File & Page Number).
    - **Cross-Encoder Re-Ranking** via sentence-transformers for maximum search precision (toggleable for fast mode).
    - **Omni-Search:** Federated retrieval across all tapes simultaneously with per-tape parallel queries.
    - **HyDE (Hypothetical Document Embeddings):** LLM generates a hypothetical answer to improve semantic retrieval accuracy.
    - **Intent Classification:** Routes queries to hierarchical summaries (broad) or content chunks (specific).

3.  **`CassetteSynthesizer` (Generation):**
    - Universally supports **Ollama, OpenAI, Anthropic, Groq, and Gemini**, or any OpenAI-compatible server.
    - Synthesizes natural language answers with **mandatory inline citations** (`[Source: file | Page: n]`).
    - **Conversational Query Rewriting** for accurate follow-up question handling.
    - **Dynamic Context Windows** with `tiktoken`-based truncation and safety buffers.
    - **Markdown-formatted responses** with structured output (headers, lists, code blocks, bold).

4.  **`CassetteEngine` (Web API Orchestrator):**
    - FastAPI-powered orchestrator bridging the React frontend to the three engines above.
    - Dynamically discovers tapes from ChromaDB at startup (no hardcoded state).
    - Runtime provider/model switching via REST API with dynamic Ollama model discovery.
    - Background ingestion and evaluation via `asyncio.to_thread` with SQLite state persistence.
    - **Idempotent startup:** Pre-flight cleanup kills zombie processes and leaked semaphores before boot.
    - Signal-aware graceful shutdown: disposes DB connections, releases GPU memory, cancels async tasks.

5.  **`CassetteEvaluator` (Scientific Testing):**
    - Integrates with the **RAGAS** framework for mathematical pipeline scoring.
    - **Web-triggered:** Run evaluations from the UI — generates synthetic Q&A pairs from tape content.
    - Scores **Faithfulness**, **Answer Relevancy**, and **Context Precision** (stored in SQLite, survives restarts).
    - Supports all providers as the judge LLM with HuggingFace embeddings fallback.

## 🚀 Quick Start

### 1. Installation

Ensure you have Python 3.11+ and the [uv](https://github.com/astral-sh/uv) package manager installed. For the Web UI, you also need Node.js 18+.

```bash
# Clone the repository
git clone -b v3-web-ui https://github.com/SureshKumar-Rahul/cassette-player.git
cd cassette-player

# ── Backend (CLI + API Server) ──
cd backend
uv sync

# ── Frontend (Web UI) ──
cd ../frontend
npm install
```

#### 🐳 Docker (Alternative)

Run the full stack (FastAPI backend + Nginx frontend) without installing Python or Node locally. Requires Docker and Ollama running on the host.

```bash
docker compose up --build
```

Open **http://localhost:5173**. The frontend (Nginx) proxies `/api/*` to the backend container. Use the Settings gear to select a provider and the sidebar "Create Tape" button to upload documents — no CLI needed.

Ollama is reached via `host.docker.internal`. Data is persisted via bind mounts: `backend/cassette.db`, `backend/data/uploads/`, `backend/cassettes/`, and `backend/.cache/` (HuggingFace model cache).

Docker-specific optimizations:
- `shm_size: 2gb` for RAGAS/pyarrow shared memory requirements
- `TRANSFORMERS_CACHE` volume for persistent Re-Ranker model downloads
- `proxy_*_timeout: 300s` in Nginx for long-running evaluations and HyDE searches
- `tini` as PID 1 in both containers for proper signal handling

### 2. Usage

#### Make (Recommended for Development)

```bash
make dev
```

This single command runs pre-flight checks, kills stale processes, starts both servers, waits for the backend health check, auto-configures the provider, and ingests documents from `raw_data/` if present. Ctrl-C cleanly shuts down everything.

```bash
# Override defaults
make dev PROVIDER=gemini MODEL=gemini-2.5-flash TAPE=research DATA_DIR=/path/to/docs

# Other targets
make init          # Re-run provider + tape setup (servers must be running)
make stop          # Kill processes on ports 8000/5173
make clean         # Stop + remove cache artifacts
make clean-sys     # Nuclear: kill all uvicorn/vite + purge /dev/shm semaphores
```

#### Web UI (Manual)

```bash
# Terminal 1: Start the FastAPI backend
cd backend && uv run uvicorn server:app --reload

# Terminal 2: Start the React frontend
cd frontend && npm run dev
```

Open **http://localhost:5173**. On first boot:
1. The **Settings Modal** auto-opens if no provider is configured — select a provider and model from the dropdown.
2. Click **"Create Tape"** in the sidebar to upload `.txt`, `.pdf`, `.md` files via drag-and-drop.
3. The ingestion polling system shows real-time progress and toasts on completion.
4. Toggle **Omni-Search** in the sidebar to search across all tapes simultaneously.
5. Open Settings to configure **HyDE**, **Neural Re-Ranking**, **Top-K**, and **Max Tokens**.

#### CLI

```bash
cd backend && uv run cassette
```

Cassette AI defaults to **100% Air-Gapped Mode** using your local Ollama instance. No data leaves your machine unless you explicitly opt-in to a cloud provider.

API keys are managed via three tiers (highest priority first):
1. System environment variables (`export OPENAI_API_KEY=...`)
2. Project `.env` file
3. Global config at `~/.config/cassette-ai/config` (auto-prompted on first use, `600` permissions)

```bash
# Advanced CLI
cassette --play --omni                         # Omni-Search across all tapes
cassette --play --hyde                         # HyDE for smarter retrieval
cassette --play --fast                         # Disable Re-Ranker for instant results
cassette --play --top-k 10 --max-tokens 16000  # Tune retrieval depth and context window
cassette --evaluate tests.json --provider groq  # RAGAS evaluation
cassette --vacuum                              # Reclaim SSD space from deleted chunks
```

## 🌐 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/status` | System status (Active/Offline) and hardware info |
| `GET` | `/api/tapes` | List all tapes with chunk counts and toggle state |
| `POST` | `/api/tapes` | Create a tape from a server-side directory (202, background) |
| `POST` | `/api/tapes/{id}/upload` | Upload files to a tape (202, background) |
| `POST` | `/api/tapes/{id}/toggle` | Toggle a tape on/off for retrieval |
| `GET` | `/api/tapes/{id}/status` | Poll ingestion status (pending/ingesting/ready/failed) |
| `POST` | `/api/tapes/{id}/evaluate` | Trigger RAGAS evaluation (202, background) |
| `GET` | `/api/tapes/{id}/evaluation` | Fetch evaluation scores |
| `GET` | `/api/providers` | List providers with installed models and key status |
| `POST` | `/api/providers` | Switch active provider and model |
| `POST` | `/api/ask` | Query with full RAG pipeline (supports omni, HyDE, re-ranker, top-k, max-tokens) |

Interactive Swagger docs available at **http://localhost:8000/docs**.

## 🔐 Security & Privacy

- **100% Telemetry Free:** ChromaDB telemetry (`ANONYMIZED_TELEMETRY`) is explicitly hard-killed before booting.
- **No Serialization Exploits:** V3 relies entirely on ChromaDB's embedded storage, avoiding unsafe `pickle` vulnerabilities.
- **Prompt Injection Defense:** Retrieved context is sandboxed in the user message; system instructions are in the system role. Chat history is JSON-serialized to prevent role injection.
- **Path Sanitization:** Cassette names are strictly validated against path traversal attacks.
- **Data Privacy (Default Offline):** Uses local Ollama models by default. Data only leaves your machine if you explicitly select a cloud provider.
- **Permissions:** Config directories and API key files use owner-only (`700`/`600`) access.

## ✨ Key Features

- **Web UI with Synthwave Analog Design:** Dark glassmorphism aesthetic with Framer Motion animations, neon cyan/magenta accents, responsive layout.
- **Dynamic Provider Selection:** Switch between Ollama, OpenAI, Anthropic, Groq, and Gemini at runtime via the Settings modal — Ollama models auto-discovered.
- **Drag-and-Drop Upload:** Create tapes by uploading files directly from the browser — no CLI or server-side paths needed.
- **RAGAS Diagnostics:** Run scientific evaluations from the UI with animated score bars (Faithfulness, Relevancy, Precision).
- **Markdown Rendering:** AI responses rendered as GitHub-flavored Markdown with syntax-highlighted code blocks (lazy-loaded Prism).
- **Omni-Search:** Federated retrieval across all tapes with a single sidebar toggle.
- **HyDE + Re-Ranking:** Configurable advanced retrieval via Settings — hypothetical embeddings and Cross-Encoder re-ranking.
- **Ingestion Polling:** Real-time status tracking with toast notifications when tapes finish indexing.
- **Onboarding Flow:** Auto-opens Settings if no provider is configured; locks chat input until setup is complete.
- **Idempotent Startup:** Pre-flight cleanup kills zombie processes and leaked semaphores before boot.
- **Hierarchical RAG:** Document and tape-level summaries for broad "summarize this" queries.
- **True Sync & Upserts:** MD5-based change detection, automatic pruning, Dead Letter Queue for failed documents.
- **Dynamic Context Windows:** `tiktoken`-based prompt size estimation with graceful truncation.
- **Database Maintenance:** `--vacuum` to physically reclaim SSD space from tombstoned chunks.
