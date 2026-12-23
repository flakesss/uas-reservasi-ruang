"""Mock backend untuk menguji infrastruktur (Nginx, scaling, k6, volume) tanpa menunggu backend asli.

Mengikuti kontrak API di README: port 5000, SQLite di DB_PATH, header X-Container-Id,
field container_id, cek bentrok jadwal (409) dalam satu transaksi.
Hanya memakai standard library Python sehingga image cepat dibangun.
"""
import json
import os
import re
import socket
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB_PATH = os.environ.get("DB_PATH", "/data/reservations.db")
PORT = int(os.environ.get("PORT", "5000"))
CONTAINER_ID = socket.gethostname()

ROOMS = [
    {"id": 1, "name": "Ruang Rapat A", "type": "rapat", "capacity": 10,
     "location": "Gedung A Lt. 2", "facilities": "Proyektor, Whiteboard, AC"},
    {"id": 2, "name": "Ruang Rapat B", "type": "rapat", "capacity": 20,
     "location": "Gedung A Lt. 3", "facilities": "TV 65 inci, Video conference, AC"},
    {"id": 3, "name": "Studio Rekaman", "type": "studio", "capacity": 5,
     "location": "Gedung C Lt. 1", "facilities": "Kedap suara, Mixer audio, Mikrofon kondenser"},
    {"id": 4, "name": "Studio Podcast", "type": "studio", "capacity": 4,
     "location": "Gedung C Lt. 1", "facilities": "4 Mikrofon, Kamera, Lampu studio"},
]


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = connect()
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE IF NOT EXISTS rooms (id INTEGER PRIMARY KEY, name TEXT, type TEXT, capacity INTEGER)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS reservations (id INTEGER PRIMARY KEY AUTOINCREMENT, room_id INTEGER, "
        "booker_name TEXT, date TEXT, start_time TEXT, end_time TEXT, purpose TEXT, status TEXT DEFAULT 'Pending')"
    )
    conn.executemany("INSERT OR IGNORE INTO rooms VALUES (:id, :name, :type, :capacity)", ROOMS)
    conn.close()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def send_json(self, status, payload):
        payload["container_id"] = CONTAINER_ID
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Container-Id", CONTAINER_ID)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        conn = connect()
        if self.path == "/health":
            return self.send_json(200, {"status": "ok"})
        if self.path == "/rooms":
            return self.send_json(200, {"data": ROOMS})
        if self.path.startswith("/reservations"):
            rows = conn.execute("SELECT * FROM reservations ORDER BY date, start_time")
            return self.send_json(200, {"data": [dict(r) for r in rows]})
        self.send_json(404, {"error": "endpoint tidak ditemukan"})

    def do_POST(self):
        if self.path != "/reservations":
            return self.send_json(404, {"error": "endpoint tidak ditemukan"})
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            fields = [data[k] for k in ("room_id", "booker_name", "date", "start_time", "end_time")]
        except (ValueError, KeyError):
            return self.send_json(400, {"error": "field wajib: room_id, booker_name, date, start_time, end_time"})
        if data["start_time"] >= data["end_time"]:
            return self.send_json(400, {"error": "start_time harus lebih awal dari end_time"})

        conn = connect()
        conn.execute("BEGIN IMMEDIATE")  # cek bentrok + insert atomik antar-replika
        clash = conn.execute(
            "SELECT id FROM reservations WHERE room_id = ? AND date = ? AND start_time < ? AND end_time > ?",
            (data["room_id"], data["date"], data["end_time"], data["start_time"]),
        ).fetchone()
        if clash:
            conn.execute("ROLLBACK")
            return self.send_json(409, {"error": f"jadwal bentrok dengan reservasi #{clash['id']}"})
        cur = conn.execute(
            "INSERT INTO reservations (room_id, booker_name, date, start_time, end_time, purpose) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (*fields, data.get("purpose", "")),
        )
        conn.execute("COMMIT")
        self.send_json(201, {"data": {"id": cur.lastrowid, **data}})

    def do_DELETE(self):
        match = re.fullmatch(r"/reservations/(\d+)", self.path)
        if not match:
            return self.send_json(404, {"error": "endpoint tidak ditemukan"})
        deleted = connect().execute("DELETE FROM reservations WHERE id = ?", (int(match.group(1)),)).rowcount
        if not deleted:
            return self.send_json(404, {"error": "reservasi tidak ditemukan"})
        self.send_json(200, {"message": "reservasi dihapus"})


if __name__ == "__main__":
    init_db()
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
