import re
from pathlib import Path
from typing import List, Dict, Any
import chromadb
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

class CassetteRecorder:
    """
    Handles the ingestion, chunking, and indexing of raw data into ChromaDB.
    Supports True Upserts and living documents natively.
    """
    def __init__(
        self, 
        chunk_size: int = 500, 
        chunk_overlap: int = 50
    ):
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size, 
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ".", " ", ""]
        )

    def _sanitize_name(self, name: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def _load_pdf(self, file_path: Path) -> List[Dict[str, Any]]:
        pages_data = []
        try:
            reader = PdfReader(file_path)
            for i, page in enumerate(reader.pages):
                text = page.extract_text()
                if text and text.strip():
                    pages_data.append({"text": text, "source": file_path.name, "page": i + 1})
            return pages_data
        except Exception as e:
            print(f"[!] Error loading PDF {file_path.name}: {e}")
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
        
        for ext in extensions:
            for file_path in data_path.glob(f"*{ext}"):
                doc_parts = self._load_pdf(file_path) if ext == ".pdf" else self._load_text(file_path)
                
                # If the document couldn't be loaded or is empty, skip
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

        if files_processed == 0:
            print("[*] No documents found to index.")
        else:
            print(f"[+] Tape '{tape_name}' updated successfully with {files_processed} documents ({total_chunks} chunks).")
