<div align="center">

# Duplicate File Finder & Space Reclamation Engine

**100% Offline, High-Speed Windows 10/11 3-Stage Cryptographic Duplicate Scanner & Safe Space Reclamation Studio**

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?style=for-the-badge&logo=windows)](https://www.microsoft.com/windows)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Scanner](https://img.shields.io/badge/Scanner-3--Stage%20Cryptographic%20Funnel-8B5CF6?style=for-the-badge)](src/core/funnel_scanner.py)
[![Algorithms](https://img.shields.io/badge/Hashing-Multi--Threaded%20SHA--256%20%7C%20MD5%20%7C%20BLAKE2b-FB7185?style=for-the-badge)](src/core/funnel_scanner.py)
[![Privacy](https://img.shields.io/badge/Privacy-Zero%20Cloud%20Upload-34D399?style=for-the-badge)](src/main.py)
[![Packaging](https://img.shields.io/badge/Packaging-PyInstaller%20%26%20Inno%20Setup-F59E0B?style=for-the-badge)](scripts/build_installer.bat)
[![License: MIT](https://img.shields.io/badge/License-MIT-94A3B8?style=for-the-badge)](pyproject.toml)

</div>

---

## Why This Exists (Real-World Impact)

Local drives accumulate gigabytes of hidden duplicate bloat—copied photo libraries, repeated dataset downloads, overlapping project backups, and exported media archives. Cloud-based cleanup utilities require uploading metadata or paying subscriptions, while naive filename scanners risk deleting unique files or accidentally wiping out **every** copy of an important asset.

**Duplicate File Finder & Space Reclamation Engine** is built for **power users, photographers, developers, and IT administrators** who demand:
- **Zero-False-Positive Cryptographic Verification:** Byte-for-byte identity proven via `SHA-256`, `MD5`, or `BLAKE2b` without loading entire files into RAM.
- **Unbreakable Data Safety:** A hard **Keep-At-Least-One Safeguard** at both the UI layer and the reclamation engine layer makes it impossible to mark or delete the last remaining copy in any duplicate group.
- **Reversible & Non-Destructive Space Recovery:** Defaults to the native **Windows Recycle Bin** (`send2trash`), supports a structured local **Quarantine Folder**, or replaces duplicates on the same volume with **NTFS Hardlinks (`os.link`)**—keeping every folder path intact while reclaiming 100% of wasted bytes.
- **100% Offline Execution:** Zero telemetry, zero network requests, and instant local performance.

---

## How the 3-Stage Cryptographic Funnel Works

Instead of hashing every file on disk from start to finish, the engine funnels candidates through three progressively stricter filters so **90%+ of unique files are eliminated before a single cryptographic digest is computed**:

```text
  [Target Directories]
          │
          ▼
 ┌─────────────────────────────────────────────────────────────────────────┐
 │ STAGE 1: DISCOVERY & EXACT BYTE-SIZE GROUPING (os.scandir)             │
 │ • Walks target folders, skips symlinks & excluded dirs (.git, .venv…)  │
 │ • Deduplicates overlapping target paths so no file self-duplicates     │
 │ • Eliminates every file with a unique byte size immediately            │
 └─────────────────────────────────────────────────────────────────────────┘
          │  Only same-size collisions survive
          ▼
 ┌─────────────────────────────────────────────────────────────────────────┐
 │ STAGE 2: MULTI-THREADED 8 KB HEAD + TAIL PARTIAL HASH (BLAKE2b-128)    │
 │ • ThreadPoolExecutor reads first 8 KB + last 8 KB + exact byte size    │
 │ • Eliminates same-size files whose headers or footers differ           │
 └─────────────────────────────────────────────────────────────────────────┘
          │  Only exact (size + head + tail) matches survive
          ▼
 ┌─────────────────────────────────────────────────────────────────────────┐
 │ STAGE 3: MULTI-THREADED FULL CRYPTOGRAPHIC STREAM (64 KB Chunks)       │
 │ • Streams SHA-256, MD5, or BLAKE2b in memory-safe 64 KB buffers        │
 │ • Cooperative cancellation (threading.Event) aborts cleanly mid-file   │
 │ • Outputs verified DuplicateGroups sorted descending by wasted bytes   │
 └─────────────────────────────────────────────────────────────────────────┘
```

---

## Key Features

- **3-Stage Multi-Threaded Cryptographic Scanner:** High-throughput `os.scandir()` discovery, 8 KB head/tail partial hashing, and 64 KB streaming full digests (`SHA-256`, `MD5`, `BLAKE2b`) with live stage progress and instant **Cancel Scan** support.
- **Smart Auto-Selection + Keep-At-Least-One Guard:** One-click retention policies (`Keep Oldest`, `Keep Newest`, `Keep Shortest Path`, `Keep Deepest Path`) paired with a hard safeguard that blocks marking or reclaiming all copies in any group.
- **4 Space Reclamation Modes:**
  1. **Windows Recycle Bin (Recommended):** Reversible deletion via `send2trash`.
  2. **Quarantine Folder:** Collision-safe move into `~/.dup_reclaimer/quarantine/session_<timestamp>/`.
  3. **NTFS Hardlink Deduplication:** Atomic temp-rename + `os.link()` with automatic rollback on cross-volume errors—reclaims 100% of duplicate bytes while preserving all directory paths.
  4. **Permanent Delete:** Explicit opt-in irreversible removal.
- **Pure-Tkinter Category Waste Bar Chart:** Responsive `tk.Canvas` horizontal bar chart breaking down reclaimable space across `Images`, `Videos`, `Audio`, `Documents`, `Archives`, `Code`, and `Other`.
- **Inline Handle-Safe Media & Text Previewer:** Loads `Pillow` image thumbnails into memory via `BytesIO` (never locking OS file handles on Windows) and displays 4 KB UTF-8 monospace snippets for code/text files.
- **One-Click Offline Demo Dataset Seeder:** Generates a safe 13-file, 3-group duplicate workspace (including same-size decoy binaries) and runs a live scan immediately.
- **Audit Report Exporters:** Export UTF-8-SIG **Duplicate Audit CSV** and structured **Space Reclamation JSON** reports for compliance and storage reviews.
- **Deep Basalt-Slate & Electric Violet-Coral Theme:** High-DPI native Windows Tkinter/TTK dark studio interface.

---

## Visual Architecture & Directory Tree

```text
duplicate-file-reclamation-engine/
├── .gitignore
├── .env.example                      # Default scanner worker count, hash algo & exclusions
├── pyproject.toml                    # Project metadata, runtime & dev dependencies
├── requirements.txt                  # Runtime dependencies (send2trash, Pillow, python-dotenv)
├── run_local.bat                     # One-click Windows local source launcher
├── build_windows.spec                # PyInstaller standalone DuplicateReclaimer.exe spec
├── assets/
│   └── app_icon.ico                  # Multi-resolution (16/32/48/256px) Basalt-Violet icon
├── installer/
│   └── setup.iss                     # Inno Setup 6 Windows Installer configuration
├── scripts/
│   ├── generate_icon.py              # Programmatic Pillow multi-resolution icon generator
│   ├── build_exe.bat                 # Automated pytest + icon + PyInstaller build pipeline
│   └── build_installer.bat           # Automated exe + Inno Setup build (with graceful fallback)
├── src/
│   ├── main.py                       # High-DPI Windows entrypoint
│   ├── models/
│   │   └── scanner_models.py         # Enums, FileRecord, DuplicateGroup, ScanConfig, ScanStats
│   ├── utils/
│   │   ├── config.py                 # .env loader & ~/.dup_reclaimer/ workspace management
│   │   ├── file_classifier.py        # Extension -> FileCategory classifier & byte formatter
│   │   └── logger.py                 # Rotating file logger & thread-safe GUI status queue
│   ├── core/
│   │   ├── funnel_scanner.py         # 3-stage multi-threaded cryptographic funnel scanner
│   │   ├── selection_rules.py        # Retention policies & Keep-At-Least-One guard
│   │   ├── reclamation_engine.py     # Recycle Bin, Quarantine, NTFS Hardlink, Permanent Delete
│   │   ├── demo_seeder.py            # Offline demo duplicate & decoy dataset generator
│   │   └── report_exporter.py        # UTF-8-SIG CSV & structured JSON audit exporters
│   └── gui/
│       ├── styles.py                 # Deep Basalt-Slate & Electric Violet-Coral TTK theme
│       ├── app.py                    # Main studio shell, threaded coordinator & reclaim modal
│       └── components/
│           ├── toolbar.py            # Folder, scanner, policy, reclaim & export controls
│           ├── kpi_strip.py          # 5 elevated storage telemetry KPI cards
│           ├── waste_charts.py       # Pure-Tkinter tk.Canvas category waste bar chart
│           ├── duplicate_tree.py     # Grouped explorer tree with live search & keep-one guard
│           └── preview_panel.py      # Handle-safe Pillow thumbnail & UTF-8 text previewer
└── tests/
    ├── conftest.py                   # Isolated temp workspace fixtures with decoys & mtimes
    ├── test_funnel_scanner.py        # Stage 1/2/3 funnel, algorithms, filters & cancellation
    ├── test_selection_and_reclamation.py # Policies, keep-one guard & all 4 reclamation modes
    └── test_reports_and_demo.py      # Demo seeder & CSV/JSON export verification
```

---

## Quickstart Guide

### Option 1: Windows Installer (`DuplicateReclaimer_Setup.exe`)
1. Download `DuplicateReclaimer_Setup.exe` from the repository's **GitHub Releases** page (or build it via Option 4).
2. Run the installer to install under `%LOCALAPPDATA%\Programs\DuplicateReclaimer` with optional Desktop & Start Menu shortcuts and a standard Windows Control Panel uninstaller.
3. Launch **Duplicate File Finder & Space Reclamation Engine** and click **✨ Seed Demo Duplicates** for an instant guided walkthrough.

### Option 2: One-Click Local Source Launcher (`run_local.bat`)
Clone the repository and double-click `run_local.bat` (or run from Command Prompt):
```bat
git clone https://github.com/aniket296/duplicate-file-reclamation-engine.git
cd duplicate-file-reclamation-engine
run_local.bat
```
`run_local.bat` automatically creates `.venv`, installs `requirements.txt`, generates `assets\app_icon.ico` if needed, and launches the studio.

### Option 3: Developer Terminal Setup (`venv` + `pip install -e .`)
```powershell
git clone https://github.com/aniket296/duplicate-file-reclamation-engine.git
cd duplicate-file-reclamation-engine
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m src.main
```

### Option 4: Rebuilding the Standalone `.exe` & Windows Installer
Build the standalone `dist\DuplicateReclaimer.exe` (runs `pytest` first):
```bat
scripts\build_exe.bat
```
Build both `dist\DuplicateReclaimer.exe` and `dist_installer\DuplicateReclaimer_Setup.exe` (uses Inno Setup 6 if installed, or exits cleanly with a notice if not):
```bat
scripts\build_installer.bat
```

---

## Tech Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Runtime** | Python 3.11+ | High-speed `os.scandir()`, `hashlib`, `concurrent.futures.ThreadPoolExecutor` |
| **Desktop GUI** | Tkinter / TTK (`clam`) | Native High-DPI Windows desktop interface & pure-Tkinter `tk.Canvas` charts |
| **Imaging** | Pillow (`PIL`) | Handle-safe `BytesIO` thumbnail previewer & programmatic `.ico` generator |
| **Recycle Bin** | `send2trash` | Reversible native Windows Recycle Bin deletion |
| **Configuration** | `python-dotenv` | Isolated `.env` runtime defaults for workers, algorithm & exclusions |
| **Testing** | `pytest` | Automated unit test suite covering all 3 funnel stages, guards & exporters |
| **Packaging** | PyInstaller & Inno Setup 6 | Single-file `DuplicateReclaimer.exe` & Windows Setup Installer |

---

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```
