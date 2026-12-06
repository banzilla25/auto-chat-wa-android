# Auto Chat WA Android (PC Controller via ADB)

Aplikasi web dashboard lokal di PC untuk mengirim pesan WhatsApp melalui perangkat Android asli menggunakan **ADB** dan **uiautomator2**.

## Fitur Utama
- **Deteksi Device ADB**: Mendukung koneksi USB maupun Wi-Fi ADB.
- **Pilihan Aplikasi WhatsApp**: Mendukung WhatsApp Reguler (`com.whatsapp`) dan WhatsApp Business (`com.whatsapp.w4b`).
- **Import Data Kontak**: Upload file `.xlsx` atau `.csv`, serta tambah kontak manual. Mendukung variabel template dinamis sesuai nama kolom (misal `{nama}`, `{tagihan}`, `{kota}`).
- **Pengaturan Jeda**: Jeda acak per chat (detik) dan jeda istirahat per batch (menit).
- **Database Lokal (SQLite)**: Menyimpan status pengiriman (`pending`, `sent`, `failed`), mendukung **Pause / Resume / Stop**, ulangi yang gagal, dan ekspor laporan CSV.

## Cara Menjalankan (1x Klik)
1. Aktifkan **USB Debugging** di HP Android dan sambungkan ke PC.
2. Pastikan device terdeteksi (`adb devices`).
3. **Di Windows**: cukup **double-click** file `start.bat` (otomatis buat `.venv`, install dependency, jalankan server, dan buka browser ke `http://127.0.0.1:8000`).
4. **Di Linux/macOS**: jalankan `./start.sh`.

Atau secara manual:
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Menjalankan Test
```bash
pytest -v
```
