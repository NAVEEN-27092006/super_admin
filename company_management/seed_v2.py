"""python -m company_management.seed_v2 [--prod-demo] [path/to/src/mocks]"""
import argparse
import hmac
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL
from . import auth, db, service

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
        if bundle and key in bundle["companies"][company]:
            return bundle["companies"][company][key]
        return json.loads((root / company / (key+".json")).read_text(encoding="utf-8-sig"))
    data = {k:read(k) for k in ("company","groups","employees","invitations","settings","resources")}
    for key in ("audit_logs","auditLogs","activityLogs","logs","monitoring","activity"):
        if (bundle and key in bundle["companies"][company]) or (root/company/(key+".json")).is_file():
            logs = read(key)
            data["audit_logs"] = logs if isinstance(logs,list) else logs.get("logs",logs.get("events",[]))
            break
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


def demo_password():
    name = os.getenv("DB_NAME")
    password = os.getenv("DEMO_PASSWORD","")
    if (os.getenv("CONFIRM_PROD_DEMO") != "yes" or not name or
            name != os.getenv("APPROVED_PRODUCTION_DB") or len(password.strip()) < 12
            or not db.production() or db.database_name() != name):
        raise RuntimeError("Production demo not authorized")
    return password


def seed(store, root, prod_demo=False):
    password = demo_password() if prod_demo else None
    if store.company not in COMPANIES or (not prod_demo and (
            db.production() or os.getenv("APP_ENV") != "development")):
        raise RuntimeError("Development fixtures only")
    data, catalog = load(root, store.company)
    existing = store.rows("companies")
    if existing and not prod_demo:
        raise RuntimeError("Company already exists. Nothing overwritten.")
    if existing and existing[0]["name"] != data["company"]["name"]:
        raise RuntimeError("Tenant collision")

    def put(table, keys, values, credential=False):
        rows = store.rows(table, **keys) if existing else []
        if credential:
            if rows and rows[0]["email"] != values["email"]:
                raise RuntimeError("Identity collision")
            salt = rows[0]["salt"] if rows else None
            if not salt or not hmac.compare_digest(auth.derive(password,salt),rows[0]["password_hash"] or b""):
                salt = os.urandom(16)
                values.update(salt=salt,password_hash=auth.derive(password,salt))
        if not rows:
            store.insert(table,**keys,**values)
        elif values:
            store.update(table,keys.get("id"),**values)

    put("companies",{},dict(name=data["company"]["name"],approved_operations=json.dumps(catalog)))
    settings = data["settings"]
    put("company_settings",{},dict(email=settings["contact_email"],description=settings.get("description",""),
                 address=settings.get("address",""),logo=data["company"]["branding"].get("logo_url") or "",
                 date_format={"YYYY-MM-DD":"ISO","DD/MM/YYYY":"UK","MM/DD/YYYY":"US",
                              "US":"US","UK":"UK"}.get(settings.get("date_format"),"ISO"),
                 timezone=settings["timezone"],subscription=json.dumps(settings["subscription"])))
    if prod_demo:
        email = f"owner@{store.company}.example"
        owner = next(e for e in data["employees"] if e["is_owner"])
        admins = store.rows("company_administrators") if existing else []
        admin_id = admins[0]["id"] if admins else store.company
        put("company_administrators",{"id":admin_id},dict(username=email,email=email,
            full_name=owner["name"],email_verified=1,is_owner=1),True)

    approved = set(service.operation_ids(service.pairs(catalog,catalog)))
    def grants(row):
        if row["company_id"] != store.company:
            raise ValueError("Unexpected tenant")
        return sorted(approved.intersection(row["operation_ids"]))

    def insert_grants(table, field, row):
        for oid in grants(row):
            put(table,{field:row["id"],"resource_id":oid.split(".",1)[0],"operation_id":oid},{})

    for row in data["groups"]:
        put("groups",{"id":row["id"]},{"name":row["name"]})
        insert_grants("group_permissions","group_id",row)
    for row in data["employees"]:
        put("employees",{"id":row["id"]},dict(name=row["name"],email=row["email"],
                     status=row["status"],restricted=1,is_owner=int(row["is_owner"])),prod_demo)
        insert_grants("employee_permission_restrictions","employee_id",row)
        for gid in row["group_ids"]:
            put("employee_groups",dict(employee_id=row["id"],group_id=gid),{})
    for row in data["invitations"]:
        expiry = datetime.fromisoformat(row["expires_at"].replace("Z","+00:00"))
        put("invitations",{"id":row["id"]},dict(email=row["email"],status=row["status"],
                     pending_email=row["email"] if row["status"]=="pending" else None,
                     expires_at=expiry.astimezone(timezone.utc).replace(tzinfo=None),
                     operation_ids=json.dumps(grants(row))))
        for gid in row["group_ids"]:
            put("invitation_groups",dict(invitation_id=row["id"],group_id=gid),{})
    for i,row in enumerate(data.get("audit_logs",[])):
        if row.get("company_id",store.company) != store.company:
            raise ValueError("Unexpected tenant")
        oid = row.get("operation_id") or row.get("action","unknown")
        event = dict(actor_id=row.get("actor_id") or row.get("employee_id") or store.company,
                     employee_id=row.get("employee_id"),group_ids=json.dumps(row.get("group_ids",[])),
                     action=row.get("action") or oid.split(".")[-1],status=row.get("status","success"),
                     resource=row.get("resource") or row.get("resource_id") or oid.split(".")[0],
                     operation_id=oid,target_id=row.get("target_id"))
        timestamp = row.get("created_at") or row.get("timestamp")
        if timestamp:
            event["created_at"] = datetime.fromisoformat(timestamp.replace("Z","+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
        key = str(uuid5(NAMESPACE_URL,f"demo/{store.company}/{row.get('id',i)}"))
        put("audit_logs",{"id":key},event)
    return len(data["employees"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prod-demo",action="store_true")
    parser.add_argument("root",nargs="?",type=Path,default=DEFAULT)
    args = parser.parse_args()
    try:
        if args.prod_demo:
            demo_password()
        elif db.production() or db.database_name() != "super_admin_dev":
            raise RuntimeError
        with db.connect() as connection:
            connection.begin()
            counts = {}
            total = 0
            for company in COMPANIES:
                store = db.Store(connection,company)
                total += seed(store,args.root,args.prod_demo)
                for table in ("companies","company_settings","company_administrators","groups",
                              "group_permissions","employees","employee_groups","employee_permission_restrictions",
                              "invitations","invitation_groups","audit_logs"):
                    count = store.run(f"SELECT COUNT(*) AS n FROM `{table}` WHERE company_id=%s",company)[0]["n"]
                    counts[table] = counts.get(table,0)+count
            if args.prod_demo and total != 9:
                raise RuntimeError
            connection.commit()
            print(json.dumps(counts))
    except Exception:
        sys.exit(1)
