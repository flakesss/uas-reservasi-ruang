FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=5000 DB_PATH=/data/reservations.db

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY tests/ tests/

EXPOSE 5000

# keep-alive dibuat lebih lama daripada idle keepalive Nginx (60 dtk)
# supaya Nginx tidak memakai koneksi yang sudah ditutup backend (502).
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT} --workers 2 --threads 4 --keep-alive 75 'app:create_app()'"]
