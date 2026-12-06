# Auto Chat WA Android (PC Controller via ADB)

Aplikasi web dashboard lokal di PC untuk mengirim pesan WhatsApp melalui perangkat Android asli menggunakan **ADB** dan **uiautomator2**.

## Fitur Utama
- **Deteksi Device ADB & Pre-Flight Check**: Mendukung koneksi USB maupun Wi-Fi ADB, cek status WhatsApp & layar HP.
- **Pilihan Aplikasi WhatsApp**: Mendukung WhatsApp Reguler (`com.whatsapp`) dan WhatsApp Business (`com.whatsapp.w4b`).
- **Import Data Kontak (.xlsx / .csv)**: Auto-deteksi header kolom, mapping kolom manual, skip nomor duplikat otomatis, dan tombol klik-langsung tag `{header}` (`{username}`, `{kota}`, dll.).
- **Multi-Template Acak & Spintax**: Variasi template acak per penerima + spintax `{Halo|Hai|Selamat siang}`.
- **Test Kirim & Mode Simulasi (Dry-Run)**: Uji coba 1 pesan ke nomor sendiri atau simulasi penuh tanpa mengirim.
- **Pengaturan Jeda & Multi-Kampanye**: Jeda acak per chat (detik), jeda istirahat per batch (menit), Pause/Resume/Stop, riwayat per kampanye (SQLite), dan ekspor laporan CSV.

## Persiapan Awal (Cukup 1x)
1. **Install Python 3.10+** di PC ([python.org/downloads](https://www.python.org/downloads/)) — saat instalasi di Windows, pastikan mencentang **"Add Python to PATH"**.
2. **Aktifkan USB Debugging di HP Android**:
   - Buka **Settings / Pengaturan** → **About Phone / Tentang Ponsel** → ketuk **Build Number / Nomor Bentukan** sebanyak **7x** sampai muncul *"You are now a developer!"*.
   - Masuk ke **Settings** → **Developer Options / Opsi Pengembang** → aktifkan **USB Debugging**.
   - Sambungkan HP ke PC pakai kabel USB, lalu jika muncul pop-up *"Allow USB debugging?"* di layar HP, centang *Always allow* dan pilih **OK / Izinkan**.

> **Catatan:** Kamu **tidak perlu** repot mengunduh ADB secara manual. Script `start.bat` / `start.sh` akan otomatis mengunduh **Android Platform Tools (ADB)** resmi dari Google jika belum ada di PC kamu.

## Cara Menjalankan (1x Klik)
- **Di Windows**: cukup **double-click** file `start.bat` (otomatis cek/download ADB, buat `.venv`, install semua dependency, jalankan server, dan buka browser ke `http://127.0.0.1:8000`).
- **Di Linux/macOS**: jalankan `./start.sh`.

## Cara Update Aplikasi (Tanpa Menghapus Data)
- **Di Windows**: cukup **double-click** file `update.bat`.
- **Di Linux/macOS**: jalankan `./update.sh`.
- Script updater otomatis mengambil versi terbaru dari GitHub (`git pull` jika pakai Git, atau download ZIP terbaru jika tidak pakai Git) **tanpa menghapus** database kontak/kampanye di folder `data/`, `.venv/`, maupun `tools/`.

## Menjalankan Test
```bash
pytest -v
```
