import os
import re
import hashlib
import logging
from pathlib import Path
from typing import List, Dict, Any, Set
from engine.config import config
import json
import concurrent.futures
import multiprocessing
import psutil

logger = logging.getLogger("CassetteAI")

class CassetteRecorder:
    """
    Handles ingestion into a Unified Omni-Collection (V3 Architecture).
    Supports True Sync, Markdown Parsing, and Native DB State Tracking.
    """
    def __init__(
        self, 
        chunk_size: int = None, 
        chunk_overlap: int = None
    ):
        from langchain_text_splitters import MarkdownTextSplitter
        chunk_size = chunk_size or config.get("ingestion", "chunk_size", 1000)
        chunk_overlap = chunk_overlap or config.get("ingestion", "chunk_overlap", 100)
        
        
        self.parent_splitter = MarkdownTextSplitter(
            chunk_size=chunk_size, 
            chunk_overlap=chunk_overlap
        )
        self.child_splitter = MarkdownTextSplitter(
            chunk_size=int(chunk_size * 0.4),
            chunk_overlap=int(chunk_overlap / 2)
        )
        
        self.collection_name = config.get("storage", "collection_name", "cassette_master")
        self.parent_collection_name = f"{self.collection_name}_parents"
        self.file_collection_name = f"{self.collection_name}_files"

    def _sanitize_name(self, name: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def _calculate_hash(self, file_path: Path) -> str:
        hasher = hashlib.md5()
        with open(file_path, 'rb') as f:
            buf = f.read(65536)
            while len(buf) > 0:
                hasher.update(buf)
                buf = f.read(65536)
        return hasher.hexdigest()

    def _load_pdf(self, file_path: Path) -> List[Dict[str, Any]]:
        import pymupdf4llm
        import fitz
        pages_data = []
        try:
            doc = fitz.open(file_path)
            total_pages = len(doc)
            batch_size = 25 
            
            for start_idx in range(0, total_pages, batch_size):
                end_idx = min(start_idx + batch_size, total_pages)
                page_numbers = list(range(start_idx, end_idx))
                
                chunks = pymupdf4llm.to_markdown(doc, pages=page_numbers, page_chunks=True)
                for chunk in chunks:
                    text = chunk.get("text", "")
                    if text and text.strip():
                        page_num = chunk.get("metadata", {}).get("page_number", 1)
                        pages_data.append({"text": text, "source": file_path.name, "page": page_num})
            
            doc.close()
            return pages_data
        except Exception as e:
            raise RuntimeError(f"PyMuPDF4LLM parsing failed: {e}")

    def _load_text(self, file_path: Path) -> List[Dict[str, Any]]:
        try:
            text = file_path.read_text(encoding='utf-8')
            if text and text.strip():
                 return [{"text": text, "source": file_path.name, "page": 1}]
            return []
        except Exception as e:
            raise RuntimeError(f"Text encoding/reading failed: {e}")

    def _process_file(self, file_name: str, file_path: Path, tape_name: str) -> dict:
        """Extracts text, parses Markdown/PDF, and splits into Parent/Child chunks."""
        ext = file_path.suffix.lower()
        doc_parts = self._load_pdf(file_path) if ext == ".pdf" else self._load_text(file_path)
        
        # Collect full text for summarization
        full_text = "\n\n".join([part["text"] for part in doc_parts])

        result = {
            "file_name": file_name, 
            "full_text": full_text,
            "ids": [], "documents": [], "metadatas": [],
            "parents": {}, # Map of parent_id -> parent_text
            "parent_metadatas": {} # Map of parent_id -> metadata
        }
        if not doc_parts:
            return result

        global_chunk_counter = 0
        for part in doc_parts:
            parent_chunks = self.parent_splitter.split_text(part["text"])
            for parent_text in parent_chunks:
                # Deterministic parent_id based on text hash to prevent duplication
                parent_id = hashlib.md5(parent_text.encode('utf-8')).hexdigest()
                result["parents"][parent_id] = parent_text
                result["parent_metadatas"][parent_id] = {
                    "source": part["source"],
                    "tape": tape_name
                }
                
                child_chunks = self.child_splitter.split_text(parent_text)
                for chunk in child_chunks:
                    chunk_id = f"{tape_name}-{file_name}-c{global_chunk_counter}"
                    result["ids"].append(chunk_id)
                    # Embed the small child chunk for high-accuracy retrieval
                    result["documents"].append(chunk)
                    result["metadatas"].append({
                        "source": part["source"],
                        "page": part["page"],
                        "tape": tape_name,
                        "parent_id": parent_id, # normalized reference
                        "type": "content"
                    })
                    global_chunk_counter += 1
        return result

    def _get_available_memory_gb(self) -> float:
        """Correctly detects available RAM even inside Docker containers (cgroups)."""
        # Try to get container memory limit (cgroup v2)
        try:
            with open("/sys/fs/cgroup/memory.max", "r") as f:
                limit = f.read().strip()
                if limit != "max":
                    limit_bytes = int(limit)
                    # Get current usage
                    with open("/sys/fs/cgroup/memory.current", "r") as f_usage:
                        usage_bytes = int(f_usage.read().strip())
                    return max(0.0, (limit_bytes - usage_bytes) / (1024**3))
        except (FileNotFoundError, ValueError):
            pass

        # Fallback to cgroup v1
        try:
            with open("/sys/fs/cgroup/memory/memory.limit_in_bytes", "r") as f:
                limit_bytes = int(f.read().strip())
                if limit_bytes < 9223372036854771712: # Check if it's not a ridiculously large number (no limit)
                    with open("/sys/fs/cgroup/memory/memory.usage_in_bytes", "r") as f_usage:
                        usage_bytes = int(f_usage.read().strip())
                    return max(0.0, (limit_bytes - usage_bytes) / (1024**3))
        except (FileNotFoundError, ValueError):
            pass

        # Default fallback to psutil (might return host info in Docker)
        return psutil.virtual_memory().available / (1024**3)

    def record_directory(self, tape_name: str, data_path: Path, storage_dir: Path, retry_failed: bool = False, synthesizer=None) -> None:
        import chromadb
        if not data_path.exists():
            raise FileNotFoundError(f"Data path {data_path} does not exist.")

        tape_name = self._sanitize_name(tape_name)
        storage_dir.mkdir(parents=True, exist_ok=True)
        
        dlq_path = storage_dir / f"{tape_name}_ingestion_errors.json"
                
        retry_targets = set()
        if retry_failed:
            if not dlq_path.exists():
                logger.info(f"No Dead Letter Queue found at {dlq_path}. Nothing to retry.")
                return
            try:
                from filelock import FileLock
                with FileLock(str(dlq_path) + ".lock"):
                    with open(dlq_path, 'r', encoding='utf-8') as f:
                        failed_entries = json.load(f)
                        retry_targets = {entry["file"] for entry in failed_entries}
            except Exception as e:
                logger.error(f"Could not read DLQ file: {e}")
                return
            if not retry_targets:
                logger.info("DLQ is empty. Nothing to retry.")
                return
        else:
            # Clear old DLQ on a fresh record run
            if dlq_path.exists():
                dlq_path.unlink()
                
        client = chromadb.PersistentClient(path=str(storage_dir))
        # Child Collection (Vectors)
        collection = client.get_or_create_collection(name=self.collection_name)
        
        # Parent Collection (Pure Storage, no embedding needed but we use a collection for consistency)
        # We don't specify an embedding function here to let Chroma use its default or skip it
        parent_collection = client.get_or_create_collection(
            name=self.parent_collection_name
        )
        
        # File Collection (Replaces state.json, uses SQLite native concurrency)
        file_collection = client.get_or_create_collection(
            name=self.file_collection_name
        )
        
        # Load State from DB
        try:
            file_data = file_collection.get(where={"tape": tape_name}, include=["metadatas"])
            state = {meta["source"]: meta["hash"] for meta in file_data.get("metadatas", [])} if file_data else {}
        except Exception as e:
            logger.warning(f"Could not load state from file collection: {e}")
            state = {}

        extensions = config.get("ingestion", "extensions", [".txt", ".md", ".pdf"])
        files_processed = 0
        total_chunks = 0
        pruned_files = 0
        
        disk_files = {}
        for ext in extensions:
            for file_path in data_path.glob(f"*{ext}"):
                if retry_failed and file_path.name not in retry_targets:
                    continue
                disk_files[file_path.name] = file_path

        if not retry_failed:
            deleted_files = [f for f in state.keys() if f not in disk_files]
            for deleted_file in deleted_files:
                logger.info(f"True Sync: File '{deleted_file}' deleted from disk. Pruning from unified DB...")
                collection.delete(where={"$and": [{"source": deleted_file}, {"tape": tape_name}]})
                parent_collection.delete(where={"$and": [{"source": deleted_file}, {"tape": tape_name}]})
                file_collection.delete(where={"$and": [{"source": deleted_file}, {"tape": tape_name}]})
                del state[deleted_file]
                pruned_files += 1

        files_to_process = []
        for file_name, file_path in disk_files.items():
            file_hash = self._calculate_hash(file_path)
            if state.get(file_name) == file_hash:
                continue

            if file_name in state:
                logger.info(f"True Sync: File '{file_name}' was modified. Pruning old chunks...")
                collection.delete(where={"$and": [{"source": file_name}, {"tape": tape_name}]})
                parent_collection.delete(where={"$and": [{"source": file_name}, {"tape": tape_name}]})
                # file_collection upsert will naturally overwrite the hash metadata

            files_to_process.append((file_name, file_path, file_hash))

        
        failed_files = []
        
        if files_to_process:
            # 🧠 SMART WORKER SCALING: Prevent OOM Crashes
            # PyMuPDF4LLM layout analysis can spike RAM usage. 
            # We estimate ~1.5GB - 2GB of RAM needed per heavy process.
            available_ram_gb = self._get_available_memory_gb()
            
            # Theoretical max based on CPU cores
            cpu_cap = min(multiprocessing.cpu_count(), 8) if multiprocessing.cpu_count() else 4
            # Strict safety cap based on free RAM (leaving 1GB buffer for the OS)
            ram_cap = max(1, int((available_ram_gb - 1.0) / 2.0))
            
            workers = min(cpu_cap, ram_cap)
            
            logger.info(f"System Check: {available_ram_gb:.1f}GB RAM available.")
            logger.info(f"Throttling ingestion to {workers} parallel workers to prevent OOM crash.")
            
            with concurrent.futures.ProcessPoolExecutor(
                max_workers=workers,
                mp_context=multiprocessing.get_context("spawn"),
                max_tasks_per_child=5
            ) as executor:
                future_to_file = {
                    executor.submit(self._process_file, file_name, file_path, tape_name): (file_name, file_hash)
                    for file_name, file_path, file_hash in files_to_process
                }
                
                document_summaries_for_tape = []
                
                for future in concurrent.futures.as_completed(future_to_file):
                    file_name, file_hash = future_to_file[future]
                    try:
                        result = future.result()
                        if result["ids"]:
                            # 1. Upsert unique parents first
                            parent_ids = list(result["parents"].keys())
                            parent_texts = list(result["parents"].values())
                            parent_metas = list(result["parent_metadatas"].values())
                            parent_collection.upsert(
                                ids=parent_ids,
                                documents=parent_texts,
                                metadatas=parent_metas
                            )

                            # 2. Upsert children (normalized)
                            collection.upsert(
                                ids=result["ids"], 
                                documents=result["documents"], 
                                metadatas=result["metadatas"]
                            )
                            
                            # 3. Generate and store document summary if synthesizer is provided
                            if synthesizer and result["full_text"].strip():
                                logger.info(f"Hierarchical RAG: Generating global summary for '{file_name}'...")
                                summary = synthesizer.summarize(result["full_text"])
                                if summary:
                                    document_summaries_for_tape.append(summary)
                                    summary_id = f"{tape_name}-{file_name}-summary"
                                    collection.upsert(
                                        ids=[summary_id],
                                        documents=[f"GLOBAL SUMMARY OF {file_name}:\n{summary}"],
                                        metadatas=[{
                                            "source": file_name,
                                            "page": 1,
                                            "tape": tape_name,
                                            "type": "summary"
                                        }]
                                    )
                            
                            files_processed += 1
                            total_chunks += len(result["ids"])
                            
                        # 4. Upsert the state hash into the SQLite-backed file collection
                        file_collection.upsert(
                            ids=[f"{tape_name}-{file_name}"],
                            documents=["file state"], # dummy doc
                            metadatas=[{"source": file_name, "hash": file_hash, "tape": tape_name}]
                        )

                            
                    except Exception as e:
                        error_msg = str(e)
                        logger.error(f"Failed to process '{file_name}': {error_msg}")
                        failed_files.append({"file": file_name, "error": error_msg})
                        
                # 5. [REDUCE PHASE] Generate Master Tape Summary
                if synthesizer and document_summaries_for_tape:
                    logger.info(f"Hierarchical RAG: Generating Master Tape Summary for '{tape_name}' from {len(document_summaries_for_tape)} document summaries...")
                    master_summary = synthesizer.summarize_tape(document_summaries_for_tape, tape_name)
                    if master_summary:
                        collection.upsert(
                            ids=[f"{tape_name}-master-summary"],
                            documents=[f"MASTER OVERVIEW OF TAPE '{tape_name}':\n{master_summary}"],
                            metadatas=[{
                                "source": f"Tape: {tape_name}",
                                "page": "Master",
                                "tape": tape_name,
                                "type": "tape_summary"
                            }]
                        )
                        logger.info("✔ Master Tape Summary generated and stored successfully.")
            
            if failed_files:
                from filelock import FileLock
                dlq_path = storage_dir / f"{tape_name}_ingestion_errors.json"
                with FileLock(str(dlq_path) + ".lock"):
                    with open(dlq_path, 'w', encoding='utf-8') as f:
                        json.dump(failed_files, f, indent=4)
                logger.warning(f"⚠️ {len(failed_files)} documents failed to parse. See DLQ report at: {dlq_path}")

        if files_processed == 0 and pruned_files == 0 and not failed_files:
            logger.info("No documents found to index or prune. Tape is perfectly synced.")
        else:
            logger.info(f"Tape '{tape_name}' synced successfully! (Upserted {files_processed} files, Pruned {pruned_files} files).")
