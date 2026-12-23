# Frontend — Reservasi Ruang Rapat & Studio

## Peran & Cakupan (Alifia)
- Membangun antarmuka web (`frontend/index.html`, `style.css`, `app.js`) menggunakan Vanilla JS `fetch()`.
- Menampilkan katalog ruang, form reservasi, tabel reservasi (edit, hapus, ubah status), pesan error (termasuk jadwal bentrok), dan badge container ID.

## Struktur File
- `frontend/index.html` — Layout katalog ruang, form reservasi, alert error (`#alert-box`), badge container (`#container-id`), dan tabel reservasi.
- `frontend/style.css` — Styling UI, badge status, dan alert sukses/error.
- `frontend/app.js` — Integrasi API via `fetch()` tanpa framework, CRUD reservasi, penanganan error (`409` / jadwal bentrok), dan update badge load balancing (`X-Handled-By` / `X-Container-Id`).

## Daftar Endpoint yang Digunakan
- `GET /api/rooms` — Mengambil daftar ruang rapat & studio.
- `GET /api/reservations` — Mengambil daftar reservasi.
- `POST /api/reservations` — Membuat reservasi baru (`409` / field `error` jika jadwal bentrok).
- `PUT /api/reservations/:id` — Mengubah data atau status reservasi (`Pending` -> `Confirmed` -> `Selesai` / `Dibatalkan`).
- `DELETE /api/reservations/:id` — Menghapus reservasi.

## Cara Menjalankan & Uji
1. **Cek tampilan UI lokal (tanpa backend):**
   `python -m http.server 5500 --directory .\frontend` lalu buka `http://localhost:5500`.
2. **Uji integrasi penuh (Docker Compose):**
   - Jalankan stack Docker Compose sesuai panduan tim (Nginx + replika backend).
   - Buka `http://localhost:8080`.
   - Uji tambah, edit, ubah status, dan hapus reservasi.
   - Uji *double booking* di ruang/tanggal/jam yang sama untuk memastikan pesan **jadwal bentrok** muncul.
   - Klik **Refresh** / lakukan beberapa request sambil memantau badge **Dilayani oleh:** agar terlihat perpindahan container (load balancing).