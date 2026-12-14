"""3-Stage Multi-Threaded Cryptographic Funnel Duplicate Scanner.

Stage 1 (DISCOVERY):
    Walks target directories using os.scandir(), deduplicates overlapping paths,
    applies exclusion/size/extension filters, and groups files by exact byte size.
Stage 2 (PARTIAL_HASH):
    Computes fast 8 KB head+tail BLAKE2b partial hashes across a ThreadPoolExecutor
    for all same-size candidates, eliminating non-matching collisions.
Stage 3 (FULL_HASH):
    Streams full cryptographic digests (SHA-256, MD5, or BLAKE2b) in 64 KB chunks
    across a ThreadPoolExecutor with cooperative cancellation support.
"""

from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import os
import threading
import time
from typing import Callable, Optional

from src.models.scanner_models import (
    DuplicateGroup,
    FileCategory,
    FileRecord,
    HashAlgorithm,
    ScanConfig,
    ScanProgress,
    ScanStats,
)
from src.utils.file_classifier import classify_extension

ProgressCallback = Callable[[ScanProgress], None]


def compute_partial_hash(file_path: str, chunk_size: int = 8192) -> str:
    """Compute a fast 16-byte BLAKE2b digest of head + tail chunks plus exact file size."""
    hasher = hashlib.blake2b(digest_size=16)
    file_size = os.path.getsize(file_path)
    hasher.update(file_size.to_bytes(8, byteorder="little", signed=False))

    with open(file_path, "rb") as fh:
        head = fh.read(chunk_size)
        hasher.update(head)
        if file_size > chunk_size:
            tail_offset = max(0, file_size - chunk_size)
            fh.seek(tail_offset)
            tail = fh.read(chunk_size)
            hasher.update(tail)

    return hasher.hexdigest()


def _create_hasher(algorithm: HashAlgorithm) -> "hashlib._Hash":
    """Instantiate a hashlib digest object for the requested algorithm."""
    if algorithm == HashAlgorithm.SHA256:
        return hashlib.sha256()
    if algorithm == HashAlgorithm.MD5:
        return hashlib.md5()
    if algorithm == HashAlgorithm.BLAKE2B:
        return hashlib.blake2b()
    raise ValueError(f"Unsupported hash algorithm: {algorithm}")


def compute_full_hash(
    file_path: str,
    algorithm: HashAlgorithm,
    cancel_event: Optional[threading.Event] = None,
    buffer_size: int = 65536,
) -> Optional[str]:
    """Stream a file in 64 KB chunks to compute its full cryptographic digest.

    Returns None if cancelled cooperatively via cancel_event.
    """
    hasher = _create_hasher(algorithm)
    with open(file_path, "rb") as fh:
        while True:
            if cancel_event is not None and cancel_event.is_set():
                return None
            chunk = fh.read(buffer_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _normalize_path(path: str) -> str:
    """Return canonical case-normalized absolute path for deduplication."""
    return os.path.normcase(os.path.abspath(path))


def _normalize_extensions(extensions: list[str]) -> set[str]:
    """Normalize extension filter strings to lowercase with leading dots."""
    normalized: set[str] = set()
    for ext in extensions:
        cleaned = ext.strip().lower()
        if not cleaned:
            continue
        if not cleaned.startswith("."):
            cleaned = f".{cleaned}"
        normalized.add(cleaned)
    return normalized


class FunnelDuplicateScanner:
    """High-speed 3-stage multi-threaded cryptographic duplicate file scanner."""

    def __init__(self, partial_chunk_size: int = 8192, full_buffer_size: int = 65536) -> None:
        self._partial_chunk_size = partial_chunk_size
        self._full_buffer_size = full_buffer_size

    @staticmethod
    def _emit_progress(
        progress_cb: Optional[ProgressCallback],
        stage: str,
        processed: int,
        total: int,
        current_path: str = "",
        percent: Optional[float] = None,
    ) -> None:
        if progress_cb is None:
            return
        if percent is None:
            pct = (processed / total * 100.0) if total > 0 else 0.0
        else:
            pct = percent
        progress_cb(
            ScanProgress(
                stage=stage,
                processed=processed,
                total=total,
                current_path=current_path,
                percent=min(100.0, max(0.0, pct)),
            )
        )

    def scan(
        self,
        config: ScanConfig,
        progress_cb: Optional[ProgressCallback] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> tuple[list[DuplicateGroup], ScanStats]:
        """Execute the 3-stage duplicate funnel scan and return sorted groups + stats."""
        start_time = time.perf_counter()
        stats = ScanStats()

        excluded_dir_names = {os.path.normcase(d.strip()) for d in config.exclude_dirs if d.strip()}
        allowed_extensions = _normalize_extensions(config.include_extensions)
        min_size = max(1, config.min_size_bytes) if config.ignore_zero_byte else max(0, config.min_size_bytes)
        max_workers = max(1, config.max_workers)

        # Deduplicate target directories
        unique_roots: list[str] = []
        seen_roots: set[str] = set()
        for raw_dir in config.target_dirs:
            if not raw_dir:
                continue
            abs_dir = os.path.abspath(raw_dir)
            norm_dir = os.path.normcase(abs_dir)
            if norm_dir not in seen_roots and os.path.isdir(abs_dir):
                seen_roots.add(norm_dir)
                unique_roots.append(abs_dir)

        # =====================================================================
        # STAGE 1: DISCOVERY & EXACT BYTE-SIZE GROUPING
        # =====================================================================
        size_buckets: dict[int, list[FileRecord]] = defaultdict(list)
        seen_files: set[str] = set()
        seen_dirs: set[str] = set()
        dir_stack: list[str] = list(reversed(unique_roots))

        self._emit_progress(progress_cb, "DISCOVERY", 0, 0, "", 0.0)

        while dir_stack:
            if cancel_event is not None and cancel_event.is_set():
                stats.cancelled = True
                stats.duration_seconds = time.perf_counter() - start_time
                self._emit_progress(progress_cb, "CANCELLED", stats.files_scanned, stats.files_scanned, "", 0.0)
                return [], stats

            current_dir = dir_stack.pop()
            norm_dir = _normalize_path(current_dir)
            if norm_dir in seen_dirs:
                continue
            seen_dirs.add(norm_dir)

            try:
                with os.scandir(current_dir) as it:
                    for entry in it:
                        if cancel_event is not None and cancel_event.is_set():
                            stats.cancelled = True
                            stats.duration_seconds = time.perf_counter() - start_time
                            self._emit_progress(
                                progress_cb, "CANCELLED", stats.files_scanned, stats.files_scanned, "", 0.0
                            )
                            return [], stats

                        try:
                            if entry.is_symlink():
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                if os.path.normcase(entry.name) in excluded_dir_names:
                                    continue
                                dir_stack.append(entry.path)
                                continue
                            if not entry.is_file(follow_symlinks=False):
                                continue

                            norm_file = _normalize_path(entry.path)
                            if norm_file in seen_files:
                                continue
                            seen_files.add(norm_file)

                            stat_res = entry.stat(follow_symlinks=False)
                            size_bytes = stat_res.st_size
                            if size_bytes < min_size:
                                continue

                            _, ext = os.path.splitext(entry.name)
                            ext_lower = ext.lower()
                            if allowed_extensions and ext_lower not in allowed_extensions:
                                continue

                            record = FileRecord(
                                path=os.path.abspath(entry.path),
                                filename=entry.name,
                                extension=ext_lower,
                                category=classify_extension(ext_lower),
                                size_bytes=size_bytes,
                                mtime=stat_res.st_mtime,
                                ctime=stat_res.st_ctime,
                            )
                            size_buckets[size_bytes].append(record)
                            stats.files_scanned += 1
                            stats.bytes_scanned += size_bytes

                            if stats.files_scanned % 50 == 0:
                                self._emit_progress(
                                    progress_cb,
                                    "DISCOVERY",
                                    stats.files_scanned,
                                    0,
                                    record.path,
                                    10.0,
                                )
                        except (PermissionError, OSError):
                            stats.skipped_errors += 1
            except (PermissionError, OSError):
                stats.skipped_errors += 1

        stage1_candidates: list[FileRecord] = []
        for bucket in size_buckets.values():
            if len(bucket) >= 2:
                stage1_candidates.extend(bucket)

        stats.size_candidates = len(stage1_candidates)
        if not stage1_candidates:
            stats.duration_seconds = time.perf_counter() - start_time
            self._emit_progress(progress_cb, "COMPLETE", stats.files_scanned, stats.files_scanned, "", 100.0)
            return [], stats

        # =====================================================================
        # STAGE 2: MULTI-THREADED 8 KB HEAD/TAIL PARTIAL HASHING
        # =====================================================================
        partial_buckets: dict[tuple[int, str], list[FileRecord]] = defaultdict(list)
        total_p = len(stage1_candidates)
        processed_p = 0

        self._emit_progress(progress_cb, "PARTIAL_HASH", 0, total_p, "", 20.0)

        def _hash_partial_task(rec: FileRecord) -> tuple[FileRecord, Optional[str], bool]:
            if cancel_event is not None and cancel_event.is_set():
                return rec, None, False
            try:
                digest = compute_partial_hash(rec.path, chunk_size=self._partial_chunk_size)
                return rec, digest, True
            except (PermissionError, OSError):
                return rec, None, False

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(_hash_partial_task, rec) for rec in stage1_candidates]
            for fut in as_completed(futures):
                if cancel_event is not None and cancel_event.is_set():
                    for pending in futures:
                        pending.cancel()
                    stats.cancelled = True
                    stats.duration_seconds = time.perf_counter() - start_time
                    self._emit_progress(progress_cb, "CANCELLED", processed_p, total_p, "", 0.0)
                    return [], stats

                rec, digest, ok = fut.result()
                processed_p += 1
                if ok and digest is not None:
                    rec.partial_hash = digest
                    partial_buckets[(rec.size_bytes, digest)].append(rec)
                else:
                    stats.skipped_errors += 1

                if processed_p % 10 == 0 or processed_p == total_p:
                    pct = 20.0 + (processed_p / total_p) * 35.0
                    self._emit_progress(progress_cb, "PARTIAL_HASH", processed_p, total_p, rec.path, pct)

        stage2_candidates: list[FileRecord] = []
        for bucket in partial_buckets.values():
            if len(bucket) >= 2:
                stage2_candidates.extend(bucket)

        stats.partial_candidates = len(stage2_candidates)
        if not stage2_candidates:
            stats.duration_seconds = time.perf_counter() - start_time
            self._emit_progress(progress_cb, "COMPLETE", total_p, total_p, "", 100.0)
            return [], stats

        # =====================================================================
        # STAGE 3: MULTI-THREADED FULL CRYPTOGRAPHIC STREAMING HASH
        # =====================================================================
        full_buckets: dict[tuple[int, str], list[FileRecord]] = defaultdict(list)
        total_f = len(stage2_candidates)
        processed_f = 0

        self._emit_progress(progress_cb, "FULL_HASH", 0, total_f, "", 55.0)

        def _hash_full_task(rec: FileRecord) -> tuple[FileRecord, Optional[str], bool]:
            if cancel_event is not None and cancel_event.is_set():
                return rec, None, False
            try:
                digest = compute_full_hash(
                    rec.path,
                    algorithm=config.algorithm,
                    cancel_event=cancel_event,
                    buffer_size=self._full_buffer_size,
                )
                if digest is None:
                    return rec, None, False
                return rec, digest, True
            except (PermissionError, OSError):
                return rec, None, False

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(_hash_full_task, rec) for rec in stage2_candidates]
            for fut in as_completed(futures):
                if cancel_event is not None and cancel_event.is_set():
                    for pending in futures:
                        pending.cancel()
                    stats.cancelled = True
                    stats.duration_seconds = time.perf_counter() - start_time
                    self._emit_progress(progress_cb, "CANCELLED", processed_f, total_f, "", 0.0)
                    return [], stats

                rec, digest, ok = fut.result()
                processed_f += 1
                if ok and digest is not None:
                    rec.full_hash = digest
                    full_buckets[(rec.size_bytes, digest)].append(rec)
                else:
                    if not (cancel_event is not None and cancel_event.is_set()):
                        stats.skipped_errors += 1

                if processed_f % 5 == 0 or processed_f == total_f:
                    pct = 55.0 + (processed_f / total_f) * 44.0
                    self._emit_progress(progress_cb, "FULL_HASH", processed_f, total_f, rec.path, pct)

        # Build sorted DuplicateGroup objects
        groups: list[DuplicateGroup] = []
        category_waste: dict[str, int] = defaultdict(int)

        raw_groups: list[tuple[int, str, list[FileRecord]]] = []
        for (size_bytes, full_digest), records in full_buckets.items():
            if len(records) >= 2:
                records.sort(key=lambda r: (r.mtime, len(r.path), r.path.lower()))
                raw_groups.append((size_bytes, full_digest, records))

        # Sort descending by wasted bytes, then full_hash for deterministic ordering
        raw_groups.sort(key=lambda item: (-((len(item[2]) - 1) * item[0]), item[1]))

        for idx, (size_bytes, full_digest, records) in enumerate(raw_groups, start=1):
            primary_cat: FileCategory = records[0].category
            group = DuplicateGroup(
                group_id=f"GRP-{idx:04d}",
                full_hash=full_digest,
                algorithm=config.algorithm,
                file_size=size_bytes,
                category=primary_cat,
                files=records,
            )
            groups.append(group)
            category_waste[primary_cat.value] += group.wasted_bytes

        stats.duplicate_groups = len(groups)
        stats.duplicate_files = sum(g.copy_count for g in groups)
        stats.reclaimable_bytes = sum(g.wasted_bytes for g in groups)
        stats.category_waste_bytes = dict(category_waste)
        stats.duration_seconds = time.perf_counter() - start_time

        self._emit_progress(progress_cb, "COMPLETE", total_f, total_f, "", 100.0)
        return groups, stats
