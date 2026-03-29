import re
from pathlib import Path
from typing import List, Dict, Any
import chromadb
import logging
from sentence_transformers import CrossEncoder
import torch
from engine.config import config
import concurrent.futures

logger = logging.getLogger("CassetteAI")

class CassettePlayer:
    """
    Handles playback (retrieval) using the Unified Omni-Collection.
    Features Omni-Search and Optional Intelligent Re-Ranking.
    """
    def __init__(self, use_reranker: bool = True, reranker_model: str = None):
        self.collection = None
        self.loaded_cassette: str | None = None
        self.storage_dir: Path | None = None
        self.use_reranker = use_reranker
        self.collection_name = config.get("storage", "collection_name", "cassette_master")
        
        self.reranker = None
        if self.use_reranker:
            model = reranker_model or config.get("retrieval", "reranker_model", "cross-encoder/ms-marco-MiniLM-L-6-v2")
            self._initialize_reranker(model)

    def _initialize_reranker(self, model_name: str):
        """Initializes the Cross-Encoder and warns if running on a slow CPU."""
        device = "cpu"
        device_name = "CPU"
        
        if torch.cuda.is_available():
            device = "cuda"
            if getattr(torch.version, "hip", None) is not None:
                device_name = "ROCm (AMD)"
            else:
                device_name = "CUDA (NVIDIA)"
        elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            device = "mps"
            device_name = "MPS (Apple Silicon)"
            
        if device == "cpu":
            logger.warning("[!] No GPU detected (CUDA/ROCm/MPS). Cross-Encoder Re-Ranking will run on CPU.")
            logger.warning("    This may cause 5-10 second delays during Omni-Search queries.")
            logger.warning("    Hint: Use the '--fast' flag to disable the neural re-ranker for instant CPU retrieval.")
        else:
            logger.debug(f"Hardware accelerator detected ({device_name}). Re-Ranker initialized.")
            
        self.reranker = CrossEncoder(model_name, device=device)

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

        self.storage_dir = storage_dir
        client = chromadb.PersistentClient(path=str(storage_dir))
        
        try:
            self.collection = client.get_collection(name=self.collection_name)
        except Exception:
            raise FileNotFoundError(f"Unified database not found in {storage_dir}")
            
        self.loaded_cassette = name

    def _is_broad_query(self, query: str) -> bool:
        """Detects if the user is asking a broad/summarization query."""
        broad_keywords = ["summarize", "summary", "overview", "what is this", "tell me about", "content", "about", "everything"]
        query_lower = query.lower().strip()
        # If the query is very short or contains broad keywords, it's likely a summary request
        return len(query_lower.split()) <= 4 or any(kw in query_lower for kw in broad_keywords)

    def play(self, query: str, top_k: int = 5, omni: bool = False) -> List[Dict[str, Any]]:
        """
        Searches the unified database. If omni=True, performs Federated Retrieval
        across all tapes to prevent density bias, followed by global Cross-Encoder re-ranking.
        """
        if self.collection is None:
            raise ValueError("[!] No cassette inserted. Please insert a cassette first.")

        docs = []
        metas = []
        
        is_broad = self._is_broad_query(query)
        
        # HIERARCHICAL RAG: Try to fetch pre-computed summaries first for broad queries
        if is_broad:
            logger.debug(f"Broad query detected ('{query}'). Attempting Hierarchical Summary fetch...")
            summary_results = self.collection.query(
                query_texts=[query],
                n_results=max(3, top_k),
                where={"type": "summary"}
            )
            if summary_results.get('documents') and summary_results['documents'][0]:
                docs.extend(summary_results['documents'][0])
                metas.extend(summary_results['metadatas'][0])

        if omni and self.storage_dir:
            # Stage 1 (Omni): Federated Broad Fetch
            tape_files = list(self.storage_dir.glob("*_state.json"))
            tapes = [p.name.replace("_state.json", "") for p in tape_files]
            
            if not tapes:
                results = self.collection.query(query_texts=[query], n_results=min(top_k * 4, 30))
                if results.get('documents') and results['documents'][0]:
                    docs.extend(results['documents'][0])
                    metas.extend(results['metadatas'][0])
            else:
                per_tape_k = max(3, top_k)
                
                def _fetch_tape(tape_name: str):
                    try:
                        return self.collection.query(
                            query_texts=[query],
                            n_results=per_tape_k,
                            where={"tape": tape_name}
                        )
                    except Exception as e:
                        logger.error(f"Error querying tape '{tape_name}': {e}")
                        return None

                with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                    future_to_tape = {executor.submit(_fetch_tape, tape): tape for tape in tapes}
                    for future in concurrent.futures.as_completed(future_to_tape):
                        res = future.result()
                        if res and res.get('documents') and res['documents'][0]:
                            docs.extend(res['documents'][0])
                            metas.extend(res['metadatas'][0])
        else:
            # Stage 1 (Local): Fetch Standard content if we haven't already filled the quota with summaries
            fetch_k = min(top_k * 4, 30)
            results = self.collection.query(
                query_texts=[query],
                n_results=fetch_k,
                where={"$and": [{"tape": self.loaded_cassette}, {"type": "content"}]}
            )
            if results.get('documents') and results['documents'][0]:
                docs.extend(results['documents'][0])
                metas.extend(results['metadatas'][0])
        
        formatted_results = []
        if not docs:
            return formatted_results

        # Stage 2: Re-Rank Deep or Fast Return
        scored_chunks = []
        if self.use_reranker and self.reranker is not None:
            cross_inp = [[query, doc] for doc in docs]
            scores = self.reranker.predict(cross_inp)
            
            for doc, meta, score in zip(docs, metas, scores):
                scored_chunks.append({
                    "text": meta.get("parent_text", doc),
                    "source": meta.get("source", "Unknown"),
                    "page": meta.get("page", 1),
                    "tape": meta.get("tape", "Unknown"),
                    "rerank_score": float(score)
                })
            
            # Sort by the new re-rank score (highest is best)
            scored_chunks.sort(key=lambda x: x["rerank_score"], reverse=True)
            
        else:
            # Fast Return (Use ChromaDB's native ANN distances if available, assuming they are ordered best to worst)
            dists = results.get('distances')
            distances = dists[0] if dists else [0.0] * len(docs)
            for doc, meta, dist in zip(docs, metas, distances):
                scored_chunks.append({
                    "text": meta.get("parent_text", doc),
                    "source": meta.get("source", "Unknown"),
                    "page": meta.get("page", 1),
                    "tape": meta.get("tape", "Unknown"),
                    "rerank_score": -float(dist) # Invert distance since lower is better, but sorting requires highest
                })
            # ChromaDB already returns them sorted by distance, but we sort to be absolutely sure
            scored_chunks.sort(key=lambda x: x["rerank_score"], reverse=True)
        
        # Deduplicate chunks based on text to prevent returning the same parent multiple times
        seen_texts = set()
        formatted_results = []
        for chunk in scored_chunks:
            if chunk["text"] not in seen_texts:
                seen_texts.add(chunk["text"])
                formatted_results.append(chunk)
                if len(formatted_results) >= top_k:
                    break
            
        return formatted_results