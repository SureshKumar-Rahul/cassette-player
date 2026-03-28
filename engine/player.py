from pathlib import Path
from typing import List, Tuple
import numpy as np
from sentence_transformers import SentenceTransformer
import faiss
import json
import re

class CassettePlayer:
    """
    Handles playback (retrieval/search) of indexed cassettes securely.
    """
    def __init__(self, model_name: str = 'all-MiniLM-L6-v2'):
        self.model = SentenceTransformer(model_name)
        self.index: faiss.Index | None = None
        self.chunks: List[str] = []
        self.loaded_cassette: str | None = None

    def _sanitize_name(self, name: str) -> str:
        """
        Sanitizes a cassette name to prevent path traversal (e.g. ../../../etc/passwd).
        Only alphanumeric characters, underscores, and hyphens are allowed.
        """
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def insert_cassette(self, name: str, input_dir: Path) -> None:
        """
        Loads a persisted FAISS index and its metadata for retrieval securely.
        """
        name = self._sanitize_name(name)
        
        cassette_path = input_dir / f"{name}.faiss"
        meta_path = input_dir / f"{name}.json"

        if not cassette_path.exists() or not meta_path.exists():
            raise FileNotFoundError(f"Cassette files for '{name}' not found in {input_dir}")

        self.index = faiss.read_index(str(cassette_path))  # type: ignore
        with open(meta_path, 'r', encoding='utf-8') as f:
            self.chunks = json.load(f)
        
        self.loaded_cassette = name
        print(f"[+] Inserted cassette '{name}' ({len(self.chunks)} tracks ready for playback).")

    def play(self, query: str, top_k: int = 3) -> List[Tuple[str, float]]:
        """
        Searches the loaded cassette for chunks relevant to the query.
        Returns a list of tuples containing (chunk_text, distance_score).
        """
        if self.index is None or not self.chunks:
            raise ValueError("[!] No cassette inserted. Please insert a cassette first.")

        print(f"[*] Playing back query: '{query}'")
        
        # Encode the query
        query_vector = self.model.encode([query]).astype('float32')
        
        # Search the index (L2 distance: lower is better/closer)
        distances, indices = self.index.search(query_vector, top_k)
        
        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx != -1 and idx < len(self.chunks):
                results.append((self.chunks[idx], float(dist)))
                
        return results
