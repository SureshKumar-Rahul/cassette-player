import re
from pathlib import Path
from typing import List, Dict, Any
import chromadb
from sentence_transformers import CrossEncoder

class CassettePlayer:
    """
    Handles playback (retrieval) using the Unified Omni-Collection.
    Features Omni-Search and Intelligent Re-Ranking limits.
    """
    def __init__(self, reranker_model: str = 'cross-encoder/ms-marco-MiniLM-L-6-v2'):
        self.collection = None
        self.loaded_cassette: str | None = None
        self.reranker = CrossEncoder(reranker_model)
        self.collection_name = "cassette_master"

    def _sanitize_name(self, name: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def insert_cassette(self, name: str, storage_dir: Path) -> None:
        """
        Connects to ChromaDB's unified collection.
        The name is used as a metadata filter during playback.
        """
        name = self._sanitize_name(name)
        
        if not storage_dir.exists():
            raise FileNotFoundError(f"Cassette storage directory '{storage_dir}' does not exist.")

        client = chromadb.PersistentClient(path=str(storage_dir))
        
        try:
            self.collection = client.get_collection(name=self.collection_name)
        except Exception:
            raise FileNotFoundError(f"Unified database not found in {storage_dir}")
            
        self.loaded_cassette = name

    def play(self, query: str, top_k: int = 5, omni: bool = False) -> List[Dict[str, Any]]:
        """
        Searches the unified database. If omni=True, searches across all tapes.
        Caps re-ranking to prevent Cross-Encoder CPU hang.
        """
        if self.collection is None:
            raise ValueError("[!] No cassette inserted. Please insert a cassette first.")

        # Stage 1: Fetch Broad (Retrieve 4x more chunks, capped at 30 to save CPU)
        fetch_k = min(top_k * 4, 30)
        
        # Build the metadata filter
        where_filter = None
        if not omni:
            where_filter = {"tape": self.loaded_cassette}

        results = self.collection.query(
            query_texts=[query],
            n_results=fetch_k,
            where=where_filter
        )
        
        formatted_results = []
        if results.get('documents') and results.get('metadatas'):
            docs = results['documents'][0]
            metas = results['metadatas'][0]
            
            if not docs:
                return formatted_results

            # Stage 2: Re-Rank Deep (Capped at 30 chunks for speed)
            cross_inp = [[query, doc] for doc in docs]
            scores = self.reranker.predict(cross_inp)
            
            scored_chunks = []
            for doc, meta, score in zip(docs, metas, scores):
                scored_chunks.append({
                    "text": doc,
                    "source": meta.get("source", "Unknown"),
                    "page": meta.get("page", 1),
                    "tape": meta.get("tape", "Unknown"),
                    "rerank_score": float(score)
                })
                
            # Sort by the new re-rank score (highest is best)
            scored_chunks.sort(key=lambda x: x["rerank_score"], reverse=True)
            
            # Keep only the precise top_k chunks
            formatted_results = scored_chunks[:top_k]
                
        return formatted_results