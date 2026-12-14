@echo off
setlocal
cd /d "%~dp0.."

echo ============================================================================
echo  Building Standalone Windows Executable ^(DuplicateReclaimer.exe^)
echo ============================================================================

if not exist ".venv\Scripts\activate.bat" (
    echo ERROR: Virtual environment .venv not found. Run run_local.bat or create .venv first.
    exit /b 1
)

call ".venv\Scripts\activate.bat"

echo [1/4] Running automated unit tests ^(pytest^)...
".venv\Scripts\pytest.exe" -q
if errorlevel 1 (
    echo ERROR: Unit tests failed. Aborting executable build.
    exit /b 1
)

echo [2/4] Generating multi-resolution icon ^(assets\app_icon.ico^)...
".venv\Scripts\python.exe" scripts\generate_icon.py
if errorlevel 1 (
    echo ERROR: Icon generation failed.
    exit /b 1
)

echo [3/4] Packaging standalone binary via PyInstaller...
".venv\Scripts\pyinstaller.exe" --clean --noconfirm build_windows.spec
if errorlevel 1 (
    echo ERROR: PyInstaller build failed.
    exit /b 1
)

echo [4/4] Verifying dist\DuplicateReclaimer.exe...
if not exist "dist\DuplicateReclaimer.exe" (
    echo ERROR: dist\DuplicateReclaimer.exe was not produced.
    exit /b 1
)

echo SUCCESS: Standalone executable ready at dist\DuplicateReclaimer.exe
exit /b 0
