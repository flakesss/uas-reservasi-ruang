# CI/CD Jenkins — Edric Wijaya

Penanggung jawab: **Edric Wijaya** (`101012400375` / `@cird-v`). Branch kerja: `feature/jenkins`.
Berkas utama: [`Jenkinsfile`](../Jenkinsfile) di root repositori, disertai konfigurasi kontainer Jenkins lokal di folder ini.

## Arsitektur & Berkas CI/CD

| Berkas | Fungsi |
|---|---|
| `Jenkinsfile` | Pipeline deklaratif 4 stage dengan trigger `githubPush()` |
| `jenkins/Dockerfile` | Image Jenkins LTS dilengkapi `python3`, `python3-flask`, `docker-ce-cli`, `docker-compose-plugin`, dan pra-instal plugin Jenkins |
| `jenkins/plugins.txt` | Daftar plugin wajib (`git`, `github`, `workflow-aggregator`, `pipeline-stage-view`, `credentials-binding`, `timestamper`, `ws-cleanup`) |
| `jenkins/docker-compose.jenkins.yml` | Menjalankan kontainer Jenkins pada port host `8090` (bebas bentrok port `8080`) dengan akses Docker socket (*Docker-out-of-Docker*) |

## Stage Wajib (4 Stages)

| Stage | Perintah Inti | Kriteria Keberhasilan |
|---|---|---|
| 1. `Checkout SCM` | `checkout scm` | Kode terbaru ditarik otomatis saat push ke branch target (`main`) |
| 2. `Syntax & Integrity Test` | `python3 -m py_compile backend/*.py backend/tests/*.py`, `python3 -m unittest discover -s backend/tests -v`, `docker compose config --quiet` | Pipeline langsung berhenti (fail-fast) jika terdapat error sintaksis, unit test gagal, atau konfigurasi Compose tidak valid |
| 3. `Build & Scale Deploy` | `docker compose up -d --build --scale backend=2 --remove-orphans` | Minimal 2 replika backend berstatus `healthy`; Named Volume `room-reservation-data` tetap dipertahankan (tanpa `down -v`) |
| 4. `Health Check Verification` | `curl -fsS http://host.docker.internal:${APP_PORT}/api/health` | Endpoint `/api/health` & `/api/rooms` merespons HTTP 200 via Nginx dan header `X-Handled-By` menampilkan distribusi antar replika |

## Panduan Setup Lokal (End-to-End)

### 1. Jalankan Kontainer Jenkins

```bash
docker compose -f jenkins/docker-compose.jenkins.yml up -d --build
```

- Buka UI Jenkins di `http://localhost:8090`.
- Ambil *initial admin password*:
  ```bash
  docker exec uas-jenkins cat /var/jenkins_home/secrets/initialAdminPassword
  ```
- Seluruh plugin wajib sudah terpasang otomatis saat build, sehingga bisa langsung lanjut membuat user admin.

### 2. Buat Credential GitHub PAT di Jenkins

1. Di GitHub: **Settings → Developer settings → Personal access tokens → Tokens (classic)** → *Generate new token* dengan scope `repo` (dan `admin:repo_hook` bila diperlukan).
2. Di Jenkins: **Manage Jenkins → Credentials → System → Global credentials (unrestricted) → Add Credentials**:
   - **Kind**: `Username with password`
   - **Username**: `cird-v` (username GitHub)
   - **Password**: tempel token PAT GitHub (`ghp_...`)
   - **ID**: `github-pat`
   - **Description**: `GitHub PAT - uas-reservasi-ruang`

### 3. Buat Pipeline Job di Jenkins

1. Klik **New Item** → nama: `uas-reservasi-ruang` → pilih **Pipeline** → **OK**.
2. Pada bagian **Triggers**: centang **GitHub hook trigger for GITScm polling**.
3. Pada bagian **Pipeline**:
   - **Definition**: `Pipeline script from SCM`
   - **SCM**: `Git`
   - **Repository URL**: `https://github.com/flakesss/uas-reservasi-ruang.git`
   - **Credentials**: pilih `github-pat`
   - **Branches to build**: `*/main`
   - **Script Path**: `Jenkinsfile`
4. Klik **Save**, lalu jalankan **Build Now** satu kali agar Jenkins mendaftarkan parameter & trigger `githubPush()`.

### 4. Ekspos Jenkins Lokal & Pasang GitHub Webhook

Agar GitHub dapat mengirim event `push` ke Jenkins di `localhost:8090`, jalankan salah satu tunnel berikut:

- **Opsi A — Cloudflare Tunnel (direkomendasikan, tanpa login):**
  ```bash
  cloudflared tunnel --url http://localhost:8090
  ```
  Salin URL publik yang muncul, misal `https://xxxx-yyyy.trycloudflare.com`.

- **Opsi B — ngrok:**
  ```bash
  ngrok http 8090
  ```
  Salin URL publik HTTPS yang muncul, misal `https://xxxx.ngrok-free.app`.

Kemudian pasang Webhook di repositori GitHub (**Settings → Webhooks → Add webhook**, memerlukan akses owner/admin repo `flakesss/uas-reservasi-ruang`):
- **Payload URL**: `https://<url-publik>/github-webhook/` *(wajib diakhiri garis miring `/`)*
- **Content type**: `application/json`
- **Which events**: *Just the push event*
- **Active**: dicentang → **Add webhook**

Pastikan ikon centang hijau (HTTP `200`) muncul pada tab **Recent Deliveries** di GitHub Webhook.

## Catatan Teknis

- Dari dalam kontainer Jenkins, `localhost` adalah kontainer Jenkins sendiri → `Jenkinsfile` mendeteksi `/.dockerenv` secara otomatis dan menggunakan `host.docker.internal` pada Stage 4 (serta `localhost` bila Jenkins berjalan langsung di host).
- Jenkins dijalankan di port `8090` sehingga port aplikasi default `8080` bebas dipakai; apabila port `8080` sudah terpakai (misalnya di laptop lain), ubah parameter `APP_PORT` ke `8088` saat build atau di `environment`.
- Jangan gunakan `docker compose down -v` karena akan menghapus Named Volume `room-reservation-data`.

## Checklist

- [x] `Jenkinsfile` deklaratif 4 stage (`Checkout SCM`, `Syntax & Integrity Test`, `Build & Scale Deploy`, `Health Check Verification`)
- [x] Setup Jenkins Docker lokal (`jenkins/Dockerfile`, `jenkins/plugins.txt`, `jenkins/docker-compose.jenkins.yml`)
- [x] Dokumentasi bagian **CI/CD Jenkins** di [`README.md`](../README.md)
- [ ] Credential PAT GitHub ditambahkan di UI Jenkins
- [ ] GitHub Webhook aktif & diuji dengan `git push` (screenshot *"Started by GitHub push"* disimpan di folder `jenkins/`)
