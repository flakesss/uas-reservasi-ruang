# Reservasi Ruang Rapat & Studio

Tugas Besar UAS Cloud Computing & Containerization: **Studi Kasus 3 – Reservasi Ruang Rapat & Studio**.
Pemesanan ruang diskusi/studio dengan validasi jadwal agar tidak terjadi bentrok waktu (*double booking*),
berjalan di arsitektur multi-container: Nginx Load Balancer (Round Robin), backend Python yang di-scale
horizontal, Named Volume, Grafana k6, dan CI/CD Jenkins.

## Anggota & Pembagian Peran

| Nama | NIM | GitHub | Peran | Berkas utama |
|---|---|---|---|---|
| Hatta Dwi Putranto | 101012330137 | [@flakesss](https://github.com/flakesss) | Docker / Nginx / k6 (Ketua) | `docker-compose.yml`, `nginx/`, `tests/`, `scripts/` |
| Fakhri Muhammad Al Hisyam | 101012300055 | [@zepunnn](https://github.com/zepunnn) | Backend REST API (Python) | [`backend/`](backend/) |
| Alifia Anjelita | _isi NIM_ | [@alifiaanjelita49-jpg](https://github.com/alifiaanjelita49-jpg) | Frontend UI | [`frontend/`](frontend/) |
| Edric Wijaya | 101012400375 | [@cird-v](https://github.com/cird-v) | Jenkins CI/CD | `Jenkinsfile`, [`jenkins/`](jenkins/) |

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
├── scripts/              # Hatta   - benchmark, cek load balancing, uji data immunity
├── results/              #         - hasil k6 (JSON + tabel)
└── docker-compose.yml    # Hatta   - arsitektur multi-container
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
| GET | `/rooms` | Daftar ruang rapat & studio | `200 {"data":[{"id","name","type","capacity"}],"container_id"}` |
| GET | `/reservations` | Daftar reservasi (opsional `?room_id=&date=`) | `200 {"data":[...]}` |
| GET | `/reservations/{id}` | Detail reservasi | `200` / `404` |
| POST | `/reservations` | `{"room_id":1,"booker_name":"Hatta","date":"2026-12-24","start_time":"09:00","end_time":"10:00","purpose":"Rapat"}` | `201 {"data":{...,"id"}}` / `400` input salah / `404` ruang tidak ada / `409` jadwal bentrok |
| PUT | `/reservations/{id}` | Field yang diubah dan/atau `status` | `200` / `400` / `404` / `409` |
| DELETE | `/reservations/{id}` | Hapus reservasi | `200` / `404` |

Aturan bentrok: ruang sama + tanggal sama + `start_time < end_time_lama AND end_time > start_time_lama`.
Status reservasi: `Pending → Confirmed → Selesai` atau `Dibatalkan`.

## Menjalankan Secara Lokal

Prasyarat: Docker Desktop / Docker Engine + Compose v2.

```bash
git clone <url-repo> && cd uas-reservasi-ruang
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

_Tempel output / screenshot di sini._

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

_Tabel di bawah diisi otomatis dari `results/benchmark.md` setelah `bash scripts/benchmark.sh`._

<!-- K6_TABLE_START -->
| Replika | Throughput (RPS) | p(95) (ms) | Error Rate |
|---:|---:|---:|---:|
| 1 | – | – | – |
| 2 | – | – | – |
| 3 | – | – | – |
<!-- K6_TABLE_END -->

## Persistensi Data (Named Volume)

`bash scripts/data_immunity.sh` membuat reservasi penanda, menghapus paksa **semua** kontainer backend
(`docker rm -f`), membangun ulang klaster, lalu memverifikasi jumlah data dan reservasi penanda masih utuh.

## CI/CD Jenkins

Otomatisasi *build*, pengujian, dan *deployment* dijalankan oleh [`Jenkinsfile`](Jenkinsfile) deklaratif dengan **4 stage utama** yang terpicu otomatis melalui **GitHub Webhook** (`triggers { githubPush() }`) dan autentikasi **GitHub Personal Access Token (PAT)**.

```mermaid
flowchart LR
    DEV["git push (main)"] --> GH["GitHub Repo<br/>Webhook POST"]
    GH -->|"HTTPS Tunnel<br/>(cloudflared / ngrok)"| JK["Jenkins CI/CD<br/>:8090"]
    JK --> S1["1. Checkout SCM"]
    S1 --> S2["2. Syntax &amp; Integrity Test<br/>py_compile + unittest + compose config"]
    S2 --> S3["3. Build &amp; Scale Deploy<br/>docker compose up -d --build --scale backend=2"]
    S3 --> S4["4. Health Check Verification<br/>curl -f /api/health + X-Handled-By"]
```

| Stage | Nama Tahapan | Aktivitas & Kriteria Keberhasilan |
|---|---|---|
| Stage 1 | `Checkout SCM` | Menarik kode terbaru dari GitHub otomatis saat event `push` (`checkout scm`). |
| Stage 2 | `Syntax & Integrity Test` | Menjalankan `python3 -m py_compile backend/*.py backend/tests/*.py`, unit test `unittest`, dan `docker compose config --quiet`. Pipeline berhenti otomatis bila ada galat. |
| Stage 3 | `Build & Scale Deploy` | Membangun ulang image terbaru dan menjalankan klaster minimal 2 replika backend (`docker compose up -d --build --scale backend=2 --remove-orphans`) tanpa menghapus Named Volume `room-reservation-data`. |
| Stage 4 | `Health Check Verification` | Memverifikasi layanan via Nginx menggunakan `curl -fsS` ke `/api/health` (otomatis memilih `host.docker.internal` di dalam kontainer Jenkins atau `localhost` di host), mengecek `/api/rooms`, dan menampilkan distribusi `X-Handled-By`. |

### Menjalankan Jenkins Lokal

```bash
# Jalankan Jenkins (port 8090 agar tidak bentrok dengan aplikasi di port 8080)
docker compose -f jenkins/docker-compose.jenkins.yml up -d --build

# Ambil initial admin password
docker exec uas-jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

Panduan lengkap konfigurasi Credential PAT, Pipeline Job, ekspos Webhook (`cloudflared` / `ngrok`), dan catatan teknis tersedia di [`jenkins/README.md`](jenkins/README.md).
