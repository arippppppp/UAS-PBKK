# RuangUNIB — Sistem Reservasi Ruang Kampus Berbasis Django

Aplikasi web **Pemrograman Berbasis Kerangka Kerja (Semester VII — Informatika FT Universitas Bengkulu)** yang mentransformasi proses manual peminjaman ruangan (chat/spreadsheet) menjadi layanan digital dengan **Smart Conflict Detection**, **Best-Fit Room & Time Slot Recommender**, dan **Atomic Conflict-Free Approval**.

## Diagram Dokumentasi
- `docs/diagram_arsitektur.png` — Arsitektur Django MVT + Service Layer
- `docs/erd_ruangunib.png` — ERD 4 entitas berelasi (`User`, `Room`, `Reservation`, `AuditLog`)
- `docs/alur_pengguna.png` — Diagram alur pengguna end-to-end

## Fitur & Persyaratan Teknis
- **Framework:** Django 5.x (arsitektur **MVT** setara MVC).
- **Peran & Kontrol Akses Sisi Server:** `MAHASISWA` dan `PENGELOLA` dengan decorator `@pengelola_required`, pengecekan kepemilikan data, pencegahan *privilege escalation* saat registrasi, dan halaman error 403/404.
- **CRUD:** `Room` (Pengelola) dan `Reservation` (Mahasiswa & Pengelola) + pencatatan `AuditLog`.
- **Kontribusi Orisinal (`reservations/services/scheduler.py`):**
  1. Deteksi bentrok *boundary-safe* (`start_a < end_b and start_b < end_a`).
  2. Rekomendasi hingga 3 ruangan alternatif *best-fit capacity* yang bebas bentrok.
  3. Rekomendasi hingga 3 slot waktu kosong terdekat di hari yang sama.
  4. *Atomic Conflict Guard* (`transaction.atomic()` + `select_for_update()`) saat persetujuan pengelola.

## Instalasi & Menjalankan Secara Lokal

```bash
# 1. Buat & aktifkan virtual environment
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate

# 2. Pasang dependensi
pip install -r requirements.txt

# 3. Siapkan environment variable (JANGAN commit file .env!)
cp .env.example .env
# Edit .env dan isi DJANGO_SECRET_KEY dengan nilai acak panjang

# 4. Buat migrasi & terapkan ke basis data SQLite
python manage.py makemigrations reservations
python manage.py migrate

# 5. Isi data contoh sintetis (bukan data pribadi nyata)
python manage.py seed_data
# Password acak sementara akan dicetak 1x di terminal (atau atur DEMO_SEED_PASSWORD di .env)

# 6. Jalankan server pengembangan
python manage.py runserver
```
Buka `http://127.0.0.1:8000` di browser.

## Menjalankan Pengujian Otomatis

```bash
# Uji unit engine scheduler (murni Python, tanpa Django)
python -m unittest reservations.services.test_scheduler_standalone -v

# Uji integrasi end-to-end Django (8 skenario: normal, bentrok, boundary, validasi, 403, atomic)
python manage.py test reservations -v 2
```

## Akun Demo Sintetis (dibangkitkan oleh `seed_data`)
- `pengelola_demo` (peran `PENGELOLA`)
- `mhs_alpha` (peran `MAHASISWA`)
- `mhs_beta` (peran `MAHASISWA`)
> Kata sandi **tidak** disimpan di repository; ditentukan melalui `--password`, variabel `.env` `DEMO_SEED_PASSWORD`, atau acak sementara saat `seed_data` dijalankan.

## Lisensi & Catatan AI
Lisensi MIT (`LICENSE`). Dokumentasi penggunaan AI generatif tersedia pada `AI_USAGE_LOG.md`.
