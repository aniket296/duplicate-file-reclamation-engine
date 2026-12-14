"""Strongly-typed domain models for duplicate scanning and space reclamation."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class HashAlgorithm(str, Enum):
    """Supported full-file cryptographic hash algorithms."""

    SHA256 = "sha256"
    MD5 = "md5"
    BLAKE2B = "blake2b"


class SelectionPolicy(str, Enum):
    """Automated duplicate retention policies."""

    KEEP_OLDEST = "Keep Oldest"
    KEEP_NEWEST = "Keep Newest"
    KEEP_SHORTEST_PATH = "Keep Shortest Path"
    KEEP_DEEPEST_PATH = "Keep Deepest Path"


class ReclamationMode(str, Enum):
    """Supported duplicate space reclamation modes."""

    RECYCLE_BIN = "Recycle Bin"
    QUARANTINE = "Quarantine Folder"
    NTFS_HARDLINK = "NTFS Hardlink"
    PERMANENT_DELETE = "Permanent Delete"


class FileCategory(str, Enum):
    """High-level file categories used for classification and waste analytics."""

    IMAGE = "Images"
    VIDEO = "Videos"
    AUDIO = "Audio"
    DOCUMENT = "Documents"
    ARCHIVE = "Archives"
    CODE = "Code"
    OTHER = "Other"


DEFAULT_EXCLUDE_DIRS: tuple[str, ...] = (
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "$RECYCLE.BIN",
    "System Volume Information",
)


@dataclass
class FileRecord:
    """Metadata and hashing state for a single discovered file."""

    path: str
    filename: str
    extension: str
    category: FileCategory
    size_bytes: int
    mtime: float
    ctime: float
    partial_hash: str = ""
    full_hash: str = ""
    marked_for_removal: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Serialize file record to a JSON-compatible dictionary."""
        return {
            "path": self.path,
            "filename": self.filename,
            "extension": self.extension,
            "category": self.category.value,
            "size_bytes": self.size_bytes,
            "mtime": self.mtime,
            "ctime": self.ctime,
            "partial_hash": self.partial_hash,
            "full_hash": self.full_hash,
            "marked_for_removal": self.marked_for_removal,
        }


@dataclass
class DuplicateGroup:
    """A verified group of byte-identical duplicate files."""

    group_id: str
    full_hash: str
    algorithm: HashAlgorithm
    file_size: int
    category: FileCategory
    files: list[FileRecord] = field(default_factory=list)

    @property
    def copy_count(self) -> int:
        """Total number of identical files in this group."""
        return len(self.files)

    @property
    def wasted_bytes(self) -> int:
        """Bytes wasted by redundant copies beyond a single kept master."""
        return max(0, self.copy_count - 1) * self.file_size

    @property
    def selected_count(self) -> int:
        """Number of files currently marked for removal."""
        return sum(1 for f in self.files if f.marked_for_removal)

    @property
    def selected_bytes(self) -> int:
        """Total bytes reclaimable from currently marked files."""
        return self.selected_count * self.file_size

    @property
    def kept_files(self) -> list[FileRecord]:
        """Files currently protected (not marked for removal)."""
        return [f for f in self.files if not f.marked_for_removal]

    def to_dict(self) -> dict[str, Any]:
        """Serialize duplicate group to a JSON-compatible dictionary."""
        return {
            "group_id": self.group_id,
            "full_hash": self.full_hash,
            "algorithm": self.algorithm.value,
            "file_size": self.file_size,
            "category": self.category.value,
            "copy_count": self.copy_count,
            "wasted_bytes": self.wasted_bytes,
            "selected_count": self.selected_count,
            "selected_bytes": self.selected_bytes,
            "files": [f.to_dict() for f in self.files],
        }


@dataclass
class ScanConfig:
    """Configuration parameters controlling a 3-stage duplicate scan."""

    target_dirs: list[str]
    algorithm: HashAlgorithm = HashAlgorithm.SHA256
    min_size_bytes: int = 1
    max_workers: int = 4
    exclude_dirs: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDE_DIRS))
    include_extensions: list[str] = field(default_factory=list)
    ignore_zero_byte: bool = True


@dataclass
class ScanProgress:
    """Real-time progress snapshot emitted by the funnel scanner."""

    stage: str
    processed: int
    total: int
    current_path: str = ""
    percent: float = 0.0


@dataclass
class ScanStats:
    """Aggregate metrics captured across all three scanning stages."""

    files_scanned: int = 0
    bytes_scanned: int = 0
    size_candidates: int = 0
    partial_candidates: int = 0
    duplicate_groups: int = 0
    duplicate_files: int = 0
    reclaimable_bytes: int = 0
    skipped_errors: int = 0
    duration_seconds: float = 0.0
    cancelled: bool = False
    category_waste_bytes: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize scan statistics to a JSON-compatible dictionary."""
        return {
            "files_scanned": self.files_scanned,
            "bytes_scanned": self.bytes_scanned,
            "size_candidates": self.size_candidates,
            "partial_candidates": self.partial_candidates,
            "duplicate_groups": self.duplicate_groups,
            "duplicate_files": self.duplicate_files,
            "reclaimable_bytes": self.reclaimable_bytes,
            "skipped_errors": self.skipped_errors,
            "duration_seconds": round(self.duration_seconds, 4),
            "cancelled": self.cancelled,
            "category_waste_bytes": dict(self.category_waste_bytes),
        }


@dataclass
class ReclamationItemResult:
    """Outcome of reclaiming a single duplicate file."""

    path: str
    mode: ReclamationMode
    size_bytes: int
    success: bool
    target_path: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize item result to a JSON-compatible dictionary."""
        return {
            "path": self.path,
            "mode": self.mode.value,
            "size_bytes": self.size_bytes,
            "success": self.success,
            "target_path": self.target_path,
            "error": self.error,
        }


@dataclass
class ReclamationResult:
    """Summary of a batch space reclamation operation."""

    mode: ReclamationMode
    processed_count: int = 0
    succeeded_count: int = 0
    failed_count: int = 0
    reclaimed_bytes: int = 0
    items: list[ReclamationItemResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize reclamation result to a JSON-compatible dictionary."""
        return {
            "mode": self.mode.value,
            "processed_count": self.processed_count,
            "succeeded_count": self.succeeded_count,
            "failed_count": self.failed_count,
            "reclaimed_bytes": self.reclaimed_bytes,
            "items": [item.to_dict() for item in self.items],
        }
