@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo   Auto Chat WA Android - One-Click Start
echo ==========================================

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python tidak ditemukan. Install Python 3.10+ terlebih dahulu.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Membuat virtual environment (.venv)...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Gagal membuat virtual environment.
        pause
        exit /b 1
    )
    echo [2/3] Menginstall dependency dari requirements.txt...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Gagal menginstall dependency.
        pause
        exit /b 1
    )
) else (
    echo [1/2] Virtual environment .venv sudah siap.
)

echo [3/3] Menjalankan server dan membuka browser di http://127.0.0.1:8000 ...
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000

pause
