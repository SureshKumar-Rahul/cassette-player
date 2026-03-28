import re
from pathlib import Path
from typing import List, Dict, Any, Set
import chromadb
from langchain_text_splitters import RecursiveCharacterTextSplitter
import pymupdf4llm

class CassetteRecorder:
    """
    Handles the ingestion, chunking, and indexing of raw data into ChromaDB.
    Supports True Sync (Pruning deleted files), Upserts (Living Documents), 
    and Intelligent Parsing (Markdown formatting for PDFs).
    """
    def __init__(
        self, 
        chunk_size: int = 500, 
        chunk_overlap: int = 50
    ):
        # We now use a Markdown-friendly splitter since we convert PDFs to Markdown
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size, 
            chunk_overlap=chunk_overlap,
            separators=["\n## ", "\n### ", "\n#### ", "\n\n", "\n", ".", " ", ""]
        )

    def _sanitize_name(self, name: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def _load_pdf(self, file_path: Path) -> List[Dict[str, Any]]:
        """Intelligently converts PDF to Markdown, preserving tables and structure."""
        pages_data = []
        try:
            # page_chunks=True returns a list of dicts with 'text' and 'metadata'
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

    def _prune_deleted_files(self, collection: chromadb.Collection, disk_files: Set[str]) -> int:
        """
        True Sync Engine: Checks ChromaDB for documents that no longer exist on disk
        and deletes them natively to prevent ghost data and hallucinations.
        """
        try:
            # Query the database for existing metadata to find current sources
            existing_data = collection.get(include=["metadatas"])
            db_files = set()
            if existing_data and "metadatas" in existing_data and existing_data["metadatas"]:
                for meta in existing_data["metadatas"]:
                    if meta and "source" in meta:
                        db_files.add(meta["source"])
            
            deleted_files = db_files - disk_files
            
            pruned_count = 0
            for deleted_file in deleted_files:
                print(f"[!] True Sync: File '{deleted_file}' deleted from disk. Pruning from DB...")
                collection.delete(where={"source": deleted_file})
                pruned_count += 1
                
            return pruned_count
        except Exception as e:
            print(f"[!] Error during True Sync pruning phase: {e}")
            return 0

    def record_directory(self, tape_name: str, data_path: Path, storage_dir: Path) -> None:
        if not data_path.exists():
            raise FileNotFoundError(f"Data path {data_path} does not exist.")

        tape_name = self._sanitize_name(tape_name)
        storage_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize ChromaDB client pointing to our local storage dir
        client = chromadb.PersistentClient(path=str(storage_dir))
        
        # Get or create the specific "tape"
        collection = client.get_or_create_collection(name=tape_name)

        extensions = [".txt", ".md", ".pdf"]
        files_processed = 0
        total_chunks = 0
        
        disk_files = set()
        
        # Scan the disk first
        for ext in extensions:
            for file_path in data_path.glob(f"*{ext}"):
                disk_files.add(file_path.name)
                
                doc_parts = self._load_pdf(file_path) if ext == ".pdf" else self._load_text(file_path)
                
                if not doc_parts:
                    continue

                ids = []
                documents = []
                metadatas = []
                
                for part in doc_parts:
                    file_chunks = self.text_splitter.split_text(part["text"])
                    
                    for chunk_idx, chunk in enumerate(file_chunks):
                        # Deterministic ID based on filename, page, and chunk index
                        chunk_id = f"{file_path.name}-p{part['page']}-c{chunk_idx}"
                        
                        ids.append(chunk_id)
                        documents.append(chunk)
                        metadatas.append({
                            "source": part["source"],
                            "page": part["page"]
                        })
                
                if ids:
                    # Upsert handles inserting new chunks AND updating existing ones automatically
                    collection.upsert(
                        ids=ids,
                        documents=documents,
                        metadatas=metadatas
                    )
                    files_processed += 1
                    total_chunks += len(ids)

        # Perform True Sync: Delete chunks belonging to files removed from disk
        pruned_files = self._prune_deleted_files(collection, disk_files)

        if files_processed == 0 and pruned_files == 0:
            print("[*] No documents found to index or prune.")
        else:
            print(f"[+] Tape '{tape_name}' updated successfully! (Upserted {files_processed} files, Pruned {pruned_files} ghost files).")
