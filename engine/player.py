import re
from pathlib import Path
from typing import List, Dict, Any
import chromadb
import logging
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
        from sentence_transformers import CrossEncoder
        import torch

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
            self.parent_collection = client.get_collection(name=config.get("storage", "parent_collection_name", "cassette_master_parents"))
        except Exception:
            raise FileNotFoundError(f"Unified database not found in {storage_dir}")
            
        self.loaded_cassette = name

    def play(self, query: str, top_k: int = 5, omni: bool = False, intent: str = "SPECIFIC") -> List[Dict[str, Any]]:
        """
        Searches the unified database. If omni=True, performs Federated Retrieval
        across all tapes to prevent density bias, followed by global Cross-Encoder re-ranking.
        Uses the provided 'intent' to trigger Hierarchical Summarization for broad queries.
        """
        if self.collection is None:
            raise ValueError("[!] No cassette inserted. Please insert a cassette first.")

        docs = []
        metas = []
        
        is_broad = (intent == "SUMMARY")
        
        # HIERARCHICAL RAG: Try to fetch pre-computed summaries first for broad queries
        if is_broad:
            logger.debug(f"Broad query detected ('{query}'). Attempting Hierarchical Summary fetch...")
            
            # Step 1: Fetch both the Master Summary AND individual document summaries
            tape_summary_results = self.collection.query(
                query_texts=[query],
                n_results=1,
                where={"type": "tape_summary"}
            )
            
            fetch_k = max(15, top_k * 2) 
            doc_summary_results = self.collection.query(
                query_texts=[query],
                n_results=fetch_k,
                where={"type": "summary"}
            )

            # Step 2: Intelligent Routing
            # If the user specifically asks about the "tape", "all", or the master summary distance is incredibly close, use it.
            # Otherwise, if they ask about "this document" or a specific topic, the individual document summary will have a much better distance score.
            use_master = False
            if tape_summary_results.get('documents') and tape_summary_results['documents'][0]:
                master_dist = tape_summary_results['distances'][0][0] if tape_summary_results.get('distances') else 999.0
                best_doc_dist = doc_summary_results['distances'][0][0] if doc_summary_results.get('distances') and doc_summary_results['distances'][0] else 999.0
                
                # Check for explicit global keywords in the rewritten query
                global_keywords = ["all documents", "the tape", "entire collection", "master summary"]
                if any(kw in query.lower() for kw in global_keywords) or (master_dist < best_doc_dist):
                    use_master = True

            if use_master:
                logger.info("✔ Master Tape Summary selected based on query context.")
                docs.extend(tape_summary_results['documents'][0])
                metas.extend(tape_summary_results['metadatas'][0])
                # We need to set summary_results to tape_summary_results so the distance parsing later works
                summary_results = tape_summary_results 
            elif doc_summary_results.get('documents') and doc_summary_results['documents'][0]:
                logger.debug("Specific document summary request detected. Fetching individual summaries...")
                docs.extend(doc_summary_results['documents'][0])
                metas.extend(doc_summary_results['metadatas'][0])
                summary_results = doc_summary_results

        if omni and self.storage_dir:
            # Stage 1 (Omni): Federated Broad Fetch
            tape_files = list(self.storage_dir.glob("*_state.json"))
            tapes = [p.name.replace("_state.json", "") for p in tape_files]
            
            if not tapes:
                # Only fallback to content if we aren't doing a broad summary search
                if not is_broad:
                    results = self.collection.query(query_texts=[query], n_results=min(top_k * 4, 30))
                    if results.get('documents') and results['documents'][0]:
                        docs.extend(results['documents'][0])
                        metas.extend(results['metadatas'][0])
            else:
                per_tape_k = max(3, top_k)
                
                def _fetch_tape(tape_name: str):
                    try:
                        # If broad, we only want summaries. If not, we want content.
                        where_clause = {"$and": [{"tape": tape_name}, {"type": "summary"}]} if is_broad else {"tape": tape_name}
                        return self.collection.query(
                            query_texts=[query],
                            n_results=per_tape_k,
                            where=where_clause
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
        elif not is_broad:
            # Stage 1 (Local): Fetch Standard content ONLY if it's not a broad summary query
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

        # Retrieve Parent Contexts (The real power of Parent/Child splitting)
        parent_ids = {meta.get("parent_id") for meta in metas if meta and meta.get("parent_id")}
        parent_texts_map = {}
        if parent_ids and hasattr(self, "parent_collection") and self.parent_collection:
            try:
                parent_res = self.parent_collection.get(ids=list(parent_ids))
                if parent_res and parent_res.get("documents"):
                    for p_id, p_doc in zip(parent_res["ids"], parent_res["documents"]):
                        parent_texts_map[p_id] = p_doc
            except Exception as e:
                logger.error(f"Failed to fetch parent chunks: {e}")

        # Stage 2: Re-Rank Deep or Fast Return
        scored_chunks = []
        if self.use_reranker and self.reranker is not None:
            cross_inp = [[query, doc] for doc in docs]
            scores = self.reranker.predict(cross_inp)
            
            # Explicitly free memory, crucial for Apple Silicon (MPS) to prevent RAM ballooning
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                torch.mps.empty_cache()
            
            for doc, meta, score in zip(docs, metas, scores):
                parent_id = meta.get("parent_id")
                final_text = parent_texts_map.get(parent_id, doc) if parent_id else doc
                scored_chunks.append({
                    "text": final_text,
                    "source": meta.get("source", "Unknown"),
                    "page": meta.get("page", "Global") if is_broad else meta.get("page", 1),
                    "tape": meta.get("tape", "Unknown"),
                    "rerank_score": float(score)
                })
            
            # Sort by the new re-rank score (highest is best)
            scored_chunks.sort(key=lambda x: x["rerank_score"], reverse=True)
            
        else:
            # Fast Return (Use ChromaDB's native ANN distances if available, assuming they are ordered best to worst)
            dists = None
            if not is_broad:
                dists = results.get('distances')
            else:
                dists = summary_results.get('distances')
                    
            distances = dists[0] if dists and dists[0] else [0.0] * len(docs)
            for doc, meta, dist in zip(docs, metas, distances):
                parent_id = meta.get("parent_id")
                final_text = parent_texts_map.get(parent_id, doc) if parent_id else doc
                scored_chunks.append({
                    "text": final_text,
                    "source": meta.get("source", "Unknown"),
                    "page": meta.get("page", "Global") if is_broad else meta.get("page", 1),
                    "tape": meta.get("tape", "Unknown"),
                    "rerank_score": -float(dist) # Invert distance since lower is better, but sorting requires highest
                })
            # ChromaDB already returns them sorted by distance, but we sort to be absolutely sure
            scored_chunks.sort(key=lambda x: x["rerank_score"], reverse=True)
        
        # Deduplicate chunks based on text to prevent returning the same parent multiple times
        seen_texts = set()
        formatted_results = []
        # If it's a broad query, we want to return more chunks to cover more documents (up to 15)
        final_k = max(15, top_k) if is_broad else top_k
        
        for chunk in scored_chunks:
            if chunk["text"] not in seen_texts:
                seen_texts.add(chunk["text"])
                formatted_results.append(chunk)
                if len(formatted_results) >= final_k:
                    break
            
        return formatted_results