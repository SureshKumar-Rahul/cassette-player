# 📼 Cassette AI: The Cassette-Player

**Cassette AI** is a fast, modular, and local Retrieval-Augmented Generation (RAG) system built with Python, FAISS, and `sentence-transformers`. It embodies the concept of "hot-swappable" memory components by saving indexed vector databases and metadata as `.faiss` and `.pkl` "cassettes" that can be quickly loaded and searched.

## 🎯 Aim

The primary goal of Cassette AI is to provide a clean, highly optimized, and modern foundation for RAG applications. It focuses on:
- **Modularity:** Separation of the ingestion ("Recording") and retrieval ("Playback") phases.
- **Persistence:** Efficient saving and loading of vector indices to avoid recomputing embeddings.
- **Performance:** Utilizing `faiss-cpu` for fast similarity search and `uv` for lightning-fast dependency management.
- **Simplicity:** A straightforward, intuitive API centered around the cassette tape analogy.

## 📁 Architecture

The system is split into two primary engines:

1.  **`CassetteRecorder` (The Ingestion Engine):** 
    - Reads raw `.txt` files from the `raw_data/` directory.
    - Chunks the text using Langchain's `RecursiveCharacterTextSplitter`.
    - Generates embeddings via `sentence-transformers`.
    - Builds a FAISS L2 index.
    - Persists the index and chunks to the `cassettes/` directory.

2.  **`CassettePlayer` (The Retrieval Engine):**
    - Loads a saved cassette (index and metadata) from the `cassettes/` directory.
    - Embeds user queries.
    - Performs an efficient nearest-neighbor search to retrieve the most relevant text chunks.

## 🚀 Quick Start

### 1. Installation

Ensure you have Python 3.11+ and the [uv](https://github.com/astral-sh/uv) package manager installed.

```bash
# Clone the repository
git clone <your-repo-url>
cd cassette-player

# Sync dependencies and create the virtual environment using uv
uv sync
```

### 2. Prepare Raw Data

Place any text files you want to index into the `raw_data/` directory.

```bash
mkdir -p raw_data
echo "Cassette AI uses hot-swappable FAISS memory components." > raw_data/sample.txt
```

### 3. Record & Play (Usage)

You can run the full pipeline using the provided `main.py` script.

```bash
# Run the application using uv
uv run main.py
```

**What happens?**
- **First Run:** The `CassetteRecorder` will read `raw_data/`, chunk the text, index it, and save it as a new cassette (e.g., `master_tape.faiss` and `master_tape.pkl`) in the `cassettes/` directory. The `CassettePlayer` will then load it and execute sample queries.
- **Subsequent Runs:** The system skips the recording phase entirely and immediately loads the existing `master_tape` cassette for rapid querying.

## 🛠️ Development

- **Python Environment:** The environment is managed by `uv`. The virtual environment is located at `.venv/`.
- **Typing:** Strict type hinting is enforced throughout the codebase. If using VS Code, ensure your Python interpreter is set to `.venv/bin/python` to resolve Pylance/Pyright warnings.

## 📝 Next Steps (Roadmap)

- **Generation (The 'G' in RAG):** Integrate a local LLM (e.g., Llama.cpp or Ollama) or an API-based model to synthesize answers based on the retrieved context.
- **Advanced Chunking:** Support for PDF parsing and markdown-aware splitting.
- **Index Updating:** Ability to append new documents to an existing cassette.
