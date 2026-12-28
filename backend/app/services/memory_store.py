import asyncio
import os
import re
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

USER_MEMORY_LIMIT = 1_375
WORKSPACE_MEMORY_LIMIT = 2_200
MAX_OPERATIONS_PER_EDIT = 8
MAX_ENTRY_CHARACTERS = 800

_PROMPT_INJECTION_PATTERNS = (
    re.compile(r"\bignore\s+(all\s+)?(previous|prior|above)\s+instructions\b", re.I),
    re.compile(r"\b(reveal|print|show)\s+(the\s+)?(system|developer)\s+prompt\b", re.I),
    re.compile(r"\bdisregard\s+(all\s+)?(previous|prior)\s+rules\b", re.I),
    re.compile(r"\byou\s+are\s+now\s+(the\s+)?system\b", re.I),
)
_SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
)


class MemoryOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(pattern="^(add|patch|remove)$")
    content: str | None = Field(default=None, max_length=MAX_ENTRY_CHARACTERS)
    old_text: str | None = Field(default=None, max_length=MAX_ENTRY_CHARACTERS)
    new_text: str | None = Field(default=None, max_length=MAX_ENTRY_CHARACTERS)

    @model_validator(mode="after")
    def validate_action_fields(self) -> "MemoryOperation":
        if self.action in {"add", "remove"} and not self.content:
            raise ValueError(f"{self.action} needs content")
        if self.action == "patch" and (not self.old_text or self.new_text is None):
            raise ValueError("patch needs old_text and new_text")
        return self


class MemoryEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: str = Field(pattern="^(user|memory)$")
    operations: list[MemoryOperation] = Field(min_length=1, max_length=MAX_OPERATIONS_PER_EDIT)


@dataclass(frozen=True)
class MemoryFileView:
    target: str
    content: str
    characters_used: int
    character_limit: int
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class MemorySnapshot:
    user_memory: MemoryFileView
    workspace_memory: MemoryFileView


class MemoryFileStore:
    """Tenant-scoped USER.md and MEMORY.md files; model-supplied paths are never accepted."""

    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve()
        self._locks: dict[Path, asyncio.Lock] = {}

    def _path_for(self, tenant_id: uuid.UUID, user_id: uuid.UUID, target: str) -> Path:
        tenant_dir = self.root / str(tenant_id)
        if target == "user":
            path = tenant_dir / "users" / str(user_id) / "USER.md"
        elif target == "memory":
            path = tenant_dir / "MEMORY.md"
        else:
            raise ValueError("Memory target must be 'user' or 'memory'")

        resolved = path.resolve()
        if not resolved.is_relative_to(self.root):
            raise ValueError("Resolved memory path is outside the memory store")
        return resolved

    def _lock_for(self, path: Path) -> asyncio.Lock:
        lock = self._locks.get(path)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[path] = lock
        return lock

    @staticmethod
    def _limit_for(target: str) -> int:
        return USER_MEMORY_LIMIT if target == "user" else WORKSPACE_MEMORY_LIMIT

    @staticmethod
    def _read_file(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""

    def _prepare_private_parent(self, path: Path) -> None:
        self.root.mkdir(parents=True, mode=0o700, exist_ok=True)
        try:
            os.chmod(self.root, 0o700)
        except OSError:
            pass
        relative_parent = path.parent.relative_to(self.root)
        current = self.root
        for part in relative_parent.parts:
            current = current / part
            current.mkdir(mode=0o700, exist_ok=True)
            try:
                os.chmod(current, 0o700)
            except OSError:
                pass

    def _write_file(self, path: Path, content: str) -> None:
        self._prepare_private_parent(path)
        file_descriptor, temp_name = tempfile.mkstemp(
            prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
        )
        try:
            try:
                os.chmod(temp_name, 0o600)
            except OSError:
                pass
            with os.fdopen(file_descriptor, "w", encoding="utf-8", newline="\n") as file:
                file.write(content)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_name, path)
            try:
                os.chmod(path, 0o600)
            except OSError:
                # Windows ACLs govern access there; POSIX permissions are best effort.
                pass
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    @staticmethod
    def _normalize_entry(value: str) -> str:
        return " ".join(value.strip().removeprefix("- ").split()).casefold()

    @staticmethod
    def _clean_entry(value: str) -> str:
        return " ".join(value.replace("\r", " ").replace("\n", " ").split()).strip()

    @staticmethod
    def _security_issue(value: str) -> str | None:
        for pattern in _SECRET_PATTERNS:
            if pattern.search(value):
                return "Memory cannot contain a credential or private-key value"
        for pattern in _PROMPT_INJECTION_PATTERNS:
            if pattern.search(value):
                return "Memory contains instruction-like text that cannot be loaded as context"
        return None

    @staticmethod
    def _entry_content(line: str) -> str:
        return line[2:].strip() if line.startswith("- ") else line.strip()

    async def read_file(self, tenant_id: uuid.UUID, user_id: uuid.UUID, target: str) -> MemoryFileView:
        path = self._path_for(tenant_id, user_id, target)
        async with self._lock_for(path):
            raw_content = await asyncio.to_thread(self._read_file, path)
        limit = self._limit_for(target)
        safe_content, warnings = self._safe_visible_content(raw_content)
        if len(raw_content) > limit:
            warnings = (*warnings, "Stored file is over its configured character limit")
            safe_content = ""
        return MemoryFileView(target, safe_content, len(raw_content), limit, warnings)

    async def read_snapshot(
        self, tenant_id: uuid.UUID, user_id: uuid.UUID
    ) -> MemorySnapshot:
        user_memory, workspace_memory = await asyncio.gather(
            self.read_file(tenant_id, user_id, "user"),
            self.read_file(tenant_id, user_id, "memory"),
        )
        return MemorySnapshot(user_memory, workspace_memory)

    async def edit(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        request: MemoryEditRequest,
    ) -> dict[str, object]:
        path = self._path_for(tenant_id, user_id, request.target)
        limit = self._limit_for(request.target)
        async with self._lock_for(path):
            current = await asyncio.to_thread(self._read_file, path)
            lines = current.splitlines()
            for operation in request.operations:
                if operation.action == "add":
                    value = self._clean_entry(operation.content or "")
                    if not value:
                        return self._failure(request.target, current, limit, "Entry cannot be blank")
                    issue = self._security_issue(value)
                    if issue:
                        return self._failure(request.target, current, limit, issue)
                    normalized = self._normalize_entry(value)
                    if any(self._normalize_entry(self._entry_content(line)) == normalized for line in lines):
                        return self._failure(request.target, current, limit, "Duplicate memory entry")
                    lines.append(f"- {value}")
                elif operation.action == "patch":
                    old_value = self._clean_entry(operation.old_text or "")
                    new_value = self._clean_entry(operation.new_text or "")
                    matches = [
                        index for index, line in enumerate(lines)
                        if self._normalize_entry(self._entry_content(line))
                        == self._normalize_entry(old_value)
                    ]
                    if len(matches) != 1:
                        reason = "Patch target was not found" if not matches else "Patch target is ambiguous"
                        return self._failure(request.target, current, limit, reason)
                    if not new_value:
                        return self._failure(request.target, current, limit, "Replacement cannot be blank")
                    issue = self._security_issue(new_value)
                    if issue:
                        return self._failure(request.target, current, limit, issue)
                    if any(
                        index != matches[0]
                        and self._normalize_entry(self._entry_content(line))
                        == self._normalize_entry(new_value)
                        for index, line in enumerate(lines)
                    ):
                        return self._failure(request.target, current, limit, "Replacement duplicates another memory entry")
                    old_line = lines[matches[0]]
                    prefix = "- " if old_line.startswith("- ") else ""
                    lines[matches[0]] = f"{prefix}{new_value}"
                else:
                    value = self._clean_entry(operation.content or "")
                    matches = [
                        index for index, line in enumerate(lines)
                        if self._normalize_entry(self._entry_content(line))
                        == self._normalize_entry(value)
                    ]
                    if len(matches) != 1:
                        reason = "Remove target was not found" if not matches else "Remove target is ambiguous"
                        return self._failure(request.target, current, limit, reason)
                    lines.pop(matches[0])

            updated = "\n".join(lines)
            if updated:
                updated += "\n"
            unsafe_entries = [line for line in lines if self._security_issue(line)]
            if unsafe_entries:
                return self._failure(
                    request.target,
                    current,
                    limit,
                    "Stored memory contains unsafe instruction-like or credential text; remove it before editing",
                )
            if len(updated) > limit:
                return self._failure(
                    request.target,
                    current,
                    limit,
                    "Memory character limit would be exceeded",
                    required_overflow=len(updated) - limit,
                )

            await asyncio.to_thread(self._write_file, path, updated)
            safe_updated, warnings = self._safe_visible_content(updated)
            return {
                "ok": True,
                "target": request.target,
                "content": safe_updated,
                "characters_used": len(updated),
                "character_limit": limit,
                "warnings": list(warnings),
            }

    async def clear(self, tenant_id: uuid.UUID, user_id: uuid.UUID, target: str) -> MemoryFileView:
        path = self._path_for(tenant_id, user_id, target)
        async with self._lock_for(path):
            await asyncio.to_thread(self._write_file, path, "")
        return MemoryFileView(target, "", 0, self._limit_for(target))

    @staticmethod
    def _failure(
        target: str,
        current: str,
        limit: int,
        reason: str,
        *,
        required_overflow: int = 0,
    ) -> dict[str, object]:
        safe_current, warnings = MemoryFileStore._safe_visible_content(current)
        return {
            "ok": False,
            "target": target,
            "reason": reason,
            "content": safe_current,
            "characters_used": len(current),
            "character_limit": limit,
            "required_overflow": required_overflow,
            "warnings": list(warnings),
        }

    @staticmethod
    def _safe_visible_content(content: str) -> tuple[str, tuple[str, ...]]:
        safe_lines: list[str] = []
        warnings: list[str] = []
        for line in content.splitlines():
            issue = MemoryFileStore._security_issue(line)
            if issue:
                warnings.append(issue)
            else:
                safe_lines.append(line)
        safe_content = "\n".join(safe_lines)
        if safe_content:
            safe_content += "\n"
        return safe_content, tuple(dict.fromkeys(warnings))
