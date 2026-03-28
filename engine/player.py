from pathlib import Path
from typing import List, Tuple
import numpy as np
from sentence_transformers import SentenceTransformer
import faiss
import sqlite3
import re

class CassettePlayer:
    """
    Handles playback (retrieval) securely using FAISS and SQLite for O(1) memory footprint.
    """
    def __init__(self, model_name: str = 'all-MiniLM-L6-v2'):
        self.model = SentenceTransformer(model_name)
        self.index: faiss.Index | None = None
        self.db_path: Path | None = None
        self.loaded_cassette: str | None = None

    def _sanitize_name(self, name: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def insert_cassette(self, name: str, input_dir: Path) -> None:
        """
        Loads the FAISS index into memory, but leaves the SQLite DB on disk.
        """
        name = self._sanitize_name(name)
        
        cassette_path = input_dir / f"{name}.faiss"
        db_path = input_dir / f"{name}.db"

        if not cassette_path.exists() or not db_path.exists():
            # Fallback for old .json cassettes could be implemented here, 
            # but for a hard refactor we enforce the new .db standard.
            raise FileNotFoundError(f"Cassette files (.faiss or .db) for '{name}' not found in {input_dir}")

        self.index = faiss.read_index(str(cassette_path)) # type: ignore
        self.db_path = db_path
        self.loaded_cassette = name

    def _fetch_chunks_from_db(self, indices: np.ndarray) -> List[str]:
        """Fetches exact chunks from SQLite using FAISS IDs."""
        if not self.db_path:
            return []

        # Convert numpy array of indices to native python ints and filter out -1 (no match)
        valid_indices = [int(idx) for idx in indices if idx != -1]
        if not valid_indices:
            return []

        # Connect and fetch just the required chunks
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # Create SQL query with correct number of placeholders
        placeholders = ','.join('?' * len(valid_indices))
        query = f"SELECT id, text FROM chunks WHERE id IN ({placeholders})"
        
        cursor.execute(query, valid_indices)
        results = cursor.fetchall()
        conn.close()

        # Reorder results to match the original FAISS distance ranking
        # Create a dictionary mapping id to text for O(1) lookups
        chunk_map = {row[0]: row[1] for row in results}
        
        ordered_chunks = []
        for idx in valid_indices:
            if idx in chunk_map:
                ordered_chunks.append(chunk_map[idx])
                
        return ordered_chunks

    def play(self, query: str, top_k: int = 3) -> List[Tuple[str, float]]:
        """
        Searches the index and fetches metadata instantly from disk.
        """
        if self.index is None or not self.db_path:
            raise ValueError("[!] No cassette inserted. Please insert a cassette first.")

        # Encode the query
        query_vector = self.model.encode([query]).astype('float32')
        
        # Search the index (L2 distance: lower is better/closer)
        distances, indices = self.index.search(query_vector, top_k)
        
        # Fetch the physical text chunks from SQLite using the FAISS IDs
        matched_chunks = self._fetch_chunks_from_db(indices[0])
        
        results = []
        for chunk, dist in zip(matched_chunks, distances[0]):
            results.append((chunk, float(dist)))
                
        return results
