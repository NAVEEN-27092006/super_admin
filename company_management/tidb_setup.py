"""Test TiDB connectivity or initialize only super_admin_dev."""
import argparse
import os
import ssl
import pymysql
from fastapi import HTTPException
from . import db

TABLES = {"companies", "company_settings", "employees", "groups", "employee_groups",
          "invitations", "invitation_groups", "group_permissions",
          "employee_permission_restrictions"}


def statements(filename):
    for part in (db.ROOT / filename).read_text(encoding="utf-8").split(";"):
        sql = part.strip()
        if not sql or sql == "USE super_admin_dev":
            continue
        if sql == "CREATE DATABASE IF NOT EXISTS super_admin_dev":
            continue
        if not sql.startswith(("CREATE TABLE IF NOT EXISTS ", "CREATE INDEX IF NOT EXISTS ",
                               "INSERT IGNORE INTO companies(", "INSERT IGNORE INTO company_settings(")):
            raise RuntimeError("Unexpected initialization statement")
        yield sql


def check(initialize=False):
    target = db.database_name()
    if initialize and (db.production() or os.getenv("APP_ENV") != "development"):
        raise RuntimeError("Initialization requires development mode")
    with db.connect(bootstrap=initialize) as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 AS probe")
        if cur.fetchone()["probe"] != 1:
            raise RuntimeError("Connection probe failed")
        print("Verified TLS connection and query succeeded.")
        if initialize:
            try:
                conn.select_db("super_admin_dev")
            except pymysql.MySQLError as exc:
                if exc.args[0] != 1049:
                    raise
                cur.execute("CREATE DATABASE IF NOT EXISTS super_admin_dev")
                conn.select_db("super_admin_dev")
        cur.execute("SELECT DATABASE() AS db_name")
        if cur.fetchone()["db_name"] != target:
            raise RuntimeError("Unexpected database")
        if initialize:
            for sql in statements("schema.sql"):
                cur.execute(sql)
            for sql in statements("seed.sql"):
                cur.execute(sql)
        cur.execute("SHOW TABLES")
        found = {next(iter(row.values())) for row in cur.fetchall()}
        missing = TABLES - found
        if missing:
            raise RuntimeError(f"{len(missing)} management tables missing. Check migrations.")
        if db.production():
            print("Production management tables found. No seed data accessed.")
            return
        cur.execute("SELECT 1 FROM companies c JOIN company_settings s "
                    "ON c.company_id=s.company_id WHERE c.company_id=%s", ("demo",))
        if not cur.fetchone():
            raise RuntimeError("Demo owner context missing. Run with --init.")
        if initialize:
            conn.commit()
        print("super_admin_dev has all nine tables and demo settings.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init", action="store_true", help="Create missing schema and demo records")
    args = parser.parse_args()
    try:
        check(args.init)
    except HTTPException as exc:
        raise SystemExit(exc.detail) from None
    except pymysql.MySQLError as exc:
        code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else "unknown"
        raise SystemExit(f"TiDB error {code}. Check endpoint, TLS, credentials and database privileges.") from None
    except (OSError, ValueError, RuntimeError, ssl.SSLError) as exc:
        raise SystemExit(str(exc) if isinstance(exc, RuntimeError) else
                         "Check port, network access and CA certificate.") from None
