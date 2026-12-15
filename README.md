# CineNova — sistem booking tiket bioskop

Proyek web full stack untuk alur pemesanan bioskop: melihat film dan jadwal, memilih kursi, menahan kursi selama lima menit, lalu mengonfirmasi tiket. Antarmuka berbahasa Indonesia dan responsif untuk layar ponsel.

## Teknologi

- **Backend:** Python 3.12+ dan Flask
- **Autentikasi:** Google OAuth 2.0 / OpenID Connect melalui Authlib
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

## Login, akun, dan panel admin

Pengguna masuk menggunakan akun Google. Pengguna biasa dapat memilih film, memesan kursi, melihat riwayat, dan membatalkan penahanan kursi yang belum dikonfirmasi. Admin dapat mengelola film, jadwal, dan pesanan pelanggan melalui `/admin`.

Role tidak dapat dipilih dari browser. Daftar email admin ditentukan di server melalui `ADMIN_EMAILS` (pisahkan beberapa alamat dengan koma); semua email Google terverifikasi lain mendapat role `user`. Tambahkan environment variables berikut ke Vercel:

- `SECRET_KEY`: rahasia acak panjang untuk menandatangani sesi login.
- `GOOGLE_CLIENT_ID` dan `GOOGLE_CLIENT_SECRET`: kredensial OAuth Web application dari Google Cloud Console.
- `GOOGLE_REDIRECT_URI`: `https://cinenova-black.vercel.app/auth/google/callback`.
- `ADMIN_EMAILS`: email Google yang diberi hak admin.

Di Google Cloud Console, konfigurasi Google Auth Platform dan buat OAuth client tipe **Web application**. Daftarkan URL callback di atas persis di **Authorized redirect URIs**. Untuk lokal, callback-nya `http://127.0.0.1:5000/auth/google/callback`; atur `GOOGLE_REDIRECT_URI` sesuai alamat yang dipakai. Jangan bagikan atau commit Client Secret dan `SECRET_KEY`. Untuk publikasi OAuth terverifikasi, Google mensyaratkan domain yang dapat dibuktikan kepemilikannya; bila domain `vercel.app` tidak diterima untuk verifikasi publik, gunakan domain kustom milikmu.

Database lokal membuat tabel akun melalui `create_all()`. Sebelum deploy versi OAuth, jalankan satu kali SQL di `migrations/001_create_app_user.sql` melalui Neon SQL Editor untuk membuat tabel akun produksi. Data akun menyimpan subject Google, email terverifikasi, nama, foto profil, role, dan waktu login. Booking lama tetap dapat dibaca oleh admin; akses booking pengguna dibatasi berdasarkan email akun Google.

## Struktur proyek

```text
cinema-booking/
├── app.py                 # API, model data, seed data, alur booking
├── migrate_sqlite_to_postgres.py # Salin data lokal ke PostgreSQL hosted
├── requirements.txt       # Dependensi Python
├── migrations/            # SQL migrasi produksi
│   └── 001_create_app_user.sql
├── .python-version        # Versi Python untuk Vercel
├── .env.example           # Contoh konfigurasi lokal
├── README.md              # Dokumentasi dan panduan jalan
├── .gitignore
└── public/
    └── static/             # Aset publik untuk Vercel dan Flask lokal
        ├── index.html      # Struktur halaman
        ├── styles.css      # Tema visual dan layout responsif
        ├── app.js          # Interaksi film, kursi, dan checkout
        ├── account.html/js # Riwayat booking pengguna
        ├── admin.html/js   # Pengelolaan film, jadwal, dan pesanan
        ├── portal.css      # Tampilan area akun/admin
        └── images/         # Poster film lokal
```

Database dibuat lokal pada folder `instance/` oleh Flask. Tidak perlu membuat database atau akun terlebih dahulu.

## Alur dan aturan booking

1. Film dan jadwal dibaca dari API; data contoh dibuat otomatis saat database kosong.
2. Peta studio menampilkan kursi A1–H10. Kursi terisi tidak dapat dipilih.
3. Pelanggan masuk lewat Google OAuth sebelum memesan. Nama dan email booking diambil dari profil Google terverifikasi; kursi ditahan selama lima menit.
4. Kendala unik database pada pasangan jadwal dan kursi mencegah dua pelanggan memperoleh kursi yang sama. Jika terjadi benturan, server mengembalikan HTTP 409.
5. Konfirmasi mengubah status ke `confirmed` dan menghasilkan kode tiket. Booking kedaluwarsa dibersihkan ketika endpoint kursi/booking dipanggil.

## API

| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/api/health` | Status layanan |
| `GET` | `/api/me` | Profil dan role akun aktif |
| `GET` | `/api/movies` | Film beserta jadwal tayang |
| `GET` | `/api/screenings/{id}/seats` | Peta kursi dan kursi yang sudah ditahan/terjual |
| `POST` | `/api/bookings` | Membuat penahanan kursi (harus login) |
| `GET` | `/api/my/bookings` | Riwayat pesanan akun aktif |
| `GET` | `/api/bookings/{id}` | Melihat detail booking milik sendiri |
| `POST` | `/api/bookings/{id}/checkout` | Mengonfirmasi booking demo milik sendiri |
| `POST` | `/api/bookings/{id}/cancel` | Membatalkan penahanan kursi milik sendiri |
| `GET` | `/api/admin/overview` | Ringkasan dashboard (admin) |
| `GET` | `/api/admin/bookings` | Daftar pesanan pelanggan (admin) |
| `POST/PATCH/DELETE` | `/api/admin/movies` | Buat/edit/hapus film (admin; edit/hapus memakai ID) |
| `POST/DELETE` | `/api/admin/screenings` | Buat/hapus jadwal (admin; hapus memakai ID) |

Contoh payload membuat booking setelah login:

```json
{
  "screening_id": 1,
  "seats": ["C5", "C6"]
}
```

## Struktur data inti

- `Movie`: judul, genre, durasi, rating usia, sinopsis, poster.
- `Screening`: film, bioskop/studio, waktu mulai, harga.
- `Booking`: data pelanggan, status, dan batas waktu penahanan.
- `BookingSeat`: kursi per booking. Constraint unik `screening_id + seat_code` menjadi perlindungan utama dari pemesanan ganda.
- `User`: identitas Google terverifikasi dan role `user` atau `admin`; role admin hanya diberikan kepada email yang ditentukan di konfigurasi server.

## Batas operasional saat ini

Login Google dan pemisahan role sudah disediakan. Konfirmasi pembayaran masih simulasi, belum ada payment gateway/webhook, email tiket/QR, mekanisme refund, audit log, atau job terjadwal. Jangan menganggap pesanan berstatus `confirmed` sebagai pembayaran sungguhan sebelum integrasi pembayaran ditambahkan. SQLite lokal cocok untuk pengembangan; deployment memakai PostgreSQL hosted.

## Persiapan deploy Vercel

Vercel menjalankan Flask sebagai function. Aset web berada di `public/static/`, sedangkan database produksi harus berupa PostgreSQL hosted karena SQLite di folder proyek hanya untuk lokal.

1. Buat database PostgreSQL hosted dan simpan connection string sebagai `DATABASE_URL` (gunakan URL pooled bila penyedia database menyediakannya).
2. Instal dependensi di virtual environment proyek dengan `pip install -r requirements.txt`.
3. Atur `DATABASE_URL` dan `AUTO_INIT_DB=false` di PowerShell, lalu jalankan `python migrate_sqlite_to_postgres.py` satu kali. Skrip menyalin film, jadwal, booking, dan kursi dari `instance/cinema.db` ke database PostgreSQL yang masih kosong.
4. Tambahkan `DATABASE_URL` dan `AUTO_INIT_DB=false` sebagai Environment Variables Vercel.
5. Tambahkan `SECRET_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, dan `ADMIN_EMAILS` ke Environment Variables Vercel.

Jangan commit `.env` atau connection string database ke GitHub. File `.env.example` hanya contoh format, bukan kredensial.
