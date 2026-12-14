@echo off
setlocal
cd /d "%~dp0"

echo ============================================================================
echo  Duplicate File Finder ^& Space Reclamation Engine - Local Launcher
echo ============================================================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating Python virtual environment ^(.venv^)...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment. Ensure Python 3.11+ is on PATH.
        pause
        exit /b 1
    )
    echo [2/3] Installing runtime dependencies...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo ERROR: Failed to install dependencies from requirements.txt.
        pause
        exit /b 1
    )
)

if not exist "assets\app_icon.ico" (
    echo Generating application icon ^(assets\app_icon.ico^)...
    ".venv\Scripts\python.exe" scripts\generate_icon.py
)

echo [3/3] Launching Duplicate File Finder ^& Space Reclamation Studio...
".venv\Scripts\python.exe" -m src.main
endlocal
