import unittest
from fastapi.testclient import TestClient
from app.main import app, DELIVERIES


class DeliveryServiceTests(unittest.TestCase):
    def setUp(self):
        DELIVERIES.clear()
        self.client = TestClient(app)

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_create_coconut_delivery(self):
        response = self.client.post(
            "/deliveries",
            json={"item": "coconut", "destination": "low-earth-orbit"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["item_name"], "Кокос")

    def test_unknown_item_is_rejected(self):
        response = self.client.post(
            "/deliveries",
            json={"item": "spaceship", "destination": "Mars"},
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
