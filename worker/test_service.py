import unittest
from fastapi.testclient import TestClient
from service import app


class ContractTests(unittest.TestCase):
    def test_session_controls(self):
        with TestClient(app) as client:
            state = client.post("/simulations", json={"seed": 11}).json()
            url = "/simulations/" + state["id"]
            for command in ("start", "pause", "incident", "reset"):
                response = client.post(url + "/control", json={"command": command})
                self.assertEqual(response.status_code, 200)
            self.assertEqual(client.get(url).json(), state)
            self.assertEqual(
                client.post(
                    url + "/control", json={"command": "speed", "speed": 0}
                ).status_code,
                422,
            )
            self.assertEqual(client.delete(url).status_code, 200)
            self.assertEqual(client.get(url).status_code, 404)
