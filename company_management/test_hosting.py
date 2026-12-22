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

    @patch.dict(os.environ, APP_ENV="development", SMTP_HOST="", APP_URL="http://localhost:5173")
    def test_login(self):
        import sqlite3
        from contextlib import contextmanager
        from collections import deque
        from . import auth, db, migrate
        from fastapi import HTTPException
        conn=sqlite3.connect(":memory:",check_same_thread=False)
        self.addCleanup(conn.close)
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        for statement in [*migrate.plan(),*migrate.additions()]:
            conn.execute(statement.replace(" ON UPDATE CURRENT_TIMESTAMP","")
                         .replace("ADD COLUMN IF NOT EXISTS","ADD COLUMN"))

        @contextmanager
        def database():
            try:
                with conn:
                    yield db.Store(conn,None,True)
            except sqlite3.IntegrityError:
                raise HTTPException(409,"Duplicate")

        client=TestClient(create_app())
        def post(path,data,status):
            result=client.post("/api/auth/"+path,json=data)
            self.assertEqual(result.status_code,status,path)
            return result

        with patch.object(auth,"database",database), patch.object(auth,"attempts",deque()), \
                patch.object(auth.mail,"deliver") as deliver:
            password="Unique test password"
            login={"email":"owner@example.com","password":password,"remember_me":True}
            reg=dict(full_name="Owner",company_name="Demo",confirm_password=password,
                     email=login["email"],password=password)
            with patch.object(auth.mail,"config") as smtp:
                created=post("register",reg,201)
                self.assertFalse(created.json()["verification_required"])
                smtp.assert_not_called()
                deliver.assert_not_called()
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM email_verification_tokens").fetchone()[0],0)
                result=post("login",login,200)
            post("register",reg,409)
            post("login",{**login,"password":"incorrect"},401)
            self.assertIn("HttpOnly",result.headers["set-cookie"])
            self.assertEqual(result.json()["expires_in"],604800)
            self.assertEqual(client.get("/api/auth/session").status_code,200)
            post("logout",{},204)
            self.assertEqual(client.get("/api/auth/session").status_code,401)
            post("login",login,200)
            post("forgot-password",{"email":login["email"]},202)
            raw=deliver.call_args.args[1]
            new="Replacement password"
            data={"token":raw,"password":new,"confirm_password":new}
            post("reset-password",data,204)
            post("reset-password",data,400)
            self.assertEqual(client.get("/api/auth/session").status_code,401)
            auth.attempts.clear()
            login["password"]=new
            post("login",login,200)
            post("change-password",dict(current_password=new,password=password,
                                         confirm_password=password),204)
            self.assertEqual(client.get("/api/auth/session").status_code,401)
            login["password"]=password
            post("login",login,200)
            post("logout-all",{},204)
            actions={r[0] for r in conn.execute("SELECT action FROM audit_logs")}
            self.assertTrue({"register","login","logout","logout-all","password-reset",
                             "password-changed"} <= actions)
            self.assertEqual(client.get("/api/auth/session").status_code,401)
            with patch.object(auth,"TTL",0):
                post("login",dict(login,remember_me=False),200)
                self.assertEqual(client.get("/api/auth/session").status_code,401)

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
