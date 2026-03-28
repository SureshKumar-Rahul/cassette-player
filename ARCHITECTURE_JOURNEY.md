# 📼 Cassette AI: Architectural Retrospective (The Journey to V2)

This document serves as a historical record of the architectural decisions, limitations, and the ultimate pivot from FAISS to an embedded Vector Database.

## Phase 1: The Prototype (FAISS + Pickle)
We started with a pure `sentence-transformers` and `faiss-cpu` implementation. Metadata (the actual text chunks) was stored in a Python `pickle` file.

*   **The Win:** It worked. It proved the concept of a "hot-swappable" memory cassette.
*   **The Flaw:** `pickle` is notoriously insecure (Arbitrary Code Execution vulnerabilities).

## Phase 2: Security & UI Overhaul (JSON + Rich)
We addressed the security flaws by migrating metadata to `json`. We also overhauled the terminal UI using `rich` for beautiful, paginated Markdown rendering. We introduced the `CassetteSynthesizer` with a tiered API key management system (`~/.config/cassette-ai/config`) to prevent `.bashrc` pollution and support local models (Ollama).

*   **The Win:** Secure, beautiful UX, and support for 100% air-gapped generation.
*   **The Flaw:** The "JSON Bomb." Loading massive datasets into RAM via `json.load()` created an O(N) memory complexity nightmare for a simple O(1) fetch.

## Phase 3: The Performance Fix (SQLite + Provenance)
We ripped out the JSON file and replaced it with `sqlite3`. We mapped FAISS vector IDs (0, 1, 2...) directly to SQLite row IDs. This allowed for instant disk-fetching without blowing up RAM. We also added `pypdf` support and extracted `source` and `page` metadata so the LLM could finally cite its sources.

*   **The Win:** Production-grade memory efficiency, zero LLM hallucinations due to explicit source citations, and multi-format support (`.pdf`, `.md`, `.txt`).
*   **The Flaw:** The "Append-Only Trap."

## The Tipping Point: Why We Abandoned FAISS
Despite the massive upgrades, the FAISS + SQLite architecture was fundamentally unscalable for a "living" document system.

1.  **The Mutability Crisis:** FAISS `IndexFlatL2` assigns implicit IDs. If a user edits `budget.pdf`, we could append the new vectors, but we couldn't easily delete the old ones without complex ID mapping. This resulted in the index holding conflicting data (the "Schizophrenic AI" problem).
2.  **The Sync Nightmare:** Deleting vectors from FAISS in RAM and syncing those deletions with SQLite on disk was fragile. If the script crashed mid-write, the `.faiss` and `.db` files would permanently desynchronize, corrupting the user's data.
3.  **The Speed/Update Catch-22:** We needed Approximate Nearest Neighbor (ANN) search like `IndexHNSWFlat` for massive scalability. However, HNSW explicitly *does not support deletions*. We were forced to choose between a slow database that could update, or a fast database that was read-only.

## The Future: V2 (Embedded Vector Database)
To solve these fatal flaws, the project has archived the FAISS engine (available on the `legacy/faiss-engine` branch) and is pivoting to a modern, embedded Vector Database (like ChromaDB or LanceDB).

*   **Native Upserts:** We can hash files, and if they change, we simply call `.upsert(id=hash, metadata=...)`. The DB handles deleting old vectors and inserting new ones atomically.
*   **Single Source of Truth:** Vectors and metadata live in the same file format. No more sync nightmares.
*   **Built-in ANN:** Scalable, lightning-fast searches are handled natively without sacrificing mutability.
