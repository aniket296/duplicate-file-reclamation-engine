"""File extension classification and human-readable byte size formatting."""

from __future__ import annotations

from src.models.scanner_models import FileCategory

IMAGE_EXTENSIONS: frozenset[str] = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif", ".ico",
})
VIDEO_EXTENSIONS: frozenset[str] = frozenset({
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm",
})
AUDIO_EXTENSIONS: frozenset[str] = frozenset({
    ".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a",
})
DOCUMENT_EXTENSIONS: frozenset[str] = frozenset({
    ".pdf", ".docx", ".doc", ".xlsx", ".pptx", ".txt", ".md", ".csv", ".rtf",
})
ARCHIVE_EXTENSIONS: frozenset[str] = frozenset({
    ".zip", ".7z", ".rar", ".tar", ".gz", ".bz2", ".xz",
})
CODE_EXTENSIONS: frozenset[str] = frozenset({
    ".py", ".js", ".ts", ".java", ".c", ".cpp", ".h", ".cs", ".go", ".rs",
    ".json", ".yaml", ".yml", ".xml", ".html", ".css", ".sql",
})

_CATEGORY_MAP: dict[str, FileCategory] = {}
for _ext in IMAGE_EXTENSIONS:
    _CATEGORY_MAP[_ext] = FileCategory.IMAGE
for _ext in VIDEO_EXTENSIONS:
    _CATEGORY_MAP[_ext] = FileCategory.VIDEO
for _ext in AUDIO_EXTENSIONS:
    _CATEGORY_MAP[_ext] = FileCategory.AUDIO
for _ext in DOCUMENT_EXTENSIONS:
    _CATEGORY_MAP[_ext] = FileCategory.DOCUMENT
for _ext in ARCHIVE_EXTENSIONS:
    _CATEGORY_MAP[_ext] = FileCategory.ARCHIVE
for _ext in CODE_EXTENSIONS:
    _CATEGORY_MAP[_ext] = FileCategory.CODE


def classify_extension(extension: str) -> FileCategory:
    """Classify a file extension (with or without leading dot) into a FileCategory."""
    if not extension:
        return FileCategory.OTHER
    normalized = extension.strip().lower()
    if not normalized.startswith("."):
        normalized = f".{normalized}"
    return _CATEGORY_MAP.get(normalized, FileCategory.OTHER)


def format_bytes(num_bytes: int) -> str:
    """Format a byte count into a clean human-readable string (B, KB, MB, GB, TB)."""
    if num_bytes < 0:
        return f"-{format_bytes(abs(num_bytes))}"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    value = float(num_bytes)
    for unit in ("KB", "MB", "GB", "TB", "PB"):
        value /= 1024.0
        if value < 1024.0 or unit == "PB":
            return f"{value:.2f} {unit}"
    return f"{value:.2f} PB"
