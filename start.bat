@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ==========================================
echo   Auto Chat WA Android - One-Click Start
echo ==========================================

:: 1. Cari Python yang valid (hindari stub Microsoft Store)
set "PY_CMD="
python -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if defined PY_CMD goto :check_adb

py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3"
if defined PY_CMD goto :check_adb

echo [ERROR] Python 3 tidak ditemukan atau belum masuk PATH.
echo Silakan install Python 3.10+ dari https://www.python.org/downloads/
echo PENTING: Centang "Add Python to PATH" saat install!
pause
exit /b 1

:check_adb
set "LOCAL_ADB_DIR=%CD%\tools\platform-tools"
if exist "%LOCAL_ADB_DIR%\adb.exe" set "PATH=%LOCAL_ADB_DIR%;%PATH%"

where adb >nul 2>&1
if not errorlevel 1 goto :adb_ready

echo [1/4] ADB belum terpasang. Mengunduh Android Platform Tools resmi dari Google...
if not exist "%CD%\tools" mkdir "%CD%\tools"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip' -OutFile 'tools\platform-tools.zip'; Expand-Archive -Path 'tools\platform-tools.zip' -DestinationPath 'tools' -Force; Remove-Item 'tools\platform-tools.zip'"
if not exist "%LOCAL_ADB_DIR%\adb.exe" (
    echo [ERROR] Gagal mengunduh ADB. Pastikan koneksi internet aktif.
    pause
    exit /b 1
)
set "PATH=%LOCAL_ADB_DIR%;%PATH%"
echo       ADB berhasil dipasang di tools\platform-tools\adb.exe
goto :setup_venv

:adb_ready
echo [1/4] ADB sudah tersedia.

:setup_venv
if exist ".venv\Scripts\python.exe" goto :venv_ready

echo [2/4] Membuat virtual environment (.venv)...
%PY_CMD% -m venv .venv
if errorlevel 1 (
    echo [ERROR] Gagal membuat virtual environment.
    pause
    exit /b 1
)

echo [3/4] Menginstall dependency dari requirements.txt...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Gagal menginstall dependency.
    pause
    exit /b 1
)
goto :run_server

:venv_ready
echo [2/4] Virtual environment .venv sudah siap.
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, uiautomator2" >nul 2>&1
if not errorlevel 1 goto :run_server

echo [3/4] Melengkapi dependency yang belum terpasang...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Gagal menginstall dependency.
    pause
    exit /b 1
)

:run_server
echo [4/4] Menjalankan server dan membuka browser di http://127.0.0.1:8000 ...
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
echo.
echo [INFO] Server berhenti.
pause
