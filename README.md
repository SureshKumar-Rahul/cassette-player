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

The system is split into three primary engines:

1.  **`CassetteRecorder` (Ingestion):** 
    - Reads `.txt`, `.md`, and `.pdf` files from `raw_data/` (or any custom directory).
    - Features **Parallel Parsing** using multi-threading for fast, multi-core ingestion.
    - **Upserts** chunks into a specific ChromaDB "tape" (Collection), automatically handling embeddings and preventing duplicates if a file is updated.

2.  **`CassettePlayer` (Retrieval):**
    - Connects to the local ChromaDB storage.
    - Performs lightning-fast Approximate Nearest Neighbor (ANN) searches to retrieve relevant context and precise provenance metadata (Source File & Page Number).
    - Uses **Cross-Encoder Re-Ranking** for maximum search precision.

3.  **`CassetteSynthesizer` (Generation):**
    - Built on the official `openai` and `anthropic` SDKs for absolute security.
    - Universally supports **Ollama, OpenAI, Anthropic, Groq, and Gemini**, or any custom OpenAI-compatible server.
    - Synthesizes natural language answers with explicit citations.
    - Uses **Conversational Query Rewriting** to intelligently answer follow-up questions.

4.  **`CassetteEngine` (Web API Orchestrator):**
    - Thin FastAPI-powered orchestrator that bridges the React frontend to the three engines above.
    - Dynamically discovers tapes from ChromaDB at startup (no hardcoded state).
    - Supports runtime provider/model switching via REST API.
    - Background ingestion via `asyncio.to_thread` — file uploads and directory ingestion don't block the server.
    - Full RAG pipeline: query rewriting → intent classification → retrieval → generation.

5.  **`CassetteEvaluator` (Scientific Testing):**
    - Integrates with the **RAGAS** framework.
    - Uses an "LLM-as-a-Judge" to mathematically score the pipeline on Context Precision, Context Recall, Faithfulness, and Answer Relevancy.

## 🚀 Quick Start

### 1. Installation

Ensure you have Python 3.11+ and the [uv](https://github.com/astral-sh/uv) package manager installed. For the Web UI, you also need Node.js 18+.

```bash
# Clone the repository (pulling the latest V3 architecture branch)
git clone -b v2-chroma https://github.com/SureshKumar-Rahul/cassette-player.git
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

Open **http://localhost:5173**. The frontend proxies `/api/*` to the backend container. Use the Settings gear to select a provider and the sidebar "Create Tape" button to upload documents — no CLI needed.

Ollama is reached via `host.docker.internal` (works on macOS/Windows Docker Desktop and Linux with the `host-gateway` extra host). Data is persisted to `backend/cassette.db`, `backend/data/uploads/`, and `backend/cassettes/`.

### 2. Prepare Raw Data

Place any text files, PDFs, or Markdown files you want to index into the `raw_data/` directory (or a custom directory).

```bash
mkdir -p raw_data
echo "Cassette AI uses hot-swappable memory components." > raw_data/sample.txt
```

### 3. Usage

#### Web UI (Recommended)

```bash
# Terminal 1: Start the FastAPI backend
cd backend && uv run uvicorn server:app --reload

# Terminal 2: Start the React frontend
cd frontend && npm run dev
```

Open **http://localhost:5173** in your browser. The Vite dev server proxies `/api/*` requests to the backend on port 8000.

**First-time setup:**
1. Switch to a working LLM provider (default is Ollama with `llama3`):
   ```bash
   # Use a local Ollama model
   curl -X POST http://localhost:8000/api/providers \
     -H "Content-Type: application/json" \
     -d '{"provider": "ollama", "model": "gemma3:4b"}'

   # Or use a cloud provider (requires API key in env/.env/~/.config/cassette-ai/config)
   curl -X POST http://localhost:8000/api/providers \
     -H "Content-Type: application/json" \
     -d '{"provider": "gemini"}'
   ```
2. Ingest documents into a tape:
   ```bash
   curl -X POST http://localhost:8000/api/tapes \
     -H "Content-Type: application/json" \
     -d '{"name": "my-docs", "dataDir": "/absolute/path/to/your/documents"}'
   ```
3. Or upload files directly:
   ```bash
   curl -X POST http://localhost:8000/api/tapes/my-docs/upload \
     -F "files=@document.pdf" -F "files=@notes.md"
   ```

Tapes appear in the sidebar once ingestion completes. Toggle them on/off to control which knowledge is used for retrieval.

The interactive API docs are also available at **http://localhost:8000/docs** (Swagger UI).

#### CLI

You can also run the full interactive RAG pipeline via the CLI in default auto-mode:

```bash
cd backend && uv run cassette
```

**First Run Experience & API Keys:**
Cassette AI defaults to **100% Air-Gapped Mode** using your local Ollama instance (default model: `llama3`). No data leaves your machine. However, if you prefer to use a cloud provider (OpenAI, Gemini, Anthropic, Groq), you can switch seamlessly using the `--provider` flag (e.g., `cassette --play --provider openai`).

Cassette AI provides three secure ways to configure your API keys (e.g., `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`):

1. **The Automatic Interactive Prompt (Easiest & Most Secure):**
   If you run a command requiring a cloud provider and no key is found, Cassette AI will pause and securely prompt you in the terminal. Once entered, the key is saved to `~/.config/cassette-ai/config` with strict `600` (owner-only) permissions, so you never have to enter it again across any project.
2. **Project-Specific `.env` File:**
   Create a `.env` file in your current working directory and add your keys (e.g., `OPENAI_API_KEY="sk-..."`). Cassette AI automatically loads this on startup.
3. **System Environment Variables:**
   Export the key in your terminal session or CI/CD pipeline (e.g., `export ANTHROPIC_API_KEY="sk-ant-..."`).

#### 🎛️ Advanced CLI Usage

Cassette AI provides flexible CLI arguments to manage multiple document sets and tapes, as well as offline synthesis:

```bash
# Record a new tape from a specific directory
cassette --record --data-dir my_research --tape science_tape

# Play (chat with) an existing tape
cassette --play --tape science_tape

# View your database
cassette --list                                # See all available tapes and their sizes
cassette --inspect --tape science_tape         # See exactly which files are indexed inside

# Omni-Search & Advanced Retrieval
cassette --play --omni                         # Search across EVERY tape simultaneously
cassette --play --tape science --top-k 10      # Retrieve the top 10 chunks instead of 5
cassette --play --hyde                         # Enable Hypothetical Document Embeddings for smarter search
cassette --play --fast                         # Disable Neural Re-Ranker for instant retrieval on older CPUs
cassette --play --max-tokens 16000             # Increase the dynamic token limit for massive context

# Pipeline Management
cassette --retry-failed --tape science         # Retry parsing only the files that failed previously (DLQ)
cassette --evaluate tests.json --provider groq # Mathematically score the pipeline using Ragas
cassette --vacuum                              # Physically purge deleted 'ghost' chunks and recover SSD space

# Universal Engine Selection
cassette --provider groq --model llama3-70b-8192   # Use Groq Cloud
cassette --provider anthropic --model claude-3-opus-20240229 # Use Anthropic
cassette --provider gemini --model gemini-1.5-pro  # Use Google Gemini
cassette --provider openai --api-base http://localhost:1234/v1 # Connect to a custom local server like LM Studio
```

## 🌐 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/status` | System status and hardware info |
| `GET` | `/api/tapes` | List all tapes with chunk counts and toggle state |
| `POST` | `/api/tapes/{id}/toggle` | Toggle a tape on/off for retrieval |
| `POST` | `/api/tapes` | Create a tape from a server-side directory (202, background) |
| `POST` | `/api/tapes/{id}/upload` | Upload files to a tape (202, background) |
| `GET` | `/api/providers` | List available LLM providers and their key status |
| `POST` | `/api/providers` | Switch the active provider and model |
| `POST` | `/api/ask` | Send a query through the full RAG pipeline |

## 🔐 Security & Privacy

- **100% Telemetry Free:** ChromaDB telemetry (`ANONYMIZED_TELEMETRY`) is explicitly hard-killed before booting. Cassette AI guarantees zero silent pings.
- **No Serialization Exploits:** V3 relies entirely on ChromaDB's embedded storage, completely avoiding unsafe `pickle` vulnerabilities common in other RAG implementations.
- **Path Sanitization:** Cassette names are strictly validated to prevent path traversal attacks.
- **Data Privacy (Default Offline):** Cassette AI is **Privacy-First**. By default, it uses local Ollama models. Your text chunks are only sent to an external API if you explicitly opt-in using the `--provider` flag.
- **Permissions:** Configuration directories and secret files are created with owner-only (`700`/`600`) access.

## ✨ Key Features Implemented

- **Scientific Evaluation (Ragas):** Use an LLM as a judge to mathematically score Context Precision, Recall, and Faithfulness. Prove your tuning adjustments work instead of relying on a "vibe check".
- **Omni-Search (V3 Engine):** Vectors are unified into a single database. Use the `--omni` flag to shatter silos and search across your entire knowledge base instantly.
- **Dynamic Context Windows:** Automatically uses `tiktoken` to estimate prompt sizes and gracefully truncate old chat history or low-ranked chunks to prevent silent OOM and LLM hallucination errors.
- **Intelligent Parsing & Chunking:** Uses `pymupdf4llm` to extract complex PDFs (tables, columns) into structured Markdown. LangChain's `MarkdownTextSplitter` respects headers and tables, ensuring structural meaning isn't destroyed during embedding.
- **True Sync & Upserts:** Edit or delete your documents and re-run. The system automatically detects missing files on your hard drive and prunes their ghost chunks from ChromaDB. Modified files are explicitly overwritten without duplicating data.
- **Conversational Memory:** Cassette AI maintains a sliding window of your chat history and automatically rewrites follow-up queries for accurate context retrieval.
- **Dead Letter Queue (DLQ):** If a corrupted PDF crashes the parser, the system logs it to a DLQ and continues. Users can recover gracefully with `--retry-failed` without re-indexing the entire directory.If a corrupted PDF crashes the parser, the system logs it to a DLQ and continues. Users can recover gracefully with `--retry-failed` without re-indexing the entire directory.
- **Database Maintenance:** Use `--vacuum` to physically rewrite the underlying SQLite databases, recovering wasted SSD space from tombstoned ghost vectors.