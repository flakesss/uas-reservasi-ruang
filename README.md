# Reservasi Ruang Rapat & Studio

Tugas Besar UAS Cloud Computing & Containerization: **Studi Kasus 3 – Reservasi Ruang Rapat & Studio**.
Pemesanan ruang diskusi/studio dengan validasi jadwal agar tidak terjadi bentrok waktu (*double booking*),
berjalan di arsitektur multi-container: Nginx Load Balancer (Round Robin), backend Python yang di-scale
horizontal, Named Volume, Grafana k6, dan CI/CD Jenkins.

| Tautan | |
|---|---|
| Repositori GitHub | <https://github.com/flakesss/uas-reservasi-ruang> |
| Video Demo & Uji Keandalan | [Google Drive](https://drive.google.com/file/d/1D1kwidVttSKvaADgLYP6VkQmTeQDeaQJ/view?usp=drivesdk) |

## Anggota & Pembagian Peran

| Nama | NIM | GitHub | Peran | Berkas utama |
|---|---|---|---|---|
| Hatta Dwi Putranto | 101012330137 | [@flakesss](https://github.com/flakesss) | Docker / Nginx / k6 (Ketua) | `docker-compose.yml`, `nginx/`, `tests/`, `scripts/` |
| Fakhri Muhammad Al Hisyam | 101012300055 | [@zepunnn](https://github.com/zepunnn) | Backend REST API (Python) | [`backend/`](backend/) |
| Alifia Anjelita | 101012330149 | [@alifiaanjelita49-jpg](https://github.com/alifiaanjelita49-jpg) | Frontend UI | [`frontend/`](frontend/) |
| Edric Wijaya | _isi NIM_ | [@cird-v](https://github.com/cird-v) | Jenkins CI/CD | `Jenkinsfile`, [`jenkins/`](jenkins/) |

Alur kerja git kelompok: lihat [CONTRIBUTING.md](CONTRIBUTING.md).

## Struktur Repositori

```
uas-reservasi-ruang/
├── backend/              # Fakhri  - Flask REST API, Dockerfile, unit test
├── frontend/             # Alifia  - index.html, style.css, app.js (Vanilla JS fetch)
├── jenkins/              # Edric   - catatan & screenshot CI/CD
├── Jenkinsfile           # Edric   - pipeline 4 stage
├── nginx/                # Hatta   - nginx.conf (Load Balancer) + Dockerfile
├── tests/stress_test.js  # Hatta   - skrip Grafana k6
├── tests/mock-backend/   # Hatta   - backend uji ringan untuk menguji infrastruktur
├── scripts/              # Hatta   - benchmark, cek load balancing, uji data immunity
├── results/              #         - hasil k6 (JSON + tabel)
├── docker-compose.yml    # Hatta   - arsitektur multi-container
└── docker-compose.mock.yml # Hatta - override: backend diganti mock backend
```

## Arsitektur

```mermaid
flowchart LR
    U[Browser / k6] -->|":8080"| N
    subgraph app-net [Custom Bridge Network: app-net]
        N["nginx<br/>Load Balancer Round Robin<br/>+ Frontend UI"]
        N -->|"backend:5000 (DNS Docker)"| B1[backend #1]
        N --> B2[backend #2]
        N --> B3[backend #N]
    end
    B1 --> V[("Named Volume<br/>room-reservation-data<br/>/data/reservations.db")]
    B2 --> V
    B3 --> V
```

```
                 port publik 8080
Browser / k6 ─────────────► ┌──────────── app-net (custom bridge) ────────────┐
                            │  nginx  (Reverse Proxy L7 + Frontend statis)    │
                            │    │  upstream backend:5000  (Round Robin)      │
                            │    ├──► backend-1 ┐                             │
                            │    ├──► backend-2 ├──► room-reservation-data    │
                            │    └──► backend-N ┘    (SQLite, Named Volume)   │
                            └─────────────────────────────────────────────────┘
```

| Layer | Service | Keterangan |
|---|---|---|
| Load Balancer + Frontend | `nginx` | Satu-satunya port publik (`${APP_PORT:-8080}:80`). `/` = frontend, `/api/*` = proxy ke backend. Header `X-Handled-By` = Container ID replika. |
| Backend API | `backend` | Python, port 5000 internal, **tanpa port host** → bisa `--scale backend=N`. |
| Storage | `room-reservation-data` | Named Volume, dipasang di `/data` pada setiap replika backend. |
| Network | `app-net` | Custom bridge, antar-layanan memakai nama service (Embedded DNS), tanpa hardcode IP. |

Nginx memakai `resolver 127.0.0.11 valid=5s` + `server backend:5000 resolve`, sehingga replika baru hasil
`docker compose up -d --scale backend=N` otomatis ikut menerima traffic tanpa restart Nginx.

## Kontrak API

Semua endpoint diakses lewat Nginx dengan prefix `/api` (contoh `http://localhost:8080/api/rooms`).
Backend sendiri melayani path tanpa prefix (`/rooms`) di port 5000.

**Aturan untuk backend (wajib, dipakai Nginx, k6, dan skrip uji):**
- Setiap respons JSON berisi `container_id` (`socket.gethostname()`).
- Setiap respons mengirim header `X-Container-Id: <hostname>` → diteruskan Nginx sebagai `X-Handled-By`.
- Data disimpan di SQLite pada path env `DB_PATH` (default `/data/reservations.db`), listen di env `PORT` (5000).
- Image backend memiliki `python` (dipakai healthcheck Compose).

| Method | Endpoint | Body / Keterangan | Respons |
|---|---|---|---|
| GET | `/health` | Cek kesehatan | `200 {"status":"ok","container_id":...}` |
| GET | `/rooms` | Daftar ruang rapat & studio | `200 {"data":[{"id","name","type","capacity","location","facilities"}],"container_id"}` |
| GET | `/reservations` | Daftar reservasi (opsional `?room_id=&date=`) | `200 {"data":[...]}` |
| GET | `/reservations/{id}` | Detail reservasi | `200` / `404` |
| POST | `/reservations` | `{"room_id":1,"booker_name":"Hatta","booker_nim":"101012330137","date":"2026-12-24","start_time":"09:00","end_time":"10:00","purpose":"Rapat"}` (`booker_nim` opsional) | `201 {"data":{...,"id"}}` / `400` input salah / `404` ruang tidak ada / `409` jadwal bentrok |
| PUT / PATCH | `/reservations/{id}` | Field yang diubah dan/atau `status` | `200` / `400` / `404` / `409` |
| DELETE | `/reservations/{id}` | Hapus reservasi | `200` / `404` |

Aturan bentrok: ruang sama + tanggal sama + `start_time < end_time_lama AND end_time > start_time_lama`.
Status reservasi: `Pending → Confirmed → Selesai` atau `Dibatalkan`.

## Menjalankan Secara Lokal

Prasyarat: Docker Desktop / Docker Engine + Compose v2.

```bash
git clone https://github.com/flakesss/uas-reservasi-ruang.git && cd uas-reservasi-ruang
docker compose up -d --build --scale backend=2
# buka http://localhost:8080
# jika port 8080 sudah terpakai:
APP_PORT=8088 docker compose up -d --build --scale backend=2
```

| Perintah | Fungsi |
|---|---|
| `docker compose up -d --scale backend=3` | Scale-out ke 3 replika (Nginx otomatis mendeteksi) |
| `bash scripts/lb_check.sh 12` | Bukti Round Robin via header `X-Handled-By` |
| `bash scripts/benchmark.sh 1 2 3` | Stress test k6 untuk 1, 2, 3 replika + tabel hasil |
| `bash scripts/data_immunity.sh` | `docker rm -f` semua backend lalu verifikasi data utuh |
| `docker compose down` | Matikan klaster (data tetap ada di volume) |

## Pembuktian Load Balancing (X-Handled-By)

```bash
for i in $(seq 1 6); do curl -s -D - -o /dev/null http://localhost:8080/api/health | grep -i x-handled-by; done
```

Hasil `bash scripts/lb_check.sh 10` dengan 2 replika (Round Robin bergantian 5:5):

```
request  1 -> X-Handled-By: ea8fa291c33a
request  2 -> X-Handled-By: cd16c46bd850
request  3 -> X-Handled-By: ea8fa291c33a
request  4 -> X-Handled-By: cd16c46bd850
...
Distribusi request per kontainer:
      5 cd16c46bd850
      5 ea8fa291c33a
```

Setelah `docker compose up -d --scale backend=3` (tanpa restart Nginx), 9 request terbagi 3:3:3.

## Hasil Stress Test Grafana k6 (1 vs N Replika)

Skrip: `tests/stress_test.js`, dijalankan dari kontainer `grafana/k6` di jaringan `app-net`.
Skenario `ramping-vus`: 0 → 30 VU (20 dtk) → 60 VU (20 dtk) → tahan 60 VU (30 dtk) → 0 (10 dtk).
Setiap iterasi: `GET /rooms` → `GET /reservations`, lalu dengan peluang `WRITE_RATIO` (default 10%)
`POST /reservations` → `DELETE` reservasi tersebut (ukuran database tetap stabil antar-skenario).
Target: p(95) < 300 ms, error rate < 1% (409 bentrok dihitung respons valid).

```bash
bash scripts/benchmark.sh 1 2 3                 # hasil: results/k6_<N>_replika.json + results/benchmark.md
PEAK_VU=100 WRITE_RATIO=0.2 bash scripts/benchmark.sh 1 3
```

Catatan analisis: operasi baca terbagi ke semua replika sehingga throughput naik dan p(95) turun saat
scale-out. Operasi tulis tetap antre pada satu file SQLite di Named Volume (SQLite hanya mengizinkan satu
penulis dalam satu waktu), sehingga beban yang didominasi tulis tidak ikut membaik dengan menambah replika.

Hasil 23 Desember 2026, Docker Desktop (16 CPU), backend = mock backend (`tests/mock-backend`),
sumber: [`results/benchmark.md`](results/benchmark.md).

<!-- K6_TABLE_START -->
| Replika | Peak VU | Total Request | Throughput (RPS) | Avg (ms) | Median (ms) | p(95) (ms) | Error Rate | p(95) < 300ms | Error < 1% |
|---:|---:|---:|---:|---:|---:|---:|---:|:---:|:---:|
| 1 | 60 | 32,858 | 410.5 | 54.4 | 47.5 | 107.9 | 0.00% | ✅ | ✅ |
| 2 | 60 | 40,264 | 502.9 | 36.0 | 43.8 | 48.2 | 0.00% | ✅ | ✅ |
| 3 | 60 | 41,320 | 515.9 | 33.8 | 43.7 | 48.1 | 0.00% | ✅ | ✅ |

- 2 replika vs 1 replika: throughput +22.5%, p(95) -55.3%
- 3 replika vs 1 replika: throughput +25.7%, p(95) -55.4%
<!-- K6_TABLE_END -->

Dari 1 ke 2 replika p(95) turun lebih dari separuh. Dari 2 ke 3 replika peningkatannya kecil karena pada
60 VU dua replika sudah cukup menampung beban; batasnya berpindah ke generator beban k6, bukan server.

## Mock Backend untuk Uji Infrastruktur

`tests/mock-backend/` adalah backend uji ringan (standard library Python) yang mengikuti Kontrak API.
Dipakai untuk menguji Nginx, scaling, k6, dan volume secara mandiri dari backend asli:

```bash
export COMPOSE_FILE="docker-compose.yml;docker-compose.mock.yml"   # Linux/macOS: pemisah ":"
APP_PORT=8088 docker compose up -d --build --scale backend=2
```

## Persistensi Data (Named Volume)

`bash scripts/data_immunity.sh` membuat reservasi penanda, menghapus paksa **semua** kontainer backend
(`docker rm -f`), membangun ulang klaster, lalu memverifikasi jumlah data dan reservasi penanda masih utuh.

## CI/CD Jenkins

_Bagian Edric: Jenkinsfile 4 stage (Checkout SCM → Syntax & Integrity Test → Build & Scale Deploy →
Health Check), PAT credential, GitHub Webhook._

Catatan untuk Stage 4: dari dalam kontainer Jenkins, `localhost` adalah kontainer Jenkins sendiri.
Gunakan `curl -f http://host.docker.internal:${APP_PORT:-8080}/api/health`.
