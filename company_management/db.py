import os
import re
import ssl
from pathlib import Path
import pymysql
from dotenv import load_dotenv
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent
if not os.getenv("RENDER") and os.getenv("APP_ENV", "development") == "development":
    load_dotenv(ROOT / ".env", interpolate=False)


def tls_context():
    ca = os.getenv("DB_SSL_CA")
    if not ca or os.getenv("DB_SSL_VERIFY", "").lower() != "true":
        raise HTTPException(503, "A CA certificate and verified TLS are required")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_verify_locations(cafile=str(ROOT / ca))
    return tls


def production():
    return os.getenv("APP_ENV") == "production" or any(
        k in os.environ for k in ("RENDER", "RENDER_SERVICE_ID", "VERCEL"))


def database_name():
    name = os.getenv("DB_NAME", "")
    if production():
        # The release operator must explicitly select a separate approved database.
        user = os.getenv("DB_USER", "").strip().rsplit(".", 1)[-1].lower()
        if (os.getenv("APP_ENV") != "production" or not user or user == "root"
                or name != os.getenv("APPROVED_PRODUCTION_DB")
                or name.lower() in {"super_admin_dev", "test", "mysql", "information_schema",
                                    "performance_schema", "sys"}
                or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", name)):
            raise HTTPException(503, "Production database configuration required")
    elif os.getenv("APP_ENV") != "development" or name != "super_admin_dev":
        raise HTTPException(503, "Development database configuration required")
    return name


def connect(*, bootstrap=False):
    env = os.environ
    name = database_name()
    if ((bootstrap and production()) or
            env.get("DB_USER") == "your_tidb_username" or
            env.get("DB_PASSWORD") == "your_tidb_password" or
            not all(env.get(k) for k in ("DB_HOST", "DB_USER", "DB_PASSWORD"))):
        raise HTTPException(503, "Check database and verified TLS configuration")
    tls = tls_context()
    return pymysql.connect(host=env["DB_HOST"], port=int(env.get("DB_PORT","4000")),
        user=env["DB_USER"], password=env["DB_PASSWORD"],
        database=None if bootstrap else name,
        charset="utf8mb4", ssl=tls, connect_timeout=5, read_timeout=10,
        write_timeout=10, cursorclass=pymysql.cursors.DictCursor)


class Store:
    """Identifiers come exclusively from internal constants and validated model keys."""
    def __init__(self, connection, company, testing=False):
        self.connection = connection
        self.company = company
        self.testing = testing

    def run(self, sql, *args):
        cursor = self.connection.cursor()
        try:
            cursor.execute(sql.replace("%s", "?") if self.testing else sql, args)
            return [dict(row) for row in cursor.fetchall()] if cursor.description else []
        finally:
            cursor.close()

    def rows(self, table, **where):
        if "company_id" in where:
            raise ValueError("Tenant must come from the store")
        filters = {"company_id": self.company, **where}
        clause = " AND ".join(f"`{k}`=%s" for k in filters)
        return self.run(f"SELECT * FROM `{table}` WHERE {clause}", *filters.values())

    def one(self, table, **where):
        rows = self.rows(table, **where)
        if not rows:
            raise HTTPException(404, "Record not found in this company")
        return rows[0]

    def insert(self, table, **values):
        values["company_id"] = self.company
        keys = ",".join(f"`{k}`" for k in values)
        slots = ",".join(["%s"] * len(values))
        self.run(f"INSERT INTO `{table}` ({keys}) VALUES ({slots})", *values.values())

    def update(self, table, key=None, **values):
        if "company_id" in values:
            raise ValueError("Tenant cannot be changed")
        fields = ",".join(f"`{k}`=%s" for k in values)
        suffix = " AND id=%s" if key is not None else ""
        self.run(f"UPDATE `{table}` SET {fields} WHERE company_id=%s{suffix}",
                 *values.values(), self.company, *([key] if suffix else []))

    def remove(self, table, field, key):
        self.run(f"DELETE FROM `{table}` WHERE company_id=%s AND `{field}`=%s",
                 self.company, key)
