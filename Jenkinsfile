pipeline {
    agent any

    options {
        skipDefaultCheckout(true)
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timeout(time: 10, unit: 'MINUTES')
    }

    triggers {
        githubPush()
    }

    parameters {
        string(
            name: 'APP_PORT',
            defaultValue: '8080',
            description: 'Port publik Nginx (ganti ke 8088 jika port 8080 sudah terpakai)'
        )
        string(
            name: 'BACKEND_REPLICAS',
            defaultValue: '2',
            description: 'Jumlah replika backend minimal untuk horizontal scaling'
        )
    }

    environment {
        APP_PORT = "${params.APP_PORT ?: '8080'}"
        BACKEND_REPLICAS = "${params.BACKEND_REPLICAS ?: '2'}"
        COMPOSE_PROJECT_NAME = 'reservasi-ruang'
        PYTHONDONTWRITEBYTECODE = '1'
    }

    stages {
        stage('Checkout SCM') {
            steps {
                checkout scm
                sh '''
                    set -eu
                    echo "=== Stage 1: Checkout SCM ==="
                    git status -sb
                    git log -1 --oneline --decorate
                '''
            }
        }

        stage('Syntax & Integrity Test') {
            steps {
                sh '''
                    set -eu
                    echo "=== Stage 2: Validasi Sintaksis Python ==="
                    python3 -m py_compile backend/*.py backend/tests/*.py
                    echo "[OK] Sintaksis kode Python valid."

                    echo "=== Stage 2: Unit Test Backend ==="
                    if python3 -c "import flask" 2>/dev/null; then
                        python3 -m unittest discover -s backend/tests -v
                    else
                        echo "[INFO] Flask belum terpasang di agent; menjalankan unit test via kontainer Docker..."
                        docker build -q -t reservasi-backend-test ./backend
                        docker run --rm reservasi-backend-test python3 -m unittest discover -s tests -v
                    fi
                    echo "[OK] Seluruh unit test backend lulus."

                    echo "=== Stage 2: Validasi Konfigurasi Docker Compose ==="
                    docker compose config --quiet
                    echo "[OK] Konfigurasi docker-compose.yml valid."
                '''
            }
        }

        stage('Build & Scale Deploy') {
            steps {
                sh '''
                    set -eu
                    echo "=== Stage 3: Build & Scale Deploy (backend=${BACKEND_REPLICAS}, port=${APP_PORT}) ==="
                    # Tidak menggunakan docker compose down -v agar Named Volume room-reservation-data tetap utuh
                    APP_PORT="${APP_PORT}" docker compose up -d --build --scale backend="${BACKEND_REPLICAS}" --remove-orphans

                    echo "=== Menunggu ${BACKEND_REPLICAS} replika backend healthy ==="
                    i=1
                    while [ "$i" -le 30 ]; do
                        healthy=$(docker compose ps backend --format '{{.Health}}' | grep -c '^healthy$' || true)
                        if [ "$healthy" -ge "${BACKEND_REPLICAS}" ]; then
                            echo "[OK] ${healthy}/${BACKEND_REPLICAS} replika backend berstatus healthy."
                            break
                        fi
                        echo "Menunggu backend healthy (${healthy}/${BACKEND_REPLICAS})... [${i}/30]"
                        sleep 2
                        i=$((i + 1))
                    done

                    docker compose ps
                    healthy=$(docker compose ps backend --format '{{.Health}}' | grep -c '^healthy$' || true)
                    if [ "$healthy" -lt "${BACKEND_REPLICAS}" ]; then
                        echo "[ERROR] Hanya ${healthy}/${BACKEND_REPLICAS} replika backend yang healthy."
                        docker compose logs --tail=50
                        exit 1
                    fi
                '''
            }
        }

        stage('Health Check Verification') {
            steps {
                sh '''
                    set -eu
                    echo "=== Stage 4: Health Check Verification ==="
                    if [ -n "${HEALTH_HOST:-}" ]; then
                        TARGET_HOST="${HEALTH_HOST}"
                    elif [ -f /.dockerenv ]; then
                        # Di dalam kontainer Jenkins, localhost mengarah ke kontainer Jenkins sendiri
                        TARGET_HOST="host.docker.internal"
                    else
                        TARGET_HOST="localhost"
                    fi

                    BASE_URL="http://${TARGET_HOST}:${APP_PORT}"
                    HEALTH_URL="${BASE_URL}/api/health"
                    echo "Target endpoint: ${HEALTH_URL}"

                    # Beri jeda singkat agar resolver DNS Nginx (valid=5s) mendaftarkan seluruh replika baru
                    sleep 6

                    i=1
                    ok=0
                    while [ "$i" -le 15 ]; do
                        if body=$(curl -fsS "${HEALTH_URL}" 2>/dev/null); then
                            echo "[OK] Health check sukses: ${body}"
                            ok=1
                            break
                        fi
                        echo "Menunggu endpoint ${HEALTH_URL} siap... [${i}/15]"
                        sleep 2
                        i=$((i + 1))
                    done

                    if [ "$ok" -ne 1 ]; then
                        echo "[ERROR] Health check gagal pada ${HEALTH_URL}"
                        curl -v "${HEALTH_URL}" || true
                        exit 1
                    fi

                    echo "=== Verifikasi Endpoint /api/rooms ==="
                    curl -fsS "${BASE_URL}/api/rooms" > /dev/null
                    echo "[OK] Endpoint /api/rooms merespons HTTP 200."

                    echo "=== Verifikasi Distribusi Round Robin (X-Handled-By) ==="
                    for n in 1 2 3 4; do
                        handled=$(curl -fsS -D - -o /dev/null "${HEALTH_URL}" | tr -d '\r' | awk -F': ' 'tolower($1)=="x-handled-by"{print $2}')
                        echo "Request ${n} -> X-Handled-By: ${handled}"
                    done
                '''
            }
        }
    }

    post {
        success {
            echo "CI/CD Pipeline SUKSES: Reservasi Ruang Rapat & Studio aktif di port ${env.APP_PORT} dengan ${env.BACKEND_REPLICAS} replika backend."
        }
        failure {
            echo "CI/CD Pipeline GAGAL: Periksa log stage yang error di atas."
            sh 'docker compose ps || true; docker compose logs --tail=30 || true'
        }
    }
}
