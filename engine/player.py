import re
from pathlib import Path
from typing import List, Dict, Any
import chromadb
from sentence_transformers import CrossEncoder

class CassettePlayer:
    """
    Handles playback (retrieval) using ChromaDB and Cross-Encoder Re-Ranking.
    """
    def __init__(self, reranker_model: str = 'cross-encoder/ms-marco-MiniLM-L-6-v2'):
        self.collection = None
        self.loaded_cassette: str | None = None
        # Initialize the re-ranker model for precise semantic scoring
        self.reranker = CrossEncoder(reranker_model)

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

    def play(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """
        Searches the ChromaDB collection using a two-stage retrieval pipeline:
        1. Fetch Broad (ANN Search)
        2. Score Deep (Cross-Encoder Re-Ranking)
        """
        if self.collection is None:
            raise ValueError("[!] No cassette inserted. Please insert a cassette first.")

        # Stage 1: Fetch Broad (Retrieve 4x more chunks than we need)
        fetch_k = top_k * 4
        
        # ChromaDB handles embedding the query and searching automatically
        results = self.collection.query(
            query_texts=[query],
            n_results=fetch_k
        )
        
        formatted_results = []
        if results.get('documents') and results.get('metadatas'):
            docs = results['documents'][0]
            metas = results['metadatas'][0]
            
            # If we don't have enough docs to re-rank, just return them
            if not docs:
                return formatted_results

            # Stage 2: Re-Rank Deep
            # Create pairs of (query, document_chunk)
            cross_inp = [[query, doc] for doc in docs]
            
            # Predict semantic relevance scores for each pair
            scores = self.reranker.predict(cross_inp)
            
            # Combine the chunks with their new semantic scores
            scored_chunks = []
            for doc, meta, score in zip(docs, metas, scores):
                scored_chunks.append({
                    "text": doc,
                    "source": meta.get("source", "Unknown"),
                    "page": meta.get("page", 1),
                    "rerank_score": float(score)
                })
                
            # Sort by the new re-rank score (highest is best)
            scored_chunks.sort(key=lambda x: x["rerank_score"], reverse=True)
            
            # Keep only the precise top_k chunks
            formatted_results = scored_chunks[:top_k]
                
        return formatted_results
