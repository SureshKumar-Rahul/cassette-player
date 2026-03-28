import faiss
import json
import re
from pathlib import Path
from typing import List, Optional
import numpy as np
from sentence_transformers import SentenceTransformer
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

class CassetteRecorder:
    """
    Handles the ingestion, multi-format parsing, chunking, and indexing 
    of raw data into FAISS 'cassettes'.
    """
    def __init__(
        self, 
        model_name: str = 'all-MiniLM-L6-v2', 
        chunk_size: int = 500, 
        chunk_overlap: int = 50
    ):
        self.model = SentenceTransformer(model_name)
        # Use a more sophisticated splitter that handles headers/formatting
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size, 
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ".", " ", ""]
        )
        self.index: Optional[faiss.Index] = None
        self.chunks: List[str] = []

    def _load_pdf(self, file_path: Path) -> str:
        """Extracts text from a PDF file."""
        try:
            reader = PdfReader(file_path)
            text = ""
            for page in reader.pages:
                text += page.extract_text() + "\n"
            return text
        except Exception as e:
            print(f"[!] Error loading PDF {file_path.name}: {e}")
            return ""

    def _load_text(self, file_path: Path) -> str:
        """Extracts text from a plain text or markdown file."""
        try:
            return file_path.read_text(encoding='utf-8')
        except Exception as e:
            print(f"[!] Error loading text file {file_path.name}: {e}")
            return ""

    def record_directory(self, data_path: Path) -> None:
        """
        Processes all supported files (.txt, .md, .pdf) in a directory and indexes them.
        """
        if not data_path.exists():
            raise FileNotFoundError(f"Data path {data_path} does not exist.")

        all_text_chunks = []
        # Support common document extensions
        extensions = [".txt", ".md", ".pdf"]
        
        for ext in extensions:
            for file_path in data_path.glob(f"*{ext}"):
                print(f"[*] Processing: {file_path.name}...")
                
                content = ""
                if ext == ".pdf":
                    content = self._load_pdf(file_path)
                else:
                    content = self._load_text(file_path)

                if content.strip():
                    file_chunks = self.text_splitter.split_text(content)
                    all_text_chunks.extend(file_chunks)
                    print(f"    - Ingested {len(file_chunks)} chunks")

        if not all_text_chunks:
            print("[!] No documents found to index.")
            return

        self.chunks = all_text_chunks
        self._build_index()

    def _build_index(self) -> None:
        """Encodes chunks and initializes the FAISS index."""
        print(f"[*] Encoding {len(self.chunks)} chunks on the tape...")
        vectors = self.model.encode(self.chunks)
        
        dimension = vectors.shape[1]
        self.index = faiss.IndexFlatL2(dimension)
        self.index.add(vectors.astype('float32')) # type: ignore
        print(f"[+] Index built successfully with {self.index.ntotal} vectors.")

    def _sanitize_name(self, name: str) -> str:
        """Sanitizes a cassette name to prevent path traversal."""
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def save_cassette(self, name: str, output_dir: Path) -> None:
        """Persists the index and chunk metadata securely."""
        index = self.index
        if index is None or not self.chunks:
            raise ValueError("No index or chunks found to save. Run record_directory first.")
        
        name = self._sanitize_name(name)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        cassette_path = output_dir / f"{name}.faiss"
        meta_path = output_dir / f"{name}.json"

        faiss.write_index(index, str(cassette_path)) # type: ignore
        with open(meta_path, 'w', encoding='utf-8') as f:
            json.dump(self.chunks, f)
        
        print(f"[+] Cassette '{name}' saved to {output_dir}")

    def load_cassette(self, name: str, input_dir: Path) -> None:
        """Loads a persisted FAISS index and its metadata securely."""
        name = self._sanitize_name(name)
        cassette_path = input_dir / f"{name}.faiss"
        meta_path = input_dir / f"{name}.json"

        if not cassette_path.exists() or not meta_path.exists():
            raise FileNotFoundError(f"Cassette files for '{name}' not found in {input_dir}")

        self.index = faiss.read_index(str(cassette_path)) # type: ignore
        with open(meta_path, 'r', encoding='utf-8') as f:
            self.chunks = json.load(f)
        
        print(f"[+] Loaded cassette '{name}' with {len(self.chunks)} chunks.")
