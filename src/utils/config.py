"""Environment-driven configuration and local studio directory management."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

from src.models.scanner_models import DEFAULT_EXCLUDE_DIRS, HashAlgorithm


def _load_env() -> None:
    """Load .env from the current working directory or project root if present."""
    project_root = Path(__file__).resolve().parent.parent.parent
    env_file = project_root / ".env"
    if env_file.is_file():
        load_dotenv(dotenv_path=env_file, override=False)
    else:
        load_dotenv(override=False)


_load_env()


@dataclass(frozen=True)
class AppConfig:
    """Typed runtime configuration for the Duplicate File Reclamation Engine."""

    studio_dir: Path
    quarantine_dir: Path
    demo_workspace_dir: Path
    log_file: Path
    log_level: str
    default_hash_algorithm: HashAlgorithm
    scanner_max_workers: int
    default_min_file_size_bytes: int
    default_exclusions: list[str]


def get_studio_dir() -> Path:
    """Return and ensure the local studio directory (~/.dup_reclaimer)."""
    base = Path.home() / ".dup_reclaimer"
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_quarantine_dir() -> Path:
    """Return and ensure the local quarantine directory."""
    qdir = get_studio_dir() / "quarantine"
    qdir.mkdir(parents=True, exist_ok=True)
    return qdir


def get_demo_workspace_dir() -> Path:
    """Return and ensure the local demo duplicates workspace directory."""
    ddir = get_studio_dir() / "demo_workspace"
    ddir.mkdir(parents=True, exist_ok=True)
    return ddir


def get_log_file() -> Path:
    """Return the path to the rotating application log file."""
    return get_studio_dir() / "app.log"


def get_default_hash_algorithm() -> HashAlgorithm:
    """Parse DEFAULT_HASH_ALGORITHM from environment with SHA-256 fallback."""
    raw = os.getenv("DEFAULT_HASH_ALGORITHM", "sha256").strip().lower()
    for algo in HashAlgorithm:
        if algo.value == raw:
            return algo
    return HashAlgorithm.SHA256


def get_scanner_max_workers() -> int:
    """Parse SCANNER_MAX_WORKERS from environment with safe bounds (1..32)."""
    raw = os.getenv("SCANNER_MAX_WORKERS", "4").strip()
    try:
        val = int(raw)
        return max(1, min(32, val))
    except ValueError:
        return 4


def get_default_min_file_size_bytes() -> int:
    """Parse DEFAULT_MIN_FILE_SIZE_BYTES from environment."""
    raw = os.getenv("DEFAULT_MIN_FILE_SIZE_BYTES", "1").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return 1


def get_default_exclusions() -> list[str]:
    """Parse comma-separated DEFAULT_EXCLUSIONS from environment."""
    raw = os.getenv("DEFAULT_EXCLUSIONS", "").strip()
    if not raw:
        return list(DEFAULT_EXCLUDE_DIRS)
    items = [part.strip() for part in raw.split(",") if part.strip()]
    return items if items else list(DEFAULT_EXCLUDE_DIRS)


def get_app_log_level() -> str:
    """Parse APP_LOG_LEVEL from environment."""
    raw = os.getenv("APP_LOG_LEVEL", "INFO").strip().upper()
    valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
    return raw if raw in valid else "INFO"


def load_app_config() -> AppConfig:
    """Build a complete AppConfig snapshot."""
    return AppConfig(
        studio_dir=get_studio_dir(),
        quarantine_dir=get_quarantine_dir(),
        demo_workspace_dir=get_demo_workspace_dir(),
        log_file=get_log_file(),
        log_level=get_app_log_level(),
        default_hash_algorithm=get_default_hash_algorithm(),
        scanner_max_workers=get_scanner_max_workers(),
        default_min_file_size_bytes=get_default_min_file_size_bytes(),
        default_exclusions=get_default_exclusions(),
    )
