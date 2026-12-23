"""REST API Reservasi Ruang Rapat & Studio."""
import os
import re
import socket
import sqlite3
import time
from contextlib import contextmanager
from datetime import date

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

CONTAINER_ID = socket.gethostname()

# (id, name, type, capacity, location, facilities)
ROOMS = [
    (1, "Ruang Rapat A", "rapat", 10, "Gedung A Lt. 2", "Proyektor, Whiteboard, AC"),
    (2, "Ruang Rapat B", "rapat", 20, "Gedung A Lt. 3", "TV 65 inci, Video conference, AC"),
    (3, "Studio Rekaman", "studio", 5, "Gedung C Lt. 1", "Kedap suara, Mixer audio, Mikrofon kondenser"),
    (4, "Studio Podcast", "studio", 4, "Gedung C Lt. 1", "4 Mikrofon, Kamera, Lampu studio"),
]

# Alur status: Pending -> Confirmed -> Selesai, dan bisa Dibatalkan sebelum selesai
TRANSITIONS = {
    "Pending": {"Confirmed", "Dibatalkan"},
    "Confirmed": {"Selesai", "Dibatalkan"},
    "Selesai": set(),
    "Dibatalkan": set(),
}

FIELDS = ("room_id", "booker_name", "booker_nim", "date", "start_time", "end_time", "purpose")

SELECT_RESERVATION = """
    SELECT r.*, m.name AS room_name
    FROM reservations r JOIN rooms m ON m.id = r.room_id
"""


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


# ---------------------------------------------------------------- database

@contextmanager
def connect(db_path):
    # isolation_level=None: transaksi diatur sendiri. timeout: tunggu jika DB sedang dikunci.
    conn = sqlite3.connect(db_path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def write_transaction(conn):
    """BEGIN IMMEDIATE mengambil kunci tulis sejak awal, sehingga "cek bentrok lalu
    simpan" tidak bisa disela replika lain."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def add_missing_columns(conn, table, columns):
    # Volume lama (misalnya bekas mock backend) belum punya semua kolom.
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    for column in columns:
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")


def init_db(db_path):
    with connect(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL")  # pembaca tidak terhalang penulis
        with write_transaction(conn):
            conn.execute("""
                CREATE TABLE IF NOT EXISTS rooms (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    type TEXT NOT NULL,
                    capacity INTEGER NOT NULL,
                    location TEXT NOT NULL DEFAULT '',
                    facilities TEXT NOT NULL DEFAULT ''
                )""")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS reservations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    room_id INTEGER NOT NULL REFERENCES rooms(id),
                    booker_name TEXT NOT NULL,
                    booker_nim TEXT NOT NULL DEFAULT '',
                    date TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Pending'
                )""")
            add_missing_columns(conn, "rooms", ("location", "facilities"))
            add_missing_columns(conn, "reservations", ("booker_nim",))
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jadwal ON reservations (room_id, date)")
            conn.executemany(
                """INSERT INTO rooms (id, name, type, capacity, location, facilities)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET name=excluded.name, type=excluded.type,
                       capacity=excluded.capacity, location=excluded.location,
                       facilities=excluded.facilities""",
                ROOMS,
            )


def init_db_with_retry(db_path, attempts=10):
    # Beberapa replika bisa menyala bersamaan dan berebut kunci database.
    for attempt in range(1, attempts + 1):
        try:
            return init_db(db_path)
        except sqlite3.OperationalError:
            if attempt == attempts:
                raise
            time.sleep(0.5)


def get_reservation(conn, reservation_id):
    row = conn.execute(SELECT_RESERVATION + " WHERE r.id = ?", (reservation_id,)).fetchone()
    if row is None:
        raise ApiError(404, "reservasi tidak ditemukan")
    return dict(row)


def check_room(conn, room_id):
    if conn.execute("SELECT 1 FROM rooms WHERE id = ?", (room_id,)).fetchone() is None:
        raise ApiError(404, "ruang tidak ditemukan")


def check_conflict(conn, data, exclude_id=0):
    clash = conn.execute(
        """SELECT start_time, end_time FROM reservations
           WHERE room_id = ? AND date = ? AND status != 'Dibatalkan' AND id != ?
             AND start_time < ? AND end_time > ?""",
        (data["room_id"], data["date"], exclude_id, data["end_time"], data["start_time"]),
    ).fetchone()
    if clash:
        raise ApiError(409, f"jadwal bentrok: ruang sudah dipesan pukul "
                            f"{clash['start_time']}-{clash['end_time']}")


# ---------------------------------------------------------------- validasi

def read_body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "body harus berupa JSON object")
    return body


def validate(data):
    """Validasi dan rapikan data reservasi lengkap."""
    missing = [f for f in FIELDS if f != "booker_nim" and data.get(f) in (None, "")]
    if missing:
        raise ApiError(400, "field wajib belum diisi: " + ", ".join(missing))

    room_id = data["room_id"]
    # bool adalah turunan int di Python, jadi ditolak secara khusus
    if not isinstance(room_id, int) or isinstance(room_id, bool) or not 0 < room_id < 10**9:
        raise ApiError(400, "room_id harus berupa angka bulat positif")

    clean = {"room_id": room_id}
    for field, limit in (("booker_name", 100), ("booker_nim", 30), ("purpose", 200)):
        value = data.get(field) or ""
        if not isinstance(value, str) or len(value.strip()) > limit:
            raise ApiError(400, f"{field} harus berupa teks maksimal {limit} karakter")
        clean[field] = value.strip()
        if field != "booker_nim" and not clean[field]:
            raise ApiError(400, f"{field} tidak boleh kosong")

    day = data["date"]
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
            raise ValueError
        date.fromisoformat(day)
    except (ValueError, TypeError):
        raise ApiError(400, "date harus tanggal valid berformat YYYY-MM-DD")
    clean["date"] = day

    # Wajib dua digit (09:00) agar perbandingan teks sama dengan perbandingan waktu
    for field in ("start_time", "end_time"):
        value = data[field]
        if not isinstance(value, str) or not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", value):
            raise ApiError(400, f"{field} harus berformat HH:MM (00:00-23:59)")
        clean[field] = value
    if clean["start_time"] >= clean["end_time"]:
        raise ApiError(400, "start_time harus lebih awal dari end_time")
    return clean


# ---------------------------------------------------------------- aplikasi

def create_app(db_path=None):
    db_path = db_path or os.environ.get("DB_PATH", "/data/reservations.db")
    init_db_with_retry(db_path)
    app = Flask(__name__)

    def reply(code=200, **payload):
        return jsonify(container_id=CONTAINER_ID, **payload), code

    @app.after_request
    def add_container_header(response):
        response.headers["X-Container-Id"] = CONTAINER_ID
        return response

    @app.errorhandler(ApiError)
    def handle_api_error(error):
        return reply(error.status, error=error.message)

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        return reply(error.code, error=error.description)

    @app.get("/health")
    def health():
        return reply(status="ok")

    @app.get("/rooms")
    def list_rooms():
        with connect(db_path) as conn:
            rows = conn.execute("SELECT * FROM rooms ORDER BY id").fetchall()
        return reply(data=[dict(r) for r in rows])

    @app.get("/reservations")
    def list_reservations():
        clauses, params = [], []
        for arg, column in (("room_id", "r.room_id"), ("date", "r.date")):
            if request.args.get(arg):
                clauses.append(f"{column} = ?")
                params.append(request.args[arg])
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with connect(db_path) as conn:
            rows = conn.execute(
                SELECT_RESERVATION + where + " ORDER BY r.date, r.start_time", params
            ).fetchall()
        return reply(data=[dict(r) for r in rows])

    @app.get("/reservations/<int:reservation_id>")
    def detail_reservation(reservation_id):
        with connect(db_path) as conn:
            return reply(data=get_reservation(conn, reservation_id))

    @app.post("/reservations")
    def create_reservation():
        body = read_body()
        if body.get("status", "Pending") != "Pending":
            raise ApiError(400, "reservasi baru selalu berstatus Pending")
        data = validate(body)
        with connect(db_path) as conn:
            with write_transaction(conn):
                check_room(conn, data["room_id"])
                check_conflict(conn, data)
                new_id = conn.execute(
                    f"INSERT INTO reservations ({', '.join(FIELDS)}) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [data[f] for f in FIELDS],
                ).lastrowid
            created = get_reservation(conn, new_id)
        return reply(201, data=created, message="reservasi berhasil dibuat")

    @app.route("/reservations/<int:reservation_id>", methods=["PUT", "PATCH"])
    def update_reservation(reservation_id):
        body = read_body()
        changes = {f: body[f] for f in FIELDS if f in body}
        if not changes and "status" not in body:
            raise ApiError(400, "tidak ada field yang bisa diubah")
        with connect(db_path) as conn:
            with write_transaction(conn):
                current = get_reservation(conn, reservation_id)
                status = current["status"]
                new_status = body.get("status", status)
                if not isinstance(new_status, str) or new_status not in TRANSITIONS:
                    raise ApiError(400, "status harus salah satu dari: " + ", ".join(TRANSITIONS))
                if not TRANSITIONS.get(status):
                    raise ApiError(400, f"reservasi berstatus {status} tidak bisa diubah")
                if new_status != status and new_status not in TRANSITIONS[status]:
                    raise ApiError(400, f"status tidak bisa berubah dari {status} ke {new_status}")

                data = {f: current[f] for f in FIELDS}
                if changes:
                    data = validate({**data, **changes})
                    check_room(conn, data["room_id"])
                if new_status != "Dibatalkan":
                    check_conflict(conn, data, exclude_id=reservation_id)
                assignments = ", ".join(f"{f} = ?" for f in FIELDS)
                conn.execute(
                    f"UPDATE reservations SET {assignments}, status = ? WHERE id = ?",
                    [data[f] for f in FIELDS] + [new_status, reservation_id],
                )
            updated = get_reservation(conn, reservation_id)
        return reply(data=updated, message="reservasi berhasil diperbarui")

    @app.delete("/reservations/<int:reservation_id>")
    def delete_reservation(reservation_id):
        with connect(db_path) as conn:
            deleted = conn.execute("DELETE FROM reservations WHERE id = ?", (reservation_id,)).rowcount
        if not deleted:
            raise ApiError(404, "reservasi tidak ditemukan")
        return reply(message="reservasi dihapus")

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
