import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from .main import create_app


class Hosting(unittest.TestCase):
    def test_hosted(self):
        origin = "https://example.vercel.app"
        for mode in ("production", "development"):
            with patch.dict(os.environ, APP_ENV=mode, RENDER="true", CORS_ORIGINS=origin):
                client = TestClient(create_app(), client=("127.0.0.1", 5000))
                result = client.get("/health", headers={"Origin": origin})
                self.assertEqual(result.json(), {"status":"ok"})
                self.assertEqual(result.headers["access-control-allow-origin"], origin)
                other = client.get("/health", headers={"Origin":"https://other.example"})
                self.assertNotIn("access-control-allow-origin", other.headers)
                for path in ("/docs", "/openapi.json", "/api/resources", "/api/dashboard"):
                    self.assertEqual(client.get(path).status_code, 404)
                self.assertEqual(client.post("/api/invitations/id/mock-accept").status_code, 404)

    @patch.dict(os.environ, APP_ENV="production", CORS_ORIGINS="*")
    def test_wildcard(self):
        with self.assertRaises(RuntimeError):
            create_app()

    @patch.dict(os.environ, APP_ENV="development")
    def test_remote_client(self):
        client = TestClient(create_app(), client=("192.0.2.1", 5000))
        self.assertEqual(client.get("/api/dashboard").status_code, 403)
