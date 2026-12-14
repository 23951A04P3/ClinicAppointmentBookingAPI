import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from fastapi.testclient import TestClient
import main


class Clinic(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        original = main.DB
        self.addCleanup(setattr, main, "DB", original)
        main.DB = Path(temp.name) / "test.db"
        self.c = self.enterContext(TestClient(main.app))

    def test_crud(self):
        paths = []
        for table, data in [
            ("patients", dict(name="Test", phone="1234567890")),
            ("doctors", dict(name="Demo", specialty="Medicine")),
            ("slots", dict(doctor_id=4, starts_at=str(date.today()+timedelta(days=20))+"T11:00")),
            ("appointments", dict(patient_id=1, slot_id=1, status="booked"))
        ]:
            url = "/api/" + table
            response = self.c.post(url, json=data)
            self.assertEqual(response.status_code, 201, response.text)
            path = url + "/" + str(response.json()["id"])
            paths.append(path)
            self.assertIn(response.json(), self.c.get(url).json())
            self.assertEqual(response.json(), self.c.get(path).json())
            if table == "appointments":
                data["status"] = "completed"
            self.assertEqual(self.c.put(path, json=data).status_code, 200)
        self.assertEqual(self.c.delete(paths[0]).status_code, 409)
        for path in reversed(paths):
            self.assertEqual(self.c.delete(path).status_code, 204)
            self.assertEqual(self.c.get(path).status_code, 404)

    def test_booking(self):
        url = "/api/availability?doctor_id=1"
        slot = self.c.get(url).json()[0]
        def reserve(name):
            return self.c.post("/api/book", json=dict(name=name, phone="1234567890", slot_id=slot["id"]))
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(reserve, ["A", "B"]))
        self.assertEqual(sorted(r.status_code for r in results), [201, 409])
        self.assertEqual(len(self.c.get("/api/patients").json()), 1)
        self.assertNotIn(slot, self.c.get(url).json())
        data = dict(patient_id=1, slot_id=slot["id"], status="cancelled")
        self.assertEqual(self.c.put("/api/appointments/1", json=data).status_code, 200)
        self.assertIn(slot, self.c.get(url).json())
        self.assertEqual(reserve("C").status_code, 201)

    def test_docs_and_validation(self):
        for path in ["/", "/docs", "/openapi.json"]:
            self.assertEqual(self.c.get(path).status_code, 200)
        for time, code in [("2000-01-01T09:30", 409), ("2030-02-31T09:30", 422), ("2030-01-01T09:15", 422)]:
            response = self.c.post("/api/slots", json=dict(doctor_id=1, starts_at=time))
            self.assertEqual(response.status_code, code)
