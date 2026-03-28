import re
from pathlib import Path
from typing import List, Dict, Any
import chromadb

class CassettePlayer:
    """
    Handles playback (retrieval) using ChromaDB.
    """
    def __init__(self):
        self.collection = None
        self.loaded_cassette: str | None = None

    def _sanitize_name(self, name: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def insert_cassette(self, name: str, storage_dir: Path) -> None:
        """
        Connects to ChromaDB and loads the requested collection.
        """
        name = self._sanitize_name(name)
        
        if not storage_dir.exists():
            raise FileNotFoundError(f"Cassette storage directory '{storage_dir}' does not exist.")

        # Connect to the local database
        client = chromadb.PersistentClient(path=str(storage_dir))
        
        # Check if collection (tape) exists
        try:
            self.collection = client.get_collection(name=name)
        except Exception:
            raise FileNotFoundError(f"Tape '{name}' not found in {storage_dir}")
            
        self.loaded_cassette = name

    def play(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """
        Searches the ChromaDB collection.
        """
        if self.collection is None:
            raise ValueError("[!] No cassette inserted. Please insert a cassette first.")

        # ChromaDB handles embedding the query and searching automatically
        results = self.collection.query(
            query_texts=[query],
            n_results=top_k
        )
        
        # Format results to match the synthesizer's expected input
        formatted_results = []
        if results.get('documents') and results.get('metadatas') and results.get('distances'):
            docs = results['documents'][0]
            metas = results['metadatas'][0]
            dists = results['distances'][0]
            
            for doc, meta, dist in zip(docs, metas, dists):
                formatted_results.append({
                    "text": doc,
                    "source": meta.get("source", "Unknown"),
                    "page": meta.get("page", 1),
                    "distance": float(dist)
                })
                
        return formatted_results
