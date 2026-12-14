@echo off
setlocal
cd /d "%~dp0.."

echo ============================================================================
echo  Building Windows Installer ^(DuplicateReclaimer_Setup.exe^)
echo ============================================================================

call "%~dp0build_exe.bat"
if errorlevel 1 (
    echo ERROR: Standalone executable build failed. Aborting installer build.
    exit /b 1
)

set "ISCC_PATH="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" (
    set "ISCC_PATH=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
) else if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" (
    set "ISCC_PATH=%ProgramFiles%\Inno Setup 6\ISCC.exe"
) else if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" (
    set "ISCC_PATH=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
) else (
    for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do (
        if not defined ISCC_PATH set "ISCC_PATH=%%I"
    )
)

if not defined ISCC_PATH (
    echo.
    echo [NOTICE] Inno Setup 6 ^(ISCC.exe^) was not found on this machine.
    echo          Your standalone Windows executable is already built and ready at:
    echo            dist\DuplicateReclaimer.exe
    echo          To compile the Windows Setup Installer, install Inno Setup 6 from:
    echo            https://jrsoftware.org/isdl.php
    echo          and re-run scripts\build_installer.bat.
    exit /b 0
)

echo Compiling installer\setup.iss with "%ISCC_PATH%"...
"%ISCC_PATH%" "installer\setup.iss"
if errorlevel 1 (
    echo ERROR: Inno Setup compilation failed.
    exit /b 1
)

echo.
echo SUCCESS: Windows Installer ready at dist_installer\DuplicateReclaimer_Setup.exe
exit /b 0
