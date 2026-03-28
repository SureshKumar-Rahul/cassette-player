import faiss
import sqlite3
import re
from pathlib import Path
from typing import List, Optional
import numpy as np
from sentence_transformers import SentenceTransformer
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

class CassetteRecorder:
    """
    Handles the ingestion, chunking, and indexing of raw data.
    Uses FAISS for vectors and SQLite for O(1) memory metadata storage.
    """
    def __init__(
        self, 
        model_name: str = 'all-MiniLM-L6-v2', 
        chunk_size: int = 500, 
        chunk_overlap: int = 50
    ):
        self.model = SentenceTransformer(model_name)
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size, 
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ".", " ", ""]
        )
        self.index: Optional[faiss.Index] = None
        self.chunks: List[str] = []

    def _load_pdf(self, file_path: Path) -> str:
        try:
            reader = PdfReader(file_path)
            return "\n".join([page.extract_text() for page in reader.pages])
        except Exception as e:
            print(f"[!] Error loading PDF {file_path.name}: {e}")
            return ""

    def _load_text(self, file_path: Path) -> str:
        try:
            return file_path.read_text(encoding='utf-8')
        except Exception as e:
            print(f"[!] Error loading text file {file_path.name}: {e}")
            return ""

    def record_directory(self, data_path: Path) -> None:
        if not data_path.exists():
            raise FileNotFoundError(f"Data path {data_path} does not exist.")

        all_text_chunks = []
        extensions = [".txt", ".md", ".pdf"]
        
        for ext in extensions:
            for file_path in data_path.glob(f"*{ext}"):
                content = self._load_pdf(file_path) if ext == ".pdf" else self._load_text(file_path)
                if content.strip():
                    file_chunks = self.text_splitter.split_text(content)
                    all_text_chunks.extend(file_chunks)

        if not all_text_chunks:
            raise ValueError("[!] No documents found to index.")

        self.chunks = all_text_chunks
        self._build_index()

    def _build_index(self) -> None:
        vectors = self.model.encode(self.chunks)
        dimension = vectors.shape[1]
        self.index = faiss.IndexFlatL2(dimension)
        self.index.add(vectors.astype('float32')) # type: ignore

    def _sanitize_name(self, name: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def save_cassette(self, name: str, output_dir: Path) -> None:
        """
        Persists the index securely. FAISS stores vectors, SQLite stores the text.
        """
        index = self.index
        if index is None or not self.chunks:
            raise ValueError("No index or chunks found to save. Run record_directory first.")
        
        name = self._sanitize_name(name)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        cassette_path = output_dir / f"{name}.faiss"
        db_path = output_dir / f"{name}.db"

        # Save Vectors
        faiss.write_index(index, str(cassette_path)) # type: ignore

        # Save Metadata to SQLite
        # Using FAISS ID (0-indexed) directly mapped to SQLite row ID (0-indexed)
        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY,
                text TEXT NOT NULL
            )
        ''')
        
        # Clear existing data if overwriting the tape
        cursor.execute('DELETE FROM chunks')
        
        # Insert all chunks. FAISS indices are implicit [0, 1, 2...]
        # We explicitly set the ID to match the FAISS index.
        data_to_insert = [(i, chunk) for i, chunk in enumerate(self.chunks)]
        cursor.executemany('INSERT INTO chunks (id, text) VALUES (?, ?)', data_to_insert)
        
        conn.commit()
        conn.close()
