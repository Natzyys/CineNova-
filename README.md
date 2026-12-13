# CineNova — sistem booking tiket bioskop

Proyek web full stack untuk alur pemesanan bioskop: melihat film dan jadwal, memilih kursi, menahan kursi selama lima menit, lalu mengonfirmasi tiket. Antarmuka berbahasa Indonesia dan responsif untuk layar ponsel.

## Teknologi

- **Backend:** Python 3.12+ dan Flask
- **Database lokal:** SQLite melalui Flask-SQLAlchemy
- **Database deployment:** PostgreSQL melalui `DATABASE_URL`
- **Frontend:** HTML, CSS, JavaScript tanpa framework
- **Pembayaran:** simulasi konfirmasi, belum terhubung ke penyedia pembayaran

## Menjalankan secara lokal

Buka terminal di folder `cinema-booking`, lalu jalankan:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py app.py
```

Buka **http://127.0.0.1:5000**. Database `cinema.db` dibuat otomatis pada pemakaian pertama dan diisi film serta jadwal contoh.

Setelah setup pertama, kamu juga bisa menjalankan aplikasi dengan klik dua kali `run.bat` di folder proyek. Biarkan jendela terminalnya tetap terbuka selama menggunakan website; untuk menghentikan server tekan `Ctrl+C` di jendela itu.

## Mengedit data dan tampilan

- **Film/jadwal:** edit `instance/cinema.db` menggunakan DB Browser for SQLite. Klik **Write Changes**, lalu muat ulang halaman website. Jika ada film baru tanpa jadwal yang akan datang, tambahkan baris di tabel `screening` juga.
- **Poster lokal:** simpan file gambar di `public/static/images/`, lalu isi kolom `poster` dengan path seperti `/static/images/poster-film.jpg`.
- **Tampilan:** edit `public/static/styles.css` atau `public/static/index.html`, simpan, lalu muat ulang browser. Gunakan `Ctrl+F5` jika browser masih menampilkan CSS lama.
- **Interaksi:** edit `public/static/app.js`, simpan, lalu muat ulang browser.
- **Kode Python/API:** edit `app.py`. Mode debug akan memulai ulang server otomatis saat file disimpan. Jika server berhenti, jalankan lagi `run.bat`.

## Struktur proyek

```text
cinema-booking/
├── app.py                 # API, model data, seed data, alur booking
├── migrate_sqlite_to_postgres.py # Salin data lokal ke PostgreSQL hosted
├── requirements.txt       # Dependensi Python
├── .python-version        # Versi Python untuk Vercel
├── .env.example           # Contoh konfigurasi lokal
├── README.md              # Dokumentasi dan panduan jalan
├── .gitignore
└── public/
    └── static/             # Aset publik untuk Vercel dan Flask lokal
        ├── index.html      # Struktur halaman
        ├── styles.css      # Tema visual dan layout responsif
        ├── app.js          # Interaksi film, kursi, dan checkout
        └── images/         # Poster film lokal
```

Database dibuat lokal pada folder `instance/` oleh Flask. Tidak perlu membuat database atau akun terlebih dahulu.

## Alur dan aturan booking

1. Film dan jadwal dibaca dari API; data contoh dibuat otomatis saat database kosong.
2. Peta studio menampilkan kursi A1–H10. Kursi terisi tidak dapat dipilih.
3. Saat pelanggan mengirim nama, email, jadwal, dan kursi, server membuat booking berstatus `held` selama lima menit.
4. Kendala unik database pada pasangan jadwal dan kursi mencegah dua pelanggan memperoleh kursi yang sama. Jika terjadi benturan, server mengembalikan HTTP 409.
5. Konfirmasi mengubah status ke `confirmed` dan menghasilkan kode tiket. Booking kedaluwarsa dibersihkan ketika endpoint kursi/booking dipanggil.

## API

| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/api/health` | Status layanan |
| `GET` | `/api/movies` | Film beserta jadwal tayang |
| `GET` | `/api/screenings/{id}/seats` | Peta kursi dan kursi yang sudah ditahan/terjual |
| `POST` | `/api/bookings` | Membuat penahanan kursi |
| `GET` | `/api/bookings/{id}` | Melihat detail booking aktif |
| `POST` | `/api/bookings/{id}/checkout` | Mengonfirmasi booking demo |

Contoh payload membuat booking:

```json
{
  "screening_id": 1,
  "name": "Ayu Putri",
  "email": "ayu@example.com",
  "seats": ["C5", "C6"]
}
```

## Struktur data inti

- `Movie`: judul, genre, durasi, rating usia, sinopsis, poster.
- `Screening`: film, bioskop/studio, waktu mulai, harga.
- `Booking`: data pelanggan, status, dan batas waktu penahanan.
- `BookingSeat`: kursi per booking. Constraint unik `screening_id + seat_code` menjadi perlindungan utama dari pemesanan ganda.

## Sebelum dipakai untuk operasional

Ini fondasi aplikasi/demo, bukan konfigurasi siap produksi. Untuk peluncuran, tambahkan autentikasi dan peran admin, CRUD film/jadwal/studio, integrasi payment gateway dan webhook, pengiriman tiket email/QR, kebijakan refund, audit log, migrasi database, konfigurasi secret, serta database server (misalnya PostgreSQL). Untuk beberapa worker/server, proses kedaluwarsa perlu dijalankan sebagai job terjadwal; SQLite lokal cocok untuk demo dan pengembangan.

## Persiapan deploy Vercel

Vercel menjalankan Flask sebagai function. Aset web berada di `public/static/`, sedangkan database produksi harus berupa PostgreSQL hosted karena SQLite di folder proyek hanya untuk lokal.

1. Buat database PostgreSQL hosted dan simpan connection string sebagai `DATABASE_URL` (gunakan URL pooled bila penyedia database menyediakannya).
2. Instal dependensi di virtual environment proyek dengan `pip install -r requirements.txt`.
3. Atur `DATABASE_URL` dan `AUTO_INIT_DB=false` di PowerShell, lalu jalankan `python migrate_sqlite_to_postgres.py` satu kali. Skrip menyalin film, jadwal, booking, dan kursi dari `instance/cinema.db` ke database PostgreSQL yang masih kosong.
4. Tambahkan `DATABASE_URL` dan `AUTO_INIT_DB=false` sebagai Environment Variables Vercel.
5. Push proyek ke GitHub dan impor repository tersebut di Vercel.

Jangan commit `.env` atau connection string database ke GitHub. File `.env.example` hanya contoh format, bukan kredensial.
