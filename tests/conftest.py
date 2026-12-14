"""Shared pytest fixtures for duplicate scanner, selection, and reclamation tests."""

from __future__ import annotations

import os
from pathlib import Path
import time
import pytest


@pytest.fixture()
def sample_workspace(tmp_path: Path) -> Path:
    """Create a controlled workspace with duplicates, decoys, exclusions, and unique files."""
    now = time.time()

    def _make_file(rel: str, payload: bytes, age_days: int) -> Path:
        fp = tmp_path / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_bytes(payload)
        ts = now - (age_days * 86400)
        os.utime(fp, (ts, ts))
        return fp

    # Duplicate Group A (3 identical text files with staggered ages & path depths)
    dup_a = b"DUPLICATE_DOCUMENT_PAYLOAD_" * 400  # ~10.8 KB
    _make_file("short/doc_oldest.txt", dup_a, age_days=30)
    _make_file("medium/sub/doc_mid.txt", dup_a, age_days=15)
    _make_file("deep/nested/folder/path/doc_newest.txt", dup_a, age_days=1)

    # Duplicate Group B (2 identical binary files > 20 KB)
    dup_b = bytes((i * 19 + 7) % 256 for i in range(24_000))
    _make_file("media/clip_a.bin", dup_b, age_days=10)
    _make_file("media/copy/clip_b.bin", dup_b, age_days=2)

    # Same-size non-duplicate decoys (identical 9 KB head & 9 KB tail, different middle)
    head = b"H" * 9000
    tail = b"T" * 9000
    _make_file("decoys/decoy_1.dat", head + b"MIDDLE_ONE_1111" + tail, age_days=5)
    _make_file("decoys/decoy_2.dat", head + b"MIDDLE_TWO_2222" + tail, age_days=4)

    # Same-size decoys with differing heads (caught in Stage 2 partial hash)
    _make_file("decoys/stage2_a.dat", b"A" * 5000, age_days=5)
    _make_file("decoys/stage2_b.dat", b"B" * 5000, age_days=5)

    # Excluded directory containing an identical copy of Group A (must be ignored)
    _make_file(".git/ignored_copy.txt", dup_a, age_days=1)
    _make_file("node_modules/ignored_copy2.txt", dup_a, age_days=1)

    # Zero-byte files (ignored when ignore_zero_byte=True)
    _make_file("empty/zero_1.txt", b"", age_days=1)
    _make_file("empty/zero_2.txt", b"", age_days=1)

    # Unique files
    _make_file("unique/solo.py", b"print('unique')\n", age_days=3)
    _make_file("unique/config.json", b'{"unique": true}\n', age_days=2)

    return tmp_path
