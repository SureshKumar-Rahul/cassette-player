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
    Handles the ingestion, chunking, and indexing of raw data into ChromaDB.
    Supports True Sync (Pruning deleted files), Upserts (Living Documents), 
    and Intelligent Parsing (Markdown formatting for PDFs).
    """
    def __init__(
        self, 
        chunk_size: int = 1000, 
        chunk_overlap: int = 100
    ):
        # We now use an explicit MarkdownTextSplitter to respect headers and tables
        self.text_splitter = MarkdownTextSplitter(
            chunk_size=chunk_size, 
            chunk_overlap=chunk_overlap
        )

    def _sanitize_name(self, name: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def _calculate_hash(self, file_path: Path) -> str:
        """Calculates MD5 hash of a file."""
        hasher = hashlib.md5()
        with open(file_path, 'rb') as f:
            buf = f.read(65536)
            while len(buf) > 0:
                hasher.update(buf)
                buf = f.read(65536)
        return hasher.hexdigest()

    def _load_pdf(self, file_path: Path) -> List[Dict[str, Any]]:
        """Intelligently converts PDF to Markdown, preserving tables and structure."""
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
        """Loads plain text or Markdown directly."""
        try:
            text = file_path.read_text(encoding='utf-8')
            if text and text.strip():
                 return [{"text": text, "source": file_path.name, "page": 1}]
            return []
        except Exception as e:
            print(f"[!] Error loading text file {file_path.name}: {e}")
            return []

    def record_directory(self, tape_name: str, data_path: Path, storage_dir: Path) -> None:
        if not data_path.exists():
            raise FileNotFoundError(f"Data path {data_path} does not exist.")

        tape_name = self._sanitize_name(tape_name)
        storage_dir.mkdir(parents=True, exist_ok=True)
        
        # Load State File (Solves OOM Metadata fetching crash)
        state_file = storage_dir / f"{tape_name}_state.json"
        state = {}
        if state_file.exists():
            try:
                with open(state_file, 'r', encoding='utf-8') as f:
                    state = json.load(f)
            except json.JSONDecodeError:
                pass
                
        client = chromadb.PersistentClient(path=str(storage_dir))
        collection = client.get_or_create_collection(name=tape_name)

        extensions = [".txt", ".md", ".pdf"]
        files_processed = 0
        total_chunks = 0
        pruned_files = 0
        
        # 1. Scan Disk and Hash Files
        disk_files = {}
        for ext in extensions:
            for file_path in data_path.glob(f"*{ext}"):
                disk_files[file_path.name] = file_path

        # 2. Prune Deleted Files (True Sync without OOM)
        deleted_files = [f for f in state.keys() if f not in disk_files]
        for deleted_file in deleted_files:
            print(f"[!] True Sync: File '{deleted_file}' deleted from disk. Pruning from DB...")
            collection.delete(where={"source": deleted_file})
            del state[deleted_file]
            pruned_files += 1

        # 3. Process New or Modified Files
        for file_name, file_path in disk_files.items():
            file_hash = self._calculate_hash(file_path)
            
            # Skip if identical
            if state.get(file_name) == file_hash:
                continue

            # If modified (hash changed), we must explicitly delete old chunks first to prevent ghost data!
            if file_name in state:
                print(f"[*] True Sync: File '{file_name}' was modified. Pruning old chunks...")
                collection.delete(where={"source": file_name})

            print(f"[*] Indexing new/modified document: {file_name}...")
            ext = file_path.suffix.lower()
            doc_parts = self._load_pdf(file_path) if ext == ".pdf" else self._load_text(file_path)
            
            if not doc_parts:
                state[file_name] = file_hash # Track it so we don't keep trying
                continue

            ids = []
            documents = []
            metadatas = []
            
            for part in doc_parts:
                file_chunks = self.text_splitter.split_text(part["text"])
                
                for chunk_idx, chunk in enumerate(file_chunks):
                    chunk_id = f"{file_name}-p{part['page']}-c{chunk_idx}"
                    ids.append(chunk_id)
                    documents.append(chunk)
                    metadatas.append({
                        "source": part["source"],
                        "page": part["page"]
                    })
            
            if ids:
                collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
                files_processed += 1
                total_chunks += len(ids)
            
            # Update state with new hash
            state[file_name] = file_hash

        # 4. Save State File
        with open(state_file, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=4)

        if files_processed == 0 and pruned_files == 0:
            print("[*] No documents found to index or prune. Tape is perfectly synced.")
        else:
            print(f"[+] Tape '{tape_name}' synced successfully! (Upserted {files_processed} files, Pruned {pruned_files} files).")
