import asyncio
import os
import tempfile
import uuid
from pathlib import Path, PurePosixPath

from app.core.config import settings

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".jpg", ".jpeg", ".png", ".webp"}


class DocumentStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve()

    def new_key(self, tenant_id: uuid.UUID, document_id: uuid.UUID, extension: str) -> str:
        if extension.lower() not in ALLOWED_EXTENSIONS:
            raise ValueError("Unsupported document extension")
        return f"{tenant_id}/{document_id}/{document_id}{extension.lower()}"

    def _path(self, storage_key: str) -> Path:
        relative = PurePosixPath(storage_key)
        if relative.is_absolute() or len(relative.parts) != 3 or ".." in relative.parts:
            raise ValueError("Invalid document storage key")
        tenant_id = uuid.UUID(relative.parts[0])
        document_id = uuid.UUID(relative.parts[1])
        filename = relative.parts[2]
        if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
            raise ValueError("Invalid document file type")
        if filename != f"{document_id}{Path(filename).suffix.lower()}":
            raise ValueError("Invalid document file name")
        path = (self.root / str(tenant_id) / str(document_id) / filename).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Document path is outside private storage")
        return path

    def _prepare_parent(self, path: Path) -> None:
        self.root.mkdir(parents=True, mode=0o700, exist_ok=True)
        try:
            os.chmod(self.root, 0o700)
        except OSError:
            pass
        relative = path.parent.relative_to(self.root)
        current = self.root
        for part in relative.parts:
            current = current / part
            current.mkdir(mode=0o700, exist_ok=True)
            try:
                os.chmod(current, 0o700)
            except OSError:
                pass

    def _write(self, path: Path, content: bytes) -> None:
        self._prepare_parent(path)
        fd, temp_name = tempfile.mkstemp(prefix=".upload-", suffix=".tmp", dir=path.parent)
        try:
            try:
                os.chmod(temp_name, 0o600)
            except OSError:
                pass
            with os.fdopen(fd, "wb") as file:
                file.write(content)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_name, path)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    async def save(self, storage_key: str, content: bytes) -> None:
        path = self._path(storage_key)
        await asyncio.to_thread(self._write, path, content)

    async def read(self, storage_key: str) -> bytes:
        path = self._path(storage_key)
        return await asyncio.to_thread(path.read_bytes)

    async def delete(self, storage_key: str) -> None:
        path = self._path(storage_key)

        def remove_file() -> None:
            try:
                path.unlink()
            except FileNotFoundError:
                return
            try:
                path.parent.rmdir()
            except OSError:
                pass

        await asyncio.to_thread(remove_file)


document_storage = DocumentStorage(settings.document_storage_dir)
