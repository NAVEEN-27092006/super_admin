"""Create missing management tables in a pre-created, approved production DB.

Never runs at app startup. No seed data or administrator credentials.
"""
import argparse
import sys
from . import db, tidb_setup


def plan():
    commands = list(tidb_setup.statements("schema.sql"))
    tables = {sql.split("`")[1] for sql in commands if sql.startswith("CREATE TABLE")}
    if tables != tidb_setup.TABLES or not all(
        sql.startswith(("CREATE TABLE IF NOT EXISTS ", "CREATE INDEX IF NOT EXISTS "))
        for sql in commands
    ):
        raise RuntimeError("Unexpected baseline")
    return commands


def additions():
    for filename in ("admin.sql", "v2.sql"):
        for sql in (db.ROOT / filename).read_text(encoding="utf-8").split(";"):
            if sql.strip():
                yield sql.strip()


def apply(target, *, dev=False):
    if db.production() == dev or target != db.database_name():
        raise RuntimeError("Approval and target mismatch")
    commands = [*plan(), *additions()]
    with db.connect() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE() AS selected_db")
        if cursor.fetchone()["selected_db"] != target:
            raise RuntimeError("Connected to unexpected database")
        cursor.execute("SHOW TABLES")
        existing = {next(iter(row.values())) for row in cursor.fetchall()}
        if existing - tidb_setup.TABLES - {"company_administrators", "user_sessions",
                "password_reset_tokens", "email_verification_tokens", "audit_logs"}:
            raise RuntimeError("Unrecognized schema. Review before migration.")
        for sql in commands:
            cursor.execute(sql)
        connection.commit()
    tidb_setup.check()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", metavar="APPROVED_DATABASE")
    parser.add_argument("--dev", action="store_true", help="Allow only super_admin_dev")
    args = parser.parse_args()
    if not args.apply:
        print(";\n".join([*plan(), *additions()]) + ";")
    else:
        try:
            apply(args.apply, dev=args.dev)
        except Exception as exc:
            sys.exit(f"Migration stopped ({type(exc).__name__}). Inspect target and partial DDL.")
