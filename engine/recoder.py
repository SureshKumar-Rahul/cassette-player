import os
import re
import json
import hashlib
from pathlib import Path
from typing import List, Dict, Any, Set
import chromadb
from langchain_text_splitters import MarkdownTextSplitter
import pymupdf4llm

class CassetteRecorder:
    """
    Handles ingestion into a Unified Omni-Collection (V3 Architecture).
    Supports Atomic State Saves, True Sync, and Markdown Parsing.
    """
    def __init__(
        self, 
        chunk_size: int = 1000, 
        chunk_overlap: int = 100
    ):
        self.text_splitter = MarkdownTextSplitter(
            chunk_size=chunk_size, 
            chunk_overlap=chunk_overlap
        )
        self.collection_name = "cassette_master"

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
        pages_data = []
        try:
            chunks = pymupdf4llm.to_markdown(str(file_path), page_chunks=True)
            for chunk in chunks:
                text = chunk.get("text", "")
                if text and text.strip():
                    page_num = chunk.get("metadata", {}).get("page", 1)
                    pages_data.append({"text": text, "source": file_path.name, "page": page_num})
            return pages_data
        except Exception as e:
            print(f"[!] Error loading PDF {file_path.name} with PyMuPDF4LLM: {e}")
            return []

    def _load_text(self, file_path: Path) -> List[Dict[str, Any]]:
        try:
            text = file_path.read_text(encoding='utf-8')
            if text and text.strip():
                 return [{"text": text, "source": file_path.name, "page": 1}]
            return []
        except Exception as e:
            print(f"[!] Error loading text file {file_path.name}: {e}")
            return []

    def _save_state_atomically(self, state: dict, file_path: Path):
        tmp_path = file_path.with_suffix(".tmp")
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=4)
        os.replace(tmp_path, file_path)

    def _process_file(self, file_name: str, file_path: Path, tape_name: str) -> dict:
        """Extracts text, parses Markdown/PDF, and splits into chunks."""
        ext = file_path.suffix.lower()
        doc_parts = self._load_pdf(file_path) if ext == ".pdf" else self._load_text(file_path)
        
        result = {"file_name": file_name, "ids": [], "documents": [], "metadatas": []}
        if not doc_parts:
            return result

        for part in doc_parts:
            file_chunks = self.text_splitter.split_text(part["text"])
            for chunk_idx, chunk in enumerate(file_chunks):
                chunk_id = f"{tape_name}-{file_name}-p{part['page']}-c{chunk_idx}"
                result["ids"].append(chunk_id)
                result["documents"].append(chunk)
                result["metadatas"].append({
                    "source": part["source"],
                    "page": part["page"],
                    "tape": tape_name
                })
        return result

    def record_directory(self, tape_name: str, data_path: Path, storage_dir: Path) -> None:
        if not data_path.exists():
            raise FileNotFoundError(f"Data path {data_path} does not exist.")

        tape_name = self._sanitize_name(tape_name)
        storage_dir.mkdir(parents=True, exist_ok=True)
        
        # Load State File per-tape
        state_file = storage_dir / f"{tape_name}_state.json"
        state = {}
        if state_file.exists():
            try:
                with open(state_file, 'r', encoding='utf-8') as f:
                    state = json.load(f)
            except json.JSONDecodeError:
                pass
                
        client = chromadb.PersistentClient(path=str(storage_dir))
        # V3: Unified Omni-Collection
        collection = client.get_or_create_collection(name=self.collection_name)

        extensions = [".txt", ".md", ".pdf"]
        files_processed = 0
        total_chunks = 0
        pruned_files = 0
        
        # 1. Scan Disk and Hash Files
        disk_files = {}
        for ext in extensions:
            for file_path in data_path.glob(f"*{ext}"):
                disk_files[file_path.name] = file_path

        # 2. Prune Deleted Files (True Sync)
        deleted_files = [f for f in state.keys() if f not in disk_files]
        for deleted_file in deleted_files:
            print(f"[!] True Sync: File '{deleted_file}' deleted from disk. Pruning from unified DB...")
            # We must filter by source AND tape to be safe
            collection.delete(where={"$and": [{"source": deleted_file}, {"tape": tape_name}]})
            del state[deleted_file]
            pruned_files += 1
            self._save_state_atomically(state, state_file)

        # 3. Queue New or Modified Files
        files_to_process = []
        for file_name, file_path in disk_files.items():
            file_hash = self._calculate_hash(file_path)
            
            # Skip if identical
            if state.get(file_name) == file_hash:
                continue

            # If modified, purge old chunks explicitly
            if file_name in state:
                print(f"[*] True Sync: File '{file_name}' was modified. Pruning old chunks...")
                collection.delete(where={"$and": [{"source": file_name}, {"tape": tape_name}]})

            files_to_process.append((file_name, file_path, file_hash))

        import concurrent.futures
        
        if files_to_process:
            print(f"[*] Parsing {len(files_to_process)} new/modified documents in parallel...")
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future_to_file = {
                    executor.submit(self._process_file, file_name, file_path, tape_name): (file_name, file_hash)
                    for file_name, file_path, file_hash in files_to_process
                }
                
                for future in concurrent.futures.as_completed(future_to_file):
                    file_name, file_hash = future_to_file[future]
                    try:
                        result = future.result()
                        if result["ids"]:
                            collection.upsert(
                                ids=result["ids"], 
                                documents=result["documents"], 
                                metadatas=result["metadatas"]
                            )
                            files_processed += 1
                            total_chunks += len(result["ids"])
                            
                        # 4. Save State Incrementally (Atomic Write prevents Ctrl+C corruption)
                        state[file_name] = file_hash
                        self._save_state_atomically(state, state_file)
                    except Exception as e:
                        print(f"[!] Error processing {file_name}: {e}")

        if files_processed == 0 and pruned_files == 0:
            print("[*] No documents found to index or prune. Tape is perfectly synced.")
        else:
            print(f"[+] Tape '{tape_name}' synced successfully! (Upserted {files_processed} files, Pruned {pruned_files} files).")