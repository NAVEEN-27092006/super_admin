"""Dev only. python -m company_management.seed_v2 [path/to/src/mocks]"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from . import db, service

DEFAULT = db.ROOT.parent.parent / "superadmin-starter/superadmin-starter/src/mocks"
COMPANIES = ("foodora", "quickmart", "stylehub")


def load(root, company):
    bundle = None
    if root.is_file():
        bundle = json.loads(root.read_text(encoding="utf-8-sig"))
        if bundle["schema_version"] != 2:
            raise ValueError("Expected contract v2")
        root = DEFAULT
    def read(key):
        if bundle and key != "apiEndpoints":
            return bundle["companies"][company][key]
        return json.loads((root / company / (key+".json")).read_text(encoding="utf-8-sig"))
    data = {k:read(k) for k in ("company","groups","employees","invitations","settings","resources")}
    if data["company"]["id"] != company or data["settings"]["company_id"] != company:
        raise ValueError("Unexpected tenant")
    catalog = {}
    # Standalone operations such as analytics.weekly have no resource_id.
    for endpoint in read("apiEndpoints"):
        if endpoint.get("approved") is not True:
            continue
        rid, op = endpoint["id"].split(".")
        if not rid or not op or endpoint.get("resource_id",rid) != rid:
            raise ValueError("Inconsistent operation ID")
        catalog.setdefault(rid,[]).append(op)
    return data, catalog


def seed(store, root):
    if db.production() or os.getenv("APP_ENV") != "development" or store.company not in COMPANIES:
        raise RuntimeError("Development fixtures only")
    data, catalog = load(root, store.company)
    if store.rows("companies"):
        raise RuntimeError("Company already exists. Nothing overwritten.")
    store.insert("companies",name=data["company"]["name"],approved_operations=json.dumps(catalog))
    settings = data["settings"]
    store.insert("company_settings",email=settings["contact_email"],description="",address="",
                 logo=data["company"]["branding"].get("logo_url") or "", date_format="ISO",
                 timezone=settings["timezone"],subscription=json.dumps(settings["subscription"]))

    approved = set(service.operation_ids(service.pairs(catalog,catalog)))
    def grants(row):
        if row["company_id"] != store.company:
            raise ValueError("Unexpected tenant")
        return sorted(approved.intersection(row["operation_ids"]))

    def insert_grants(table, field, row):
        for oid in grants(row):
            store.insert(table, **{field:row["id"]}, resource_id=oid.split(".",1)[0], operation_id=oid)

    for row in data["groups"]:
        store.insert("groups",id=row["id"],name=row["name"])
        insert_grants("group_permissions","group_id",row)
    for row in data["employees"]:
        store.insert("employees",id=row["id"],name=row["name"],email=row["email"],
                     status=row["status"],restricted=1,is_owner=int(row["is_owner"]))
        insert_grants("employee_permission_restrictions","employee_id",row)
        for gid in row["group_ids"]:
            store.insert("employee_groups",employee_id=row["id"],group_id=gid)
    for row in data["invitations"]:
        expiry = datetime.fromisoformat(row["expires_at"].replace("Z","+00:00"))
        store.insert("invitations",id=row["id"],email=row["email"],status=row["status"],
                     pending_email=row["email"] if row["status"]=="pending" else None,
                     expires_at=expiry.astimezone(timezone.utc).replace(tzinfo=None),
                     operation_ids=json.dumps(grants(row)))
        for gid in row["group_ids"]:
            store.insert("invitation_groups",invitation_id=row["id"],group_id=gid)


if __name__ == "__main__":
    if db.production() or db.database_name() != "super_admin_dev":
        sys.exit("Development only")
    try:
        with db.connect() as connection:
            connection.begin()
            for company in COMPANIES:
                seed(db.Store(connection, company), Path(sys.argv[1]) if len(sys.argv)>1 else DEFAULT)
            connection.commit()
    except Exception as exc:
        sys.exit(f"Seed aborted ({type(exc).__name__}). Check migration, fixtures and existing IDs.")
