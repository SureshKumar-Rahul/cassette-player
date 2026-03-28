import os
from pathlib import Path
import tomllib
import logging

logger = logging.getLogger("CassetteAI")

DEFAULT_CONFIG = """
[storage]
# Directory to store the ChromaDB database and metadata. 
# You can use absolute paths (e.g., "/mnt/data/cassettes") or relative paths (e.g., "cassettes").
# If relative, it will be resolved against the directory where you run the 'cassette' command.
cassette_dir = "cassettes"
collection_name = "cassette_master"

[ingestion]
# List of file extensions to scan and index
extensions = [".txt", ".md", ".pdf"]
chunk_size = 1000
chunk_overlap = 100

[retrieval]
top_k = 5
reranker_model = "cross-encoder/ms-marco-MiniLM-L-6-v2"

[synthesis]
provider = "ollama"
max_tokens = 8192

[models]
# Default models for each provider
ollama = "llama3"
gemini = "gemini-2.5-flash"
groq = "llama3-8b-8192"
anthropic = "claude-3-haiku-20240307"
openai = "gpt-4o-mini"
"""

class ConfigManager:
    def __init__(self):
        self.config_dir = Path.home() / '.config' / 'cassette-ai'
        self.config_file = self.config_dir / 'config.toml'
        self.settings = self._load_config()

    def _load_config(self) -> dict:
        if not self.config_file.exists():
            self.config_dir.mkdir(parents=True, exist_ok=True)
            with open(self.config_file, 'w', encoding='utf-8') as f:
                f.write(DEFAULT_CONFIG.strip())
                
        try:
            with open(self.config_file, 'rb') as f:
                return tomllib.load(f)
        except Exception as e:
            logger.error(f"Error loading {self.config_file}: {e}. Using defaults.")
            return tomllib.loads(DEFAULT_CONFIG)

    def get(self, section: str, key: str, default=None):
        return self.settings.get(section, {}).get(key, default)

config = ConfigManager()
