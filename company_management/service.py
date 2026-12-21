import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from fastapi import HTTPException
from .models import Employee, Group, Invitation, Settings

CONFIG = json.loads(Path(__file__).with_name("resources.json").read_text())
RESOURCES = CONFIG["resources"]


def pairs(data):
    result = set()
    for resource, operations in data.items():
        if resource not in RESOURCES or not set(operations) <= set(RESOURCES[resource]):
            raise HTTPException(422, "Unknown resource or unsupported operation")
        result.update((resource, op) for op in operations)
    return result


def mapping(grants):
    result = {}
    for resource, op in sorted(grants):
        result.setdefault(resource, []).append(op)
    return result


def index(rows, field, value):
    result = defaultdict(list)
    for row in rows:
        result[row[field]].append(value(row))
    return result


def grant_index(db, table, field):
    # Never return stale permissions removed from the shared resource configuration.
    valid = (r for r in db.rows(table)
             if r["operation_id"] in RESOURCES.get(r["resource_id"], ()))
    return index(valid, field, lambda r: (r["resource_id"], r["operation_id"]))


def replace_grants(db, table, field, key, grants):
    db.remove(table, field, key)
    for resource, op in sorted(grants):
        db.insert(table, **{field: key}, resource_id=resource, operation_id=op)


def groups(db):
    members = index(db.rows("employee_groups"), "group_id", lambda r: r["employee_id"])
    grants = grant_index(db, "group_permissions", "group_id")
    return [Group(**r, members=members[r["id"]], permissions=mapping(grants[r["id"]]))
            for r in db.rows("groups")]


def save_group(db, data, key=None):
    grants = pairs(data.permissions)
    if key is None:
        key = str(uuid4())
        db.insert("groups", id=key, name=data.name)
    else:
        db.one("groups", id=key)
        db.update("groups", key, name=data.name)
    replace_grants(db, "group_permissions", "group_id", key, grants)
    return find(groups(db), key)


def find(items, key):
    for item in items:
        if item.id == key:
            return item
    raise HTTPException(404, "Record not found in this company")


def remove_record(db, table, key):
    db.one(table, id=key)
    if table == "groups":
        for link in ("employee_groups", "invitation_groups", "group_permissions"):
            db.remove(link, "group_id", key)
    else:
        for link in ("employee_groups", "employee_permission_restrictions"):
            db.remove(link, "employee_id", key)
    db.remove(table, "id", key)


def maximum(grants, ids):
    return set().union(*(grants[g] for g in ids))


def employees(db):
    links = index(db.rows("employee_groups"), "employee_id", lambda r: r["group_id"])
    grants = grant_index(db, "group_permissions", "group_id")
    limits = grant_index(db, "employee_permission_restrictions", "employee_id")
    result = []
    for row in db.rows("employees"):
        key = row["id"]
        allowed = maximum(grants, links[key])
        restricted = set(limits[key]) if row["restricted"] else None
        effective = allowed if restricted is None else allowed & restricted
        result.append(Employee(**row, groups=links[key], effective=mapping(effective),
                               restrictions=None if restricted is None else mapping(restricted)))
    return result


def check_groups(db, ids):
    if len(set(ids)) != len(ids) or not set(ids) <= {g["id"] for g in db.rows("groups")}:
        raise HTTPException(422, "Select distinct groups from this company")


def assign(db, key, ids):
    db.one("employees", id=key)
    check_groups(db, ids)
    db.remove("employee_groups", "employee_id", key)
    for group in ids:
        db.insert("employee_groups", employee_id=key, group_id=group)


def restrict(db, key, data):
    employee = find(employees(db), key)
    grants = grant_index(db, "group_permissions", "group_id")
    requested = pairs(data or {})
    if not requested <= maximum(grants, employee.groups):
        raise HTTPException(422, "Restrictions exceed group grants")
    db.update("employees", key, restricted=int(data is not None))
    replace_grants(db, "employee_permission_restrictions", "employee_id", key, requested)


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def expire(db):
    db.run("UPDATE invitations SET status='expired',pending_email=NULL "
           "WHERE company_id=%s AND status='pending' AND expires_at<=%s", db.company, now())


def invitations(db):
    expire(db)
    links = index(db.rows("invitation_groups"), "invitation_id", lambda r: r["group_id"])
    return [Invitation(**row, groups=links[row["id"]]) for row in db.rows("invitations")]


def invite(db, data):
    check_groups(db, data.groups)
    if db.rows("employees", email=data.email):
        raise HTTPException(409, "Employee already exists")
    expire(db)
    key = str(uuid4())
    db.insert("invitations", id=key, email=data.email, pending_email=data.email,
              status="pending", created_at=now(), expires_at=now()+timedelta(days=7))
    for group in data.groups:
        db.insert("invitation_groups", invitation_id=key, group_id=group)
    return find(invitations(db), key)


def transition(db, key, acceptance=None):
    invitation = find(invitations(db), key)
    if invitation.status != "pending":
        raise HTTPException(409, "Only pending invitations can change")
    if acceptance:
        employee = str(uuid4())
        db.insert("employees", id=employee, name=acceptance.name,
                  email=invitation.email, status="active", created_at=now())
        assign(db, employee, invitation.groups)
    db.update("invitations", key, status="accepted" if acceptance else "cancelled",
              pending_email=None)
    return find(invitations(db), key)


def settings(db):
    row = db.one("company_settings")
    return Settings(name=db.one("companies")["name"],
                    **{k: row[k] for k in Settings.model_fields if k != "name"})
