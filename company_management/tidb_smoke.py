"""Live development checks. No commit or schema changes."""
import os
from uuid import uuid4
from fastapi import HTTPException
from . import db, models as m, service as s


def require(condition):
    if not condition:
        raise RuntimeError("Unexpected database result")


def run():
    require(os.environ.get("APP_ENV") == "development")
    company = str(uuid4())
    with db.connect() as conn:
        store = db.Store(conn, company)
        conn.begin()
        try:
            store.insert("companies", name="Rollback test")
            store.insert("company_settings", email="owner@example.com", description="",
                         logo="", address="", date_format="ISO")
            store.update("company_settings", date_format="UK")
            require(s.settings(store).date_format == "UK")
            group = s.save_group(store, m.GroupInput(name="Test", permissions={"orders":["view","update"]}))
            invitation = s.invite(store, m.Invite(email="test@example.com", groups=[group.id]))
            accepted = s.transition(store, invitation.id, m.Acceptance(name="Test"))
            require(accepted.status == "accepted")
            employee, = s.employees(store)
            require(employee.effective == group.permissions)
            s.restrict(store, employee.id, {"orders":["view"]})
            require(s.employees(store)[0].effective == {"orders":["view"]})
            try:
                s.restrict(store, employee.id, {"orders":["create"]})
            except HTTPException as exc:
                require(exc.status_code == 422)
            else:
                raise RuntimeError("Grant check failed")
            require(not db.Store(conn,"demo").rows("employees", id=employee.id))
            print("Live writes, reads, permissions and tenant checks passed.")
        finally:
            conn.rollback()
        require(not store.rows("companies"))
        print("Rollback verified.")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        raise SystemExit("Live check failed: " + type(exc).__name__) from None
