import faiss
import sqlite3
import re
import hashlib
from pathlib import Path
from typing import List, Optional, Dict, Any, Set, Tuple
import numpy as np
from sentence_transformers import SentenceTransformer
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

class CassetteRecorder:
    """
    Handles the ingestion, chunking, and indexing of raw data.
    Uses FAISS for vectors and SQLite for O(1) memory metadata storage.
    Now supports Appending and File Hashing to prevent duplicate embedding.
    """
    def __init__(
        self, 
        model_name: str = 'all-MiniLM-L6-v2', 
        chunk_size: int = 500, 
        chunk_overlap: int = 50
    ):
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size, 
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ".", " ", ""]
        )
        self.index: Optional[faiss.Index] = None
        self.chunks: List[str] = []
        self.metadata: List[Dict[str, Any]] = []
        self.known_hashes: Set[str] = set()
        self.new_hashes: List[Tuple[str, str]] = []
        self.start_id: int = 0

    def _sanitize_name(self, name: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def load_tape(self, name: str, input_dir: Path) -> None:
        """Loads an existing tape to append new files to it."""
        name = self._sanitize_name(name)
        cassette_path = input_dir / f"{name}.faiss"
        db_path = input_dir / f"{name}.db"

        if cassette_path.exists() and db_path.exists():
            conn = sqlite3.connect(str(db_path))
            cursor = conn.cursor()
            
            # Verify the embedding model matches to prevent C++ FAISS crashes
            try:
                cursor.execute("CREATE TABLE IF NOT EXISTS tape_info (key TEXT PRIMARY KEY, value TEXT)")
                result = cursor.execute("SELECT value FROM tape_info WHERE key='model_name'").fetchone()
                if result and result[0] != self.model_name:
                    conn.close()
                    raise ValueError(
                        f"Model mismatch! Tape '{name}' was recorded with '{result[0]}', "
                        f"but Recorder is using '{self.model_name}'. "
                        "FAISS indices are tied to specific vector dimensions and cannot be mixed."
                    )
            except sqlite3.OperationalError:
                pass # Legacy tape without tape_info
                
            self.index = faiss.read_index(str(cassette_path)) # type: ignore
            
            # Ensure the files tracking table exists
            cursor.execute("CREATE TABLE IF NOT EXISTS files (hash TEXT PRIMARY KEY, source TEXT)")
            self.known_hashes = {row[0] for row in cursor.execute("SELECT hash FROM files").fetchall()}
            
            self.start_id = self.index.ntotal
            conn.close()
            print(f"[*] Loaded existing tape '{name}' with {self.start_id} chunks. Ready to append.")
        else:
            self.known_hashes = set()
            self.start_id = 0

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

    def record_directory(self, data_path: Path) -> None:
        if not data_path.exists():
            raise FileNotFoundError(f"Data path {data_path} does not exist.")

        all_text_chunks = []
        all_metadata = []
        extensions = [".txt", ".md", ".pdf"]
        files_processed = 0
        
        for ext in extensions:
            for file_path in data_path.glob(f"*{ext}"):
                
                # Check file hash to avoid duplicate processing
                file_hash = self._calculate_hash(file_path)
                if file_hash in self.known_hashes:
                    continue # Skip! Already indexed.
                
                doc_parts = self._load_pdf(file_path) if ext == ".pdf" else self._load_text(file_path)
                
                for part in doc_parts:
                    file_chunks = self.text_splitter.split_text(part["text"])
                    all_text_chunks.extend(file_chunks)
                    
                    for _ in file_chunks:
                        all_metadata.append({
                            "source": part["source"],
                            "page": part["page"]
                        })
                
                self.new_hashes.append((file_hash, file_path.name))
                files_processed += 1

        if not all_text_chunks:
            if files_processed == 0:
                print("[*] No new documents found to index. Tape is up-to-date.")
            return

        print(f"[*] Indexed {files_processed} new documents ({len(all_text_chunks)} chunks).")
        self.chunks = all_text_chunks
        self.metadata = all_metadata
        self._build_index()

    def _build_index(self) -> None:
        if not self.chunks:
            return
            
        vectors = self.model.encode(self.chunks)
        dimension = vectors.shape[1]
        
        if self.index is None:
            self.index = faiss.IndexFlatL2(dimension)
            
        self.index.add(vectors.astype('float32')) # type: ignore

    def save_cassette(self, name: str, output_dir: Path) -> None:
        """
        Persists the index securely. FAISS stores vectors, SQLite stores text and metadata.
        Appends to existing files if they exist.
        """
        if not self.chunks:
            return # Nothing new to save
            
        index = self.index
        if index is None:
            return
            
        name = self._sanitize_name(name)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        cassette_path = output_dir / f"{name}.faiss"
        db_path = output_dir / f"{name}.db"

        # Save Vectors (FAISS overwrite the entire file with the appended memory index)
        faiss.write_index(index, str(cassette_path)) # type: ignore

        # Append Metadata to SQLite
        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY,
                text TEXT NOT NULL,
                source TEXT NOT NULL,
                page INTEGER NOT NULL
            )
        ''')
        cursor.execute("CREATE TABLE IF NOT EXISTS files (hash TEXT PRIMARY KEY, source TEXT)")
        cursor.execute("CREATE TABLE IF NOT EXISTS tape_info (key TEXT PRIMARY KEY, value TEXT)")
        
        # Save model signature
        cursor.execute("INSERT OR REPLACE INTO tape_info (key, value) VALUES ('model_name', ?)", (self.model_name,))
        
        # Insert all NEW chunks and their metadata
        data_to_insert = [
            (self.start_id + i, chunk, meta["source"], meta["page"]) 
            for i, (chunk, meta) in enumerate(zip(self.chunks, self.metadata))
        ]
        
        cursor.executemany('INSERT INTO chunks (id, text, source, page) VALUES (?, ?, ?, ?)', data_to_insert)
        cursor.executemany('INSERT INTO files (hash, source) VALUES (?, ?)', self.new_hashes)
        
        conn.commit()
        conn.close()
        print(f"[+] Cassette '{name}' updated successfully in {output_dir}")
