"""Storage abstraction for file uploads. Swap LocalStorageProvider for S3 later."""

import shutil
from abc import ABC, abstractmethod
from pathlib import Path

from settings import settings


class StorageProvider(ABC):
    @abstractmethod
    def save_upload(self, tape_name: str, filename: str, content: bytes) -> Path:
        """Persist an uploaded file and return its path on disk."""

    @abstractmethod
    def get_tape_dir(self, tape_name: str) -> Path:
        """Return the directory where a tape's uploaded files are stored."""

    @abstractmethod
    def cleanup(self, tape_name: str) -> None:
        """Remove uploaded files for a tape after ingestion."""


class LocalStorageProvider(StorageProvider):
    def __init__(self, base_dir: str | None = None) -> None:
        self.base_dir = Path(base_dir or settings.upload_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save_upload(self, tape_name: str, filename: str, content: bytes) -> Path:
        tape_dir = self.base_dir / tape_name
        tape_dir.mkdir(parents=True, exist_ok=True)
        dest = tape_dir / filename
        dest.write_bytes(content)
        return dest

    def get_tape_dir(self, tape_name: str) -> Path:
        return self.base_dir / tape_name

    def cleanup(self, tape_name: str) -> None:
        tape_dir = self.base_dir / tape_name
        if tape_dir.exists():
            shutil.rmtree(tape_dir, ignore_errors=True)
