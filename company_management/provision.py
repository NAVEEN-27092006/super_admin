"""Run privately using database-owner privileges. Never overwrites an existing owner."""
import secrets
import sys
from . import auth, db


def provision():
    password = sys.stdin.readline().strip()
    if len(password) < 32 or len(password) > 128:
        raise ValueError()
    salt = secrets.token_bytes(16)
    with db.connect() as conn:
        store = db.Store(conn, auth.company_id())
        store.one("companies")
        store.run((db.ROOT / "admin.sql").read_text(encoding="utf-8"))
        store.insert("company_administrators", id=auth.company_id(), username="admin", salt=salt,
                     password_hash=auth.derive(password, salt))
        conn.commit()


if __name__ == "__main__":
    try:
        provision()
    except Exception as exc:
        raise SystemExit("Provisioning failed: " + type(exc).__name__) from None
    print("Administrator provisioned.")
