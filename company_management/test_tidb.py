import hashlib
import os
import ssl
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from . import db, tidb_setup


class TiDBTests(unittest.TestCase):
    @patch.dict(os.environ, DB_USER="test", DB_PASSWORD="test",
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
