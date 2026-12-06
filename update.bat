@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo   Auto Chat WA Android - Auto Updater
echo ==========================================

if exist ".git" (
    echo [1/2] Repo Git terdeteksi. Menarik update terbaru...
    git pull --ff-only
    if errorlevel 1 (
        echo [ERROR] Gagal git pull. Pastikan tidak ada konflik file lokal.
        pause
        exit /b 1
    )
) else (
    echo [1/2] Mengunduh versi terbaru dari GitHub (data lokal tetap aman)...
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
      "$tmp = Join-Path $env:TEMP ('autochat_upd_' + [guid]::NewGuid().ToString('N'));" ^
      "New-Item -ItemType Directory -Path $tmp | Out-Null;" ^
      "$zip = Join-Path $tmp 'main.zip';" ^
      "Invoke-WebRequest -Uri 'https://github.com/banzilla25/auto-chat-wa-android/archive/refs/heads/main.zip' -OutFile $zip;" ^
      "Expand-Archive -Path $zip -DestinationPath $tmp -Force;" ^
      "$src = Join-Path $tmp 'auto-chat-wa-android-main';" ^
      "Get-ChildItem -Path $src -Force | Where-Object { $_.Name -notin @('data','.venv','tools') } | ForEach-Object { Copy-Item -Path $_.FullName -Destination '%~dp0' -Recurse -Force };" ^
      "Remove-Item -Path $tmp -Recurse -Force"
    if errorlevel 1 (
        echo [ERROR] Gagal mengunduh update. Pastikan koneksi internet aktif.
        pause
        exit /b 1
    )
)

if exist ".venv\Scripts\python.exe" (
    echo [2/2] Memperbarui dependency Python di .venv...
    ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt
) else (
    echo [2/2] .venv belum ada, dependency akan di-install saat start.bat dijalankan.
)

echo.
echo [SELESAI] Aplikasi berhasil di-update! Folder data/ tetap aman.
pause
