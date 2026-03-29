#!/bin/bash
set -e

echo "=== HARSH TEST SUITE FOR CASSETTE AI ==="

echo -e "\n--- TEST 1: Empty State ---"
uv run cassette --list || echo "Failed"
uv run cassette --inspect --tape nonexistent || echo "Failed"
uv run cassette --vacuum || echo "Failed"

echo -e "\n--- TEST 2: Invalid Inputs ---"
uv run cassette --record --data-dir /path/that/does/not/exist 2>&1 || echo "Caught expected failure"
uv run cassette --record --tape "invalid/name" --data-dir raw_data 2>&1 || echo "Caught expected failure"

echo -e "\n--- TEST 3: Setting up Test Data ---"
rm -rf test_raw_data
mkdir -p test_raw_data
echo "Cassette AI is an enterprise RAG system." > test_raw_data/doc1.txt
echo "# Architecture\n\nCassette uses ChromaDB for vector storage." > test_raw_data/doc2.md
# Create a fake PDF to intentionally trigger the Dead Letter Queue
echo "Not a real PDF file" > test_raw_data/corrupt.pdf

echo -e "\n--- TEST 4: Initial Ingestion (Should succeed with 1 DLQ) ---"
uv run cassette --record --data-dir test_raw_data --tape harsh_tape

echo -e "\n--- TEST 5: Visibility Commands ---"
uv run cassette --list
uv run cassette --inspect --tape harsh_tape

echo -e "\n--- TEST 6: True Sync (Modify, Delete, Add) ---"
# Delete doc1
rm test_raw_data/doc1.txt
# Modify doc2
echo "# Architecture\n\nCassette uses ChromaDB and SQLite." > test_raw_data/doc2.md
uv run cassette --record --data-dir test_raw_data --tape harsh_tape

echo -e "\n--- TEST 7: DLQ Retry ---"
uv run cassette --retry-failed --data-dir test_raw_data --tape harsh_tape

echo -e "\n--- TEST 8: Vacuum ---"
uv run cassette --vacuum

echo -e "\n--- TEST 9: Playback (Fast Mode + Omni) ---"
echo "exit" | uv run cassette --play --omni --fast --model gemma3:4b

echo -e "\n--- TEST 10: Hierarchical Summarization ---"
echo "summarize the content of sample.txt" | uv run cassette --play --tape harsh_tape --model gemma3:4b --fast

echo -e "\n=== TESTS COMPLETED ==="
