"""Offline demo duplicate dataset seeder for instant hands-on evaluation."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import time
from typing import Any
import zipfile

from PIL import Image, ImageDraw


def _create_demo_png_bytes(accent_rgb: tuple[int, int, int], label: str) -> bytes:
    """Generate a crisp in-memory PNG image using Pillow."""
    img = Image.new("RGB", (640, 400), (18, 19, 26))
    draw = ImageDraw.Draw(img)

    # Layered geometric gradient bands for realistic PNG entropy & visual preview
    for y in range(0, 400, 4):
        blend = y / 400.0
        r = int(18 + (accent_rgb[0] - 18) * blend * 0.45)
        g = int(19 + (accent_rgb[1] - 19) * blend * 0.45)
        b = int(26 + (accent_rgb[2] - 26) * blend * 0.45)
        draw.rectangle([0, y, 640, y + 4], fill=(r, g, b))

    draw.rounded_rectangle([44, 44, 596, 356], radius=24, outline=accent_rgb, width=4)
    draw.ellipse([90, 95, 250, 255], fill=accent_rgb)
    draw.ellipse([180, 145, 340, 305], fill=(251, 113, 133))
    draw.rectangle([380, 120, 550, 155], fill=(248, 250, 252))
    draw.rectangle([380, 175, 515, 200], fill=(148, 163, 184))
    draw.rectangle([380, 220, 535, 245], fill=(52, 211, 153))
    draw.text((380, 275), label, fill=(248, 250, 252))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _create_demo_zip_bytes() -> bytes:
    """Generate a realistic binary ZIP archive (~120 KB) for archive duplicate testing."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_STORED) as zf:
        # Deterministic pseudo-random binary payload so size is meaningful
        payload = bytes((i * 37 + 13) % 256 for i in range(120_000))
        zf.writestr("telemetry_batch_01.bin", payload)
        zf.writestr("manifest.json", json.dumps({"dataset": "demo-v1", "records": 120000}))
    return buf.getvalue()


def seed_demo_duplicates(base_dir: str) -> dict[str, Any]:
    """Create a realistic offline duplicate workspace under `base_dir`.

    Creates:
      - 3 identical PNG images with staggered mtimes (Group 1)
      - 2 identical ZIP archives (Group 2)
      - 3 identical UTF-8 Markdown documents (Group 3)
      - 2 same-size but different-content control binaries (verified non-duplicates)
      - 3 unique files across categories

    Returns a summary dictionary with `workspace_dir`, `total_files`, and `expected_groups`.
    """
    root = Path(base_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)

    now = time.time()
    created_files: list[Path] = []

    def _write_with_mtime(rel_path: str, content: bytes, age_seconds: float) -> Path:
        target = root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        ts = now - age_seconds
        os.utime(target, (ts, ts))
        created_files.append(target)
        return target

    # 1. Three identical Pillow-generated PNG images with staggered mtime values
    png_bytes = _create_demo_png_bytes((139, 92, 246), "VACATION_01.PNG")
    _write_with_mtime("photos/vacation_01.png", png_bytes, age_seconds=86400 * 14)
    _write_with_mtime("backup/vacation_copy.png", png_bytes, age_seconds=86400 * 7)
    _write_with_mtime("exports/img_dup.png", png_bytes, age_seconds=86400 * 1)

    # 2. Two identical larger binary ZIP archives
    zip_bytes = _create_demo_zip_bytes()
    _write_with_mtime("downloads/dataset_v1.zip", zip_bytes, age_seconds=86400 * 10)
    _write_with_mtime("archive/dataset_backup.zip", zip_bytes, age_seconds=86400 * 2)

    # 3. Three identical UTF-8 text/code documents
    report_text = (
        "# Quarterly Storage & Reclamation Audit\n\n"
        "## Executive Summary\n"
        "- Verified 3-stage cryptographic funnel accuracy.\n"
        "- Confirmed Keep-At-Least-One safety guard enforcement.\n"
        "- Supported modes: Recycle Bin, Quarantine, NTFS Hardlink, Permanent Delete.\n\n"
        "```python\n"
        "def verify_digest(a: str, b: str) -> bool:\n"
        "    return a == b\n"
        "```\n"
    ).encode("utf-8")
    _write_with_mtime("docs/report.md", report_text, age_seconds=86400 * 20)
    _write_with_mtime("docs/old/report_copy.md", report_text, age_seconds=86400 * 12)
    _write_with_mtime("src_backup/report.md", report_text, age_seconds=86400 * 3)

    # 4. Two same-size-but-different-content control files (prove Stage 2/3 accuracy)
    control_head = b"CTRL_HEAD_" * 900  # 9,000 bytes
    control_tail = b"CTRL_TAIL_" * 900  # 9,000 bytes
    _write_with_mtime(
        "control/same_size_a.bin",
        control_head + b"MIDDLE_PAYLOAD_ALPHA_0001" + control_tail,
        age_seconds=86400 * 5,
    )
    _write_with_mtime(
        "control/same_size_b.bin",
        control_head + b"MIDDLE_PAYLOAD_BRAVO_0002" + control_tail,
        age_seconds=86400 * 4,
    )

    # 5. Three unique files so scan stats reflect realistic unique-vs-duplicate ratios
    _write_with_mtime(
        "unique/readme_notes.txt",
        b"Unique project notes file that must never be flagged as a duplicate.\n",
        age_seconds=86400 * 6,
    )
    _write_with_mtime(
        "unique/settings.json",
        json.dumps({"theme": "Basalt-Violet", "offline": True, "workers": 4}, indent=2).encode("utf-8"),
        age_seconds=86400 * 3,
    )
    _write_with_mtime(
        "unique/banner_unique.png",
        _create_demo_png_bytes((52, 211, 153), "UNIQUE_BANNER.PNG"),
        age_seconds=86400 * 1,
    )

    return {
        "workspace_dir": str(root),
        "total_files": len(created_files),
        "expected_groups": 3,
    }
