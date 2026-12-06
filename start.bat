@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo   Auto Chat WA Android - One-Click Start
echo ==========================================

:: 1. Pastikan Python tersedia
where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python tidak ditemukan.
    echo Silakan install Python 3.10+ dari https://www.python.org/downloads/
    echo PENTING: Centang "Add Python to PATH" saat install!
    pause
    exit /b 1
)

:: 2. Pastikan ADB tersedia (download otomatis dari Google jika belum ada)
set "LOCAL_ADB_DIR=%~dp0tools\platform-tools"
if exist "%LOCAL_ADB_DIR%\adb.exe" (
    set "PATH=%LOCAL_ADB_DIR%;%PATH%"
)

where adb >nul 2>&1
if errorlevel 1 (
    echo [1/4] ADB belum terpasang. Mengunduh Android Platform Tools resmi dari Google...
    if not exist "%~dp0tools" mkdir "%~dp0tools"
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
      "Invoke-WebRequest -Uri 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip' -OutFile '%~dp0tools\platform-tools.zip'; Expand-Archive -Path '%~dp0tools\platform-tools.zip' -DestinationPath '%~dp0tools' -Force; Remove-Item '%~dp0tools\platform-tools.zip'"
    if not exist "%LOCAL_ADB_DIR%\adb.exe" (
        echo [ERROR] Gagal mengunduh ADB. Pastikan koneksi internet aktif.
        pause
        exit /b 1
    )
    set "PATH=%LOCAL_ADB_DIR%;%PATH%"
    echo       ADB berhasil dipasang di tools\platform-tools\adb.exe
) else (
    echo [1/4] ADB sudah tersedia.
)

:: 3. Buat virtual environment & install dependency Python jika belum ada
if not exist ".venv\Scripts\python.exe" (
    echo [2/4] Membuat virtual environment (.venv)...
    python -m venv .venv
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
) else (
    echo [2/4] Virtual environment .venv sudah siap.
)

:: 4. Jalankan server & buka browser
echo [4/4] Menjalankan server dan membuka browser di http://127.0.0.1:8000 ...
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000

pause
