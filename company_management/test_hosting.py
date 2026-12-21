import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from .main import create_app


class Hosting(unittest.TestCase):
    @patch.dict(os.environ, APP_ENV="production", CORS_ORIGINS="https://example.vercel.app")
    def test_safe_errors_and_headers(self):
        client = TestClient(create_app())
        result = client.post("/api/auth/login", json={"password":"must-not-be-echoed"})
        self.assertEqual(result.status_code,422)
        self.assertNotIn("must-not-be-echoed",result.text)
        self.assertEqual(result.headers["cache-control"],"no-store")
        self.assertIn("strict-transport-security",result.headers)
        self.assertEqual(client.get("/api/ready").status_code,401)
        with patch.dict(os.environ,CORS_ORIGINS="https://example.vercel.app/path"):
            self.assertRaises(RuntimeError, create_app)

    @patch.dict(os.environ, APP_ENV="production", CORS_ORIGINS="https://example.vercel.app")
    def test_throttled_login(self):
        from . import auth
        from collections import deque
        import time
        with patch.object(auth, "attempts", deque([time.monotonic()]*10)):
            r=TestClient(create_app()).post("/api/auth/login",json={"username":"a","password":"b"})
            self.assertEqual(r.status_code,429)

    @patch.dict(os.environ, APP_ENV="production", CORS_ORIGINS="https://example.vercel.app")
    def test_login(self):
        from . import auth
        client = TestClient(create_app())
        salt = os.urandom(16)
        row = dict(username="admin", company_id=auth.company_id(), salt=salt,
                   password_hash=auth.derive("test-only", salt))
        with patch.object(auth, "account", return_value=row):
            data = {"username":"admin", "password":"wrong"}
            self.assertEqual(client.post("/api/auth/login", json=data).status_code,401)
            data["password"]="test-only"
            result = client.post("/api/auth/login", json=data)
            self.assertEqual(result.headers["cache-control"],"no-store")
            headers={"Authorization":"Bearer "+result.json()["token"]}
            self.assertEqual(client.get("/api/resources",headers=headers).status_code,200)
            self.assertEqual(client.post("/api/auth/logout",headers=headers).status_code,204)
            self.assertEqual(client.get("/api/resources",headers=headers).status_code,401)
            with patch.object(auth,"TTL",0):
                token=client.post("/api/auth/login",json=data).json()["token"]
                self.assertEqual(client.get("/api/resources",headers={"Authorization":"Bearer "+token}).status_code,401)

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
                for path in ("/docs", "/openapi.json"):
                    self.assertEqual(client.get(path).status_code, 404)
                for path in ("/api/resources", "/api/dashboard", "/api/groups", "/api/settings",
                             "/api/invitations", "/api/employees"):
                    self.assertEqual(client.get(path).status_code, 401)
                self.assertEqual(client.post("/api/invitations/id/mock-accept").status_code, 404)

    @patch.dict(os.environ, APP_ENV="production", CORS_ORIGINS="*")
    def test_wildcard(self):
        with self.assertRaises(RuntimeError):
            create_app()

    @patch.dict(os.environ, APP_ENV="development")
    def test_remote_client(self):
        client = TestClient(create_app(), client=("192.0.2.1", 5000))
        self.assertEqual(client.get("/api/dashboard").status_code, 401)
