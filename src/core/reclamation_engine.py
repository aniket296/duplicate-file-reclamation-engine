"""Multi-mode space reclamation engine with Keep-At-Least-One safety validation."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import re
import shutil
from typing import Optional
import uuid

import send2trash

from src.core.selection_rules import SelectionRulesEngine
from src.models.scanner_models import (
    DuplicateGroup,
    FileRecord,
    ReclamationItemResult,
    ReclamationMode,
    ReclamationResult,
)
from src.utils.config import get_quarantine_dir


def _build_safe_quarantine_name(file_path: str) -> str:
    """Create a collision-resistant flat/relative safe filename preserving context."""
    abs_path = Path(file_path).resolve()
    parent_name = re.sub(r"[^A-Za-z0-9._-]+", "_", abs_path.parent.name or "root")
    safe_name = re.sub(r'[<>:"/\\|?*]+', "_", abs_path.name)
    return f"{parent_name}__{safe_name}"


def _unique_destination_path(dest_dir: Path, filename: str) -> Path:
    """Return a non-colliding file path inside dest_dir using numeric suffixes."""
    candidate = dest_dir / filename
    if not candidate.exists():
        return candidate

    stem = candidate.stem
    suffix = candidate.suffix
    counter = 1
    while True:
        alt = dest_dir / f"{stem}_{counter}{suffix}"
        if not alt.exists():
            return alt
        counter += 1


class SpaceReclamationEngine:
    """Reclaims duplicate disk bytes safely across 4 supported reclamation modes."""

    def reclaim(
        self,
        groups: list[DuplicateGroup],
        mode: ReclamationMode,
        quarantine_dir: Optional[str] = None,
    ) -> ReclamationResult:
        """Reclaim all marked duplicate files across `groups` using `mode`.

        Raises ValueError if any group violates the Keep-At-Least-One invariant.
        Successfully reclaimed files are removed from their groups in place, and
        any group dropping below 2 files is pruned from `groups`.
        """
        violations = SelectionRulesEngine.validate_keep_one_invariant(groups)
        if violations:
            raise ValueError(
                "Keep-At-Least-One safeguard violated for group(s): "
                + ", ".join(violations)
            )

        result = ReclamationResult(mode=mode)

        session_quarantine_dir: Optional[Path] = None
        if mode == ReclamationMode.QUARANTINE:
            base_q = Path(quarantine_dir) if quarantine_dir else get_quarantine_dir()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            session_quarantine_dir = base_q / f"session_{stamp}_{uuid.uuid4().hex[:6]}"
            session_quarantine_dir.mkdir(parents=True, exist_ok=True)

        surviving_groups: list[DuplicateGroup] = []

        for group in groups:
            kept = group.kept_files
            if not kept:
                continue
            master_file = kept[0]

            remaining_files: list[FileRecord] = []
            for rec in group.files:
                if not rec.marked_for_removal:
                    remaining_files.append(rec)
                    continue

                item_res = self._reclaim_single(
                    rec=rec,
                    master_file=master_file,
                    mode=mode,
                    session_quarantine_dir=session_quarantine_dir,
                )
                result.items.append(item_res)
                result.processed_count += 1

                if item_res.success:
                    result.succeeded_count += 1
                    result.reclaimed_bytes += item_res.size_bytes
                else:
                    result.failed_count += 1
                    remaining_files.append(rec)

            group.files = remaining_files
            if len(group.files) >= 2:
                surviving_groups.append(group)

        groups[:] = surviving_groups
        return result

    def _reclaim_single(
        self,
        rec: FileRecord,
        master_file: FileRecord,
        mode: ReclamationMode,
        session_quarantine_dir: Optional[Path],
    ) -> ReclamationItemResult:
        """Execute reclamation for a single marked duplicate file."""
        if not os.path.exists(rec.path):
            return ReclamationItemResult(
                path=rec.path,
                mode=mode,
                size_bytes=0,
                success=False,
                error=f"File no longer exists: {rec.path}",
            )

        try:
            if mode == ReclamationMode.RECYCLE_BIN:
                send2trash.send2trash(rec.path)
                return ReclamationItemResult(
                    path=rec.path,
                    mode=mode,
                    size_bytes=rec.size_bytes,
                    success=True,
                )

            if mode == ReclamationMode.QUARANTINE:
                assert session_quarantine_dir is not None
                safe_name = _build_safe_quarantine_name(rec.path)
                dest_path = _unique_destination_path(session_quarantine_dir, safe_name)
                shutil.move(rec.path, str(dest_path))
                return ReclamationItemResult(
                    path=rec.path,
                    mode=mode,
                    size_bytes=rec.size_bytes,
                    success=True,
                    target_path=str(dest_path),
                )

            if mode == ReclamationMode.NTFS_HARDLINK:
                return self._replace_with_hardlink(rec, master_file)

            if mode == ReclamationMode.PERMANENT_DELETE:
                os.remove(rec.path)
                return ReclamationItemResult(
                    path=rec.path,
                    mode=mode,
                    size_bytes=rec.size_bytes,
                    success=True,
                )

            return ReclamationItemResult(
                path=rec.path,
                mode=mode,
                size_bytes=0,
                success=False,
                error=f"Unsupported reclamation mode: {mode}",
            )
        except Exception as exc:
            return ReclamationItemResult(
                path=rec.path,
                mode=mode,
                size_bytes=0,
                success=False,
                error=str(exc),
            )

    @staticmethod
    def _replace_with_hardlink(
        rec: FileRecord, master_file: FileRecord
    ) -> ReclamationItemResult:
        """Replace a duplicate file with a same-volume NTFS hardlink safely."""
        if not os.path.exists(master_file.path):
            return ReclamationItemResult(
                path=rec.path,
                mode=ReclamationMode.NTFS_HARDLINK,
                size_bytes=0,
                success=False,
                error=f"Master file missing for hardlink: {master_file.path}",
            )

        dup_stat = os.stat(rec.path)
        master_stat = os.stat(master_file.path)
        if dup_stat.st_ino == master_stat.st_ino and dup_stat.st_dev == master_stat.st_dev:
            # Already hardlinked to the same file record; no additional bytes reclaimed
            return ReclamationItemResult(
                path=rec.path,
                mode=ReclamationMode.NTFS_HARDLINK,
                size_bytes=0,
                success=True,
                target_path=master_file.path,
            )

        temp_backup = f"{rec.path}.{uuid.uuid4().hex[:8]}.hardlink_tmp"
        try:
            os.replace(rec.path, temp_backup)
            try:
                os.link(master_file.path, rec.path)
            except OSError as link_err:
                # Roll back immediately if cross-volume or link fails
                if os.path.exists(temp_backup) and not os.path.exists(rec.path):
                    os.replace(temp_backup, rec.path)
                return ReclamationItemResult(
                    path=rec.path,
                    mode=ReclamationMode.NTFS_HARDLINK,
                    size_bytes=0,
                    success=False,
                    error=f"Hardlink failed (restored original): {link_err}",
                )

            # Link succeeded; remove temporary backup
            if os.path.exists(temp_backup):
                os.remove(temp_backup)

            return ReclamationItemResult(
                path=rec.path,
                mode=ReclamationMode.NTFS_HARDLINK,
                size_bytes=rec.size_bytes,
                success=True,
                target_path=master_file.path,
            )
        except OSError as exc:
            if os.path.exists(temp_backup) and not os.path.exists(rec.path):
                try:
                    os.replace(temp_backup, rec.path)
                except OSError:
                    pass
            return ReclamationItemResult(
                path=rec.path,
                mode=ReclamationMode.NTFS_HARDLINK,
                size_bytes=0,
                success=False,
                error=str(exc),
            )
