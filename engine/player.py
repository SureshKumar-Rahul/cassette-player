from pathlib import Path
from typing import List, Tuple, Dict, Any
import numpy as np
from sentence_transformers import SentenceTransformer
import faiss
import sqlite3
import re

class CassettePlayer:
    """
    Handles playback (retrieval) securely using FAISS and SQLite for O(1) memory footprint.
    Now supports retrieving provenance metadata (source file, page).
    """
    def __init__(self, model_name: str = 'all-MiniLM-L6-v2'):
        self.model_name = model_name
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
            raise FileNotFoundError(f"Cassette files (.faiss or .db) for '{name}' not found in {input_dir}")

        # Verify model signature to prevent C++ dimension mismatch crashes
        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()
        try:
            cursor.execute("CREATE TABLE IF NOT EXISTS tape_info (key TEXT PRIMARY KEY, value TEXT)")
            result = cursor.execute("SELECT value FROM tape_info WHERE key='model_name'").fetchone()
            if result and result[0] != self.model_name:
                conn.close()
                raise ValueError(
                    f"Model mismatch! Tape '{name}' was recorded with '{result[0]}', "
                    f"but Player is using '{self.model_name}'. "
                    "Cannot play this cassette with the current model."
                )
        except sqlite3.OperationalError:
            pass # Legacy tape
        finally:
            conn.close()

        self.index = faiss.read_index(str(cassette_path)) # type: ignore
        self.db_path = db_path
        self.loaded_cassette = name

    def _fetch_chunks_from_db(self, indices: np.ndarray) -> List[Dict[str, Any]]:
        """Fetches exact chunks and their metadata from SQLite using FAISS IDs."""
        if not self.db_path:
            return []

        # Convert numpy array of indices to native python ints and filter out -1 (no match)
        valid_indices = [int(idx) for idx in indices if idx != -1]
        if not valid_indices:
            return []

        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        placeholders = ','.join('?' * len(valid_indices))
        query = f"SELECT id, text, source, page FROM chunks WHERE id IN ({placeholders})"
        
        # Backwards compatibility check for older schema (V1 tapes)
        try:
            cursor.execute(query, valid_indices)
            results = cursor.fetchall()
        except sqlite3.OperationalError:
            # Fallback for old schema
            query_old = f"SELECT id, text FROM chunks WHERE id IN ({placeholders})"
            cursor.execute(query_old, valid_indices)
            results = [(row[0], row[1], "Unknown Source", 1) for row in cursor.fetchall()]
            
        conn.close()

        # Reorder results to match the original FAISS distance ranking
        chunk_map = {row[0]: {"text": row[1], "source": row[2], "page": row[3]} for row in results}
        
        ordered_chunks = []
        for idx in valid_indices:
            if idx in chunk_map:
                ordered_chunks.append(chunk_map[idx])
                
        return ordered_chunks

    def play(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """
        Searches the index and fetches text + provenance instantly from disk.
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
        for chunk_data, dist in zip(matched_chunks, distances[0]):
            chunk_data["distance"] = float(dist)
            results.append(chunk_data)
                
        return results
