import faiss
import json
import re
from pathlib import Path
from typing import List, Optional
import numpy as np
from sentence_transformers import SentenceTransformer
from langchain_text_splitters import RecursiveCharacterTextSplitter

class CassetteRecorder:
    """
    Handles the ingestion, chunking, and indexing of raw data into FAISS 'cassettes'.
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
            chunk_overlap=chunk_overlap
        )
        self.index: Optional[faiss.Index] = None
        self.chunks: List[str] = []

    def record_directory(self, data_path: Path) -> None:
        """
        Processes all .txt files in a directory and indexes them.
        """
        if not data_path.exists():
            raise FileNotFoundError(f"Data path {data_path} does not exist.")

        all_text = []
        for file_path in data_path.glob("*.txt"):
            content = file_path.read_text(encoding='utf-8')
            file_chunks = self.text_splitter.split_text(content)
            all_text.extend(file_chunks)
            print(f"[*] Processed {file_path.name}: {len(file_chunks)} chunks")

        if not all_text:
            print("[!] No text found to index.")
            return

        self.chunks = all_text
        self._build_index()

    def _build_index(self) -> None:
        """
        Encodes chunks and initializes the FAISS index.
        """
        print(f"[*] Encoding {len(self.chunks)} chunks...")
        vectors = self.model.encode(self.chunks)
        
        dimension = vectors.shape[1]
        self.index = faiss.IndexFlatL2(dimension)
        self.index.add(vectors.astype('float32'))
        print(f"[+] Index built successfully with {self.index.ntotal} vectors.")

    def _sanitize_name(self, name: str) -> str:
        """
        Sanitizes a cassette name to prevent path traversal (e.g. ../../../etc/passwd).
        Only alphanumeric characters, underscores, and hyphens are allowed.
        """
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            raise ValueError(f"Invalid cassette name '{name}'. Use only alphanumeric characters, '_', and '-'.")
        return name

    def save_cassette(self, name: str, output_dir: Path) -> None:
        """
        Persists the index and chunk metadata to the specified directory securely.
        """
        index = self.index
        if index is None or not self.chunks:
            raise ValueError("No index or chunks found to save. Run record_directory first.")
        
        name = self._sanitize_name(name)

        output_dir.mkdir(parents=True, exist_ok=True)
        cassette_path = output_dir / f"{name}.faiss"
        meta_path = output_dir / f"{name}.json"

        faiss.write_index(index, str(cassette_path))  # type: ignore
        with open(meta_path, 'w', encoding='utf-8') as f:
            json.dump(self.chunks, f)
        
        print(f"[+] Cassette '{name}' saved to {output_dir}")

    def load_cassette(self, name: str, input_dir: Path) -> None:
        """
        Loads a persisted FAISS index and its metadata securely.
        """
        name = self._sanitize_name(name)
        
        cassette_path = input_dir / f"{name}.faiss"
        meta_path = input_dir / f"{name}.json"

        if not cassette_path.exists() or not meta_path.exists():
            raise FileNotFoundError(f"Cassette files for '{name}' not found in {input_dir}")

        self.index = faiss.read_index(str(cassette_path))
        with open(meta_path, 'r', encoding='utf-8') as f:
            self.chunks = json.load(f)
        
        print(f"[+] Loaded cassette '{name}' with {len(self.chunks)} chunks.")

if __name__ == "__main__":
    # Self-test/Example usage
    recorder = CassetteRecorder()
    raw_data = Path.cwd() / 'raw_data'
    cassette_storage = Path.cwd() / 'cassettes'
    
    recorder.record_directory(raw_data)
    recorder.save_cassette("test_tape", cassette_storage)
