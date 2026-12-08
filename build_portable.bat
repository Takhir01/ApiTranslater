@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion
title ElevenLabs Dubbing - Portable Builder v3.5 Universal

echo.
echo  ==========================================
echo   ElevenLabs Dubbing - Portable Builder
echo   Sborka portativnoi versii s Python
echo  ==========================================
echo.

:: --- Settings ---
set "PYTHON_VER=3.11.9"
set "PYTHON_ZIP=python-%PYTHON_VER%-embed-amd64.zip"
set "PYTHON_URL=https://www.python.org/ftp/python/%PYTHON_VER%/%PYTHON_ZIP%"
set "GETPIP_URL=https://bootstrap.pypa.io/get-pip.py"

set "SCRIPT_DIR=%~dp0"
set "BUILD_DIR=%SCRIPT_DIR%dist"
set "DIST_DIR=%BUILD_DIR%\ElevenLabsDubbing"
set "PYTHON_DIR=%DIST_DIR%\python"

echo  Script dir: %SCRIPT_DIR%
echo  Build dir:  %BUILD_DIR%
echo  Dist dir:   %DIST_DIR%
echo  Python dir: %PYTHON_DIR%
echo.

:: --- Clean old build ---
if exist "%DIST_DIR%" (
    echo [*] Removing previous build...
    rmdir /s /q "%DIST_DIR%"
)

if not exist "%BUILD_DIR%" mkdir "%BUILD_DIR%"
mkdir "%DIST_DIR%"
mkdir "%PYTHON_DIR%"

:: --- Step 1: Download Python ---
echo.
echo [1/6] Downloading Python %PYTHON_VER% embeddable...

if exist "%BUILD_DIR%\%PYTHON_ZIP%" (
    echo       Cached, skipping download.
) else (
    curl -L --progress-bar -o "%BUILD_DIR%\%PYTHON_ZIP%" "%PYTHON_URL%"
    if !errorlevel! neq 0 (
        echo [ERROR] Failed to download Python!
        pause
        exit /b 1
    )
)

:: --- Step 2: Extract Python ---
echo [2/6] Extracting Python...
powershell -NoProfile -Command "Expand-Archive -Path '%BUILD_DIR%\%PYTHON_ZIP%' -DestinationPath '%PYTHON_DIR%' -Force"
if !errorlevel! neq 0 (
    echo [ERROR] Failed to extract Python!
    pause
    exit /b 1
)

:: --- Step 3: Enable site-packages ---
echo [3/6] Configuring Python (enabling site-packages)...
for %%f in ("%PYTHON_DIR%\python*._pth") do (
    echo       Patching %%~nxf
    powershell -NoProfile -Command "(Get-Content '%%f') -replace '#import site', 'import site' | Set-Content '%%f'"
)

:: --- Step 4: Install pip ---
echo [4/6] Installing pip...
curl -L -s -o "%PYTHON_DIR%\get-pip.py" "%GETPIP_URL%"
if !errorlevel! neq 0 (
    echo [ERROR] Failed to download get-pip.py!
    pause
    exit /b 1
)

"%PYTHON_DIR%\python.exe" "%PYTHON_DIR%\get-pip.py" --no-warn-script-location --quiet
if !errorlevel! neq 0 (
    echo [ERROR] Failed to install pip!
    pause
    exit /b 1
)
del "%PYTHON_DIR%\get-pip.py" 2>nul

:: --- Step 5: Install dependencies ---
echo [5/6] Installing Flask and dependencies...
"%PYTHON_DIR%\python.exe" -m pip install "flask>=3.0.0" "requests>=2.31.0" --no-warn-script-location --quiet
if !errorlevel! neq 0 (
    echo [ERROR] Failed to install dependencies!
    pause
    exit /b 1
)

:: --- Step 6: Copy app files ---
echo [6/6] Copying application files...

copy "%SCRIPT_DIR%app.py" "%DIST_DIR%\" >nul
copy "%SCRIPT_DIR%requirements.txt" "%DIST_DIR%\" >nul
copy "%SCRIPT_DIR%README.md" "%DIST_DIR%\" >nul
copy "%SCRIPT_DIR%start_mac.sh" "%DIST_DIR%\" >nul
xcopy "%SCRIPT_DIR%static" "%DIST_DIR%\static\" /E /I /Y /Q >nul
xcopy "%SCRIPT_DIR%templates" "%DIST_DIR%\templates\" /E /I /Y /Q >nul
if exist "%SCRIPT_DIR%ffmpeg.exe" (
    echo       Copying ffmpeg.exe...
    copy "%SCRIPT_DIR%ffmpeg.exe" "%DIST_DIR%\" >nul
)
if not exist "%DIST_DIR%\uploads" mkdir "%DIST_DIR%\uploads"
if not exist "%DIST_DIR%\output" mkdir "%DIST_DIR%\output"

:: --- Create launcher ---
echo       Creating launcher...

> "%DIST_DIR%\Start ElevenLabs Dubbing.bat" (
    echo @echo off
    echo chcp 65001 ^>nul 2^>^&1
    echo title ElevenLabs Dubbing App
    echo echo.
    echo echo  ========================================
    echo echo    ElevenLabs Dubbing App
    echo echo  ========================================
    echo echo.
    echo echo  [*] Starting server...
    echo echo  [*] App will open in browser
    echo echo  [*] Address: http://localhost:5000
    echo echo  [*] Press Ctrl+C to stop
    echo echo.
    echo "%%~dp0python\python.exe" "%%~dp0app.py"
    echo pause
)

:: --- Create ZIP ---
echo.
echo [*] Creating ZIP archive...
set "ZIP_NAME=ElevenLabsDubbing_Portable_v3.5_Universal.zip"
if exist "%BUILD_DIR%\%ZIP_NAME%" del "%BUILD_DIR%\%ZIP_NAME%"

powershell -NoProfile -Command "Compress-Archive -Path '%DIST_DIR%' -DestinationPath '%BUILD_DIR%\%ZIP_NAME%' -Force"

:: --- Calculate size ---
for %%A in ("%BUILD_DIR%\%ZIP_NAME%") do set "ZIP_SIZE=%%~zA"
set /a ZIP_MB=!ZIP_SIZE! / 1048576

:: --- Done ---
echo.
echo  ==========================================
echo           BUILD COMPLETE!
echo  ==========================================
echo.
echo  Folder: %DIST_DIR%
echo  ZIP:    %BUILD_DIR%\%ZIP_NAME%
echo  Size:   ~%ZIP_MB% MB
echo.
echo  How to use on another PC:
echo.
echo  1. Copy the ZIP file to another computer
echo  2. Extract to any folder
echo  3. Run "Start ElevenLabs Dubbing.bat"
echo  4. Done! Python is included, no need
echo     to install anything.
echo  ==========================================
echo.
echo Builder execution complete!

