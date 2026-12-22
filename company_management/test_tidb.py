import hashlib
import os
import ssl
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from . import db, tidb_setup, migrate


class TiDBTests(unittest.TestCase):
    def test_migration(self):
        import sqlite3
        sql = ";".join(migrate.plan()).replace(" ON UPDATE CURRENT_TIMESTAMP","")
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.executescript(sql)
        conn.execute("INSERT INTO companies(company_id,name) VALUES ('first','Preserved')")
        conn.executescript(sql)
        self.assertEqual(conn.execute("SELECT name FROM companies").fetchall(),[("Preserved",)])
        with patch.dict(os.environ, APP_ENV="development"):
            self.assertRaises(RuntimeError, migrate.apply, "super_admin_dev")

    @patch.dict(os.environ, APP_ENV="development", DB_USER="test", DB_PASSWORD="test",
                DB_HOST="example.invalid", DB_NAME="super_admin_dev",
                DB_SSL_VERIFY="true", DB_SSL_CA="certs/isrgrootx1.pem")
    @patch.object(db.pymysql, "connect")
    def test_config(self, driver):
        db.connect()
        options = driver.call_args.kwargs
        self.assertEqual(options["database"], "super_admin_dev")
        ctx = options["ssl"]
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertIn("96bcec06264976f37460779acf28c5a7cfe8a3c0aae11a8ffcee05c0bddf08c6",
                      {hashlib.sha256(c).hexdigest() for c in ctx.get_ca_certs(True)})
        with patch.dict(os.environ, DB_SSL_VERIFY="false"):
            self.assertRaises(HTTPException, db.connect)
        with patch.dict(os.environ, DB_PASSWORD="your_tidb_password"):
            self.assertRaises(HTTPException, db.connect)
        driver.assert_called_once()

    def test_schema(self):
        ddl = list(tidb_setup.statements("schema.sql"))
        self.assertEqual({s.split("`")[1] for s in ddl if s.startswith("CREATE TABLE")},
                         tidb_setup.TABLES)
        self.assertEqual(len(list(tidb_setup.statements("seed.sql"))), 2)

    @patch.dict(os.environ, APP_ENV="production", DB_USER="tenant.app",
                DB_NAME="isolated_prod", APPROVED_PRODUCTION_DB="isolated_prod")
    def test_production_boundary(self):
        self.assertEqual(db.database_name(), "isolated_prod")
        for values in ({"DB_USER":"tenant.root"}, {"DB_NAME":"other"},
                       {"DB_NAME":"super_admin_dev","APPROVED_PRODUCTION_DB":"super_admin_dev"},
                       {"APPROVED_PRODUCTION_DB":""}):
            with patch.dict(os.environ, values):
                self.assertRaises(HTTPException, db.database_name)
        self.assertRaises(RuntimeError, tidb_setup.check, True)
        self.assertRaises(HTTPException, db.connect, bootstrap=True)

    def test_store_rejects_tenant_override(self):
        store = db.Store(None, "demo")
        self.assertRaises(ValueError, store.rows, "employees", company_id="other")
        self.assertRaises(ValueError, store.update, "employees", "id", company_id="other")
