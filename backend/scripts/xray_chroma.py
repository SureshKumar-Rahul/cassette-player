#!/usr/bin/env python3
"""
X-Ray Chroma — Diagnostic script for inspecting ChromaDB state and retrieval quality.
Runs independently of the FastAPI server.

Usage:
    cd backend
    uv run python scripts/xray_chroma.py
    uv run python scripts/xray_chroma.py --tape master-tape --query "what is schema matching?"
    uv run python scripts/xray_chroma.py --tape master-tape --query "summarize" --type summary
"""

import argparse
import sys
from pathlib import Path

import chromadb

# ─── Config ───

CHROMA_DIR = Path(__file__).resolve().parent.parent / "cassettes"
COLLECTION_NAME = "cassette_master"
PARENT_COLLECTION_NAME = "cassette_master_parents"

# ─── Helpers ───

def separator(label: str = "", width: int = 80) -> str:
    if label:
        return f"\n{'─' * 4} {label} {'─' * (width - len(label) - 6)}"
    return f"{'─' * width}"


def truncate(text: str, max_len: int = 300) -> str:
    text = text.replace("\n", " ").strip()
    return text[:max_len] + "..." if len(text) > max_len else text


def print_collection_stats(collection, name: str) -> None:
    total = collection.count()
    print(f"\n  Collection: {name}")
    print(f"  Total documents: {total}")

    if total == 0:
        return

    # Sample metadata to show tape/type breakdown
    sample = collection.get(limit=min(total, 5000), include=["metadatas"])
    metas = sample.get("metadatas", [])

    tapes = {}
    types = {}
    for m in metas:
        tape = m.get("tape", "unknown")
        doc_type = m.get("type", "unknown")
        tapes[tape] = tapes.get(tape, 0) + 1
        types[doc_type] = types.get(doc_type, 0) + 1

    print(f"  Tapes: {dict(sorted(tapes.items()))}")
    print(f"  Types: {dict(sorted(types.items()))}")


def run_query(collection, parent_collection, query: str, tape: str | None,
              doc_type: str | None, n_results: int) -> None:
    where = {}
    conditions = []
    if tape:
        conditions.append({"tape": tape})
    if doc_type:
        conditions.append({"type": doc_type})

    if len(conditions) > 1:
        where = {"$and": conditions}
    elif len(conditions) == 1:
        where = conditions[0]

    print(separator("QUERY"))
    print(f"  Text:    {query}")
    print(f"  Filter:  {where or 'none'}")
    print(f"  Top-K:   {n_results}")

    try:
        results = collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where if where else None,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as e:
        print(f"\n  ERROR: {e}")
        return

    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    if not docs:
        print("\n  No results returned.")
        return

    # Collect parent IDs for batch fetch
    parent_ids = list({m.get("parent_id") for m in metas if m.get("parent_id")})
    parent_map = {}
    if parent_ids and parent_collection:
        try:
            parent_res = parent_collection.get(ids=parent_ids)
            if parent_res and parent_res.get("documents"):
                for pid, pdoc in zip(parent_res["ids"], parent_res["documents"]):
                    parent_map[pid] = pdoc
        except Exception:
            pass

    print(separator(f"RESULTS ({len(docs)} hits)"))
    for i, (doc, meta, dist) in enumerate(zip(docs, metas, distances), 1):
        parent_id = meta.get("parent_id")
        parent_text = parent_map.get(parent_id) if parent_id else None

        print(f"\n  [{i}] Distance: {dist:.4f}")
        print(f"      Source:   {meta.get('source', '?')} | Page: {meta.get('page', '?')} | Tape: {meta.get('tape', '?')} | Type: {meta.get('type', '?')}")
        print(f"      Child:    {truncate(doc)}")
        if parent_text:
            print(f"      Parent:   {truncate(parent_text, 400)}")
        if parent_id:
            print(f"      ParentID: {parent_id}")

    print(separator())


# ─── Main ───

def main() -> None:
    parser = argparse.ArgumentParser(description="X-Ray ChromaDB — inspect retrieval state")
    parser.add_argument("--chroma-dir", type=str, default=str(CHROMA_DIR), help="Path to ChromaDB persistent directory")
    parser.add_argument("--tape", type=str, default=None, help="Filter by tape name")
    parser.add_argument("--query", type=str, default="what is data integration?", help="Test query to run")
    parser.add_argument("--type", type=str, default=None, help="Filter by chunk type (content, summary, tape_summary)")
    parser.add_argument("-k", type=int, default=5, help="Number of results to fetch")
    parser.add_argument("--stats-only", action="store_true", help="Only print collection stats, skip query")
    args = parser.parse_args()

    chroma_path = Path(args.chroma_dir)
    if not chroma_path.exists():
        print(f"ERROR: ChromaDB directory not found: {chroma_path}")
        sys.exit(1)

    client = chromadb.PersistentClient(path=str(chroma_path))

    print(separator("CHROMADB X-RAY"))
    print(f"  Directory: {chroma_path.resolve()}")

    # List all collections
    collections = client.list_collections()
    print(f"  Collections found: {[c.name for c in collections]}")

    # Stats for main collections
    try:
        collection = client.get_collection(COLLECTION_NAME)
        print_collection_stats(collection, COLLECTION_NAME)
    except Exception as e:
        print(f"\n  ERROR: Could not open '{COLLECTION_NAME}': {e}")
        sys.exit(1)

    parent_collection = None
    try:
        parent_collection = client.get_collection(PARENT_COLLECTION_NAME)
        print_collection_stats(parent_collection, PARENT_COLLECTION_NAME)
    except Exception:
        print(f"\n  WARNING: Parent collection '{PARENT_COLLECTION_NAME}' not found. Parent text will not be shown.")

    if args.stats_only:
        print(separator())
        return

    run_query(collection, parent_collection, args.query, args.tape, args.type, args.k)


if __name__ == "__main__":
    main()
