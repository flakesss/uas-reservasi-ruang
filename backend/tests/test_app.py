import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402

BOOKING = {
    "room_id": 1, "booker_name": "Fakhri", "date": "2026-12-24",
    "start_time": "09:00", "end_time": "10:00", "purpose": "Rapat",
}


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        self.app = create_app(self.db)
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, **override):
        return self.client.post("/reservations", json={**BOOKING, **override})

    def put(self, reservation_id, **body):
        return self.client.put(f"/reservations/{reservation_id}", json=body)

    def test_health_dan_container_id(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json["container_id"], res.headers["X-Container-Id"])

    def test_seed_empat_ruang(self):
        create_app(self.db)  # replika kedua tidak menggandakan data
        self.assertEqual([r["id"] for r in self.client.get("/rooms").json["data"]], [1, 2, 3, 4])

    def test_crud(self):
        res = self.post()
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json["data"]["status"], "Pending")
        self.assertEqual(res.json["data"]["room_name"], "Ruang Rapat A")
        rid = res.json["data"]["id"]
        self.assertEqual(self.client.get(f"/reservations/{rid}").status_code, 200)
        self.assertEqual(self.put(rid, purpose="Podcast").json["data"]["purpose"], "Podcast")
        self.assertEqual(self.client.delete(f"/reservations/{rid}").status_code, 200)
        self.assertEqual(self.client.get(f"/reservations/{rid}").status_code, 404)
        self.assertEqual(self.client.delete(f"/reservations/{rid}").status_code, 404)

    def test_validasi(self):
        for override in (
            {"booker_name": "  "}, {"purpose": None}, {"date": "2026-02-30"}, {"date": 5},
            {"start_time": "9:00"}, {"start_time": "10:00"}, {"end_time": "24:00"},
            {"room_id": "1"}, {"room_id": True}, {"status": "Confirmed"},
        ):
            with self.subTest(override):
                self.assertEqual(self.post(**override).status_code, 400)
        self.assertEqual(self.post(room_id=99).status_code, 404)
        res = self.client.post("/reservations", data="bukan json", content_type="application/json")
        self.assertEqual(res.status_code, 400)

    def test_bentrok(self):
        self.post()
        self.assertEqual(self.post().status_code, 409)
        self.assertEqual(self.post(start_time="09:30", end_time="10:30").status_code, 409)
        self.assertEqual(self.post(start_time="08:00", end_time="11:00").status_code, 409)
        self.assertEqual(self.post(start_time="10:00", end_time="11:00").status_code, 201)
        self.assertEqual(self.post(room_id=2).status_code, 201)
        self.assertEqual(self.post(date="2026-12-25").status_code, 201)

    def test_bentrok_saat_edit(self):
        first = self.post().json["data"]["id"]
        second = self.post(start_time="10:00", end_time="11:00").json["data"]["id"]
        self.assertEqual(self.put(second, start_time="09:30").status_code, 409)
        self.assertEqual(self.put(first, start_time="08:30").status_code, 200)  # diri sendiri

    def test_alur_status(self):
        rid = self.post().json["data"]["id"]
        self.assertEqual(self.put(rid, status="Selesai").status_code, 400)
        self.assertEqual(self.put(rid, status="Ngawur").status_code, 400)
        self.assertEqual(self.put(rid, status="Confirmed").status_code, 200)
        self.assertEqual(self.put(rid, status="Selesai").status_code, 200)
        self.assertEqual(self.put(rid, status="Dibatalkan").status_code, 400)
        self.assertEqual(self.put(999, status="Confirmed").status_code, 404)

    def test_batal_membebaskan_jadwal(self):
        rid = self.post().json["data"]["id"]
        self.assertEqual(self.put(rid, status="Dibatalkan").status_code, 200)
        self.assertEqual(self.post().status_code, 201)

    def test_request_bersamaan_hanya_satu_lolos(self):
        def attempt(_):
            return self.app.test_client().post("/reservations", json=BOOKING).status_code

        with ThreadPoolExecutor(max_workers=20) as pool:
            codes = list(pool.map(attempt, range(20)))
        self.assertEqual(codes.count(201), 1)
        self.assertEqual(codes.count(409), 19)


if __name__ == "__main__":
    unittest.main()
