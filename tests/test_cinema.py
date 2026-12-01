import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Thread

from werkzeug.serving import make_server

from app import create_app

SHOW = "/api/showings/puls-1730"
RESERVE = SHOW + "/reservations"


class CinemaTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.cloud = create_app({
            "TESTING": True,
            "DATABASE_URL": f"sqlite:///{self.directory / 'test.sqlite3'}",
            "CINEMA_CLOUD_URL": None,
        })
        self.client = self.cloud.test_client()

    def start_kiosk(self):
        server = make_server("127.0.0.1", 0, self.cloud, threaded=True)
        thread = Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return create_app({
            "TESTING": True,
            "CINEMA_CLOUD_URL": f"http://127.0.0.1:{server.server_port}",
            "REPERTOIRE_CACHE": self.directory / "cache.json",
        }), server

    def test_repertoire_and_health(self):
        self.assertIn(b'Miejsce A11', self.client.get("/").data)
        self.assertEqual(len(self.client.get("/api/repertoire").json["shows"]), 3)
        self.assertEqual(self.client.get("/health").json, {"status": "ok", "role": "cloud"})

    def test_multiple_seats_and_isolation_between_showings(self):
        response = self.client.post(RESERVE, json={"seats": ["A11", "A12", "A13"]})
        self.assertEqual(response.status_code, 201)
        self.assertRegex(response.json["code"], r"^[A-F0-9]{16}$")
        self.assertEqual(self.client.get(SHOW + "/seats").json["occupied"], ["A11", "A12", "A13"])
        self.assertEqual(self.client.get("/api/showings/orbita-1945/seats").json["occupied"], [])

    def test_conflict_rolls_back_whole_selection(self):
        self.assertEqual(self.client.post(RESERVE, json={"seats": ["B2"]}).status_code, 201)
        response = self.client.post(RESERVE, json={"seats": ["B1", "B2", "B3"]})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json["occupied"], ["B2"])
        self.assertEqual(self.client.get(SHOW + "/seats").json["occupied"], ["B2"])

    def test_invalid_inputs(self):
        for seats in ([], ["A15"], ["A11", "A11"], [["A11"]], "A11"):
            with self.subTest(seats=seats):
                self.assertEqual(self.client.post(RESERVE, json={"seats": seats}).status_code, 400)
        self.assertEqual(self.client.post(RESERVE, data="invalid").status_code, 400)
        self.assertEqual(self.client.get("/api/showings/unknown/seats").status_code, 404)
        self.assertEqual(self.client.get(SHOW + "/seats").json["occupied"], [])

    def test_concurrent_web_and_kiosk_reservations(self):
        kiosk, _ = self.start_kiosk()
        start = Barrier(2)

        def reserve(app):
            start.wait(timeout=5)
            return app.test_client().post(RESERVE, json={"seats": ["C5"]})

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(reserve, (kiosk, self.cloud)))
        self.assertEqual(sorted(response.status_code for response in responses), [201, 409])
        self.assertEqual(self.client.get(SHOW + "/seats").json["occupied"], ["C5"])

    def test_kiosk_preserves_repertoire_when_cloud_goes_offline(self):
        kiosk, server = self.start_kiosk()
        client = kiosk.test_client()
        online = client.get("/api/repertoire").json
        self.assertTrue(online["online"])
        self.assertEqual(client.get("/health").json, {"status": "ok", "role": "edge"})
        server.shutdown()
        server.server_close()
        with self.subTest("kiosk po ponownym uruchomieniu"):
            restarted = create_app(kiosk.config).test_client()
            self.assertEqual(restarted.get("/api/repertoire").json, {
                "shows": online["shows"], "online": False,
            })
            self.assertEqual(restarted.get(SHOW + "/seats").status_code, 503)
            self.assertEqual(restarted.post(RESERVE, json={"seats": ["F4"]}).status_code, 503)


if __name__ == "__main__":
    unittest.main()
