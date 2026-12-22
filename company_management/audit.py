"""Tenant-scoped events. Only identifiers and operation metadata are recorded."""
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4


def record(store, resource, action, target, *, actor=None, employee=None, groups=None,
           status="success"):
    if resource == "employees":
        employee = target
    if resource == "groups" and target:
        groups = [target]
    if employee and groups is None:
        groups = [r["group_id"] for r in store.rows("employee_groups", employee_id=employee)]
    store.insert("audit_logs", id=str(uuid4()), actor_id=actor or store.actor,
                 action=action, resource=resource, operation_id=f"{resource}.{action}",
                 status=status, target_id=target, employee_id=employee,
                 group_ids=json.dumps(groups or []),
                 created_at=datetime.now(timezone.utc).replace(tzinfo=None))


def events(store, employee, group, action, status, day, limit, offset):
    where = ["company_id=%s"]
    args = [store.company]
    for column, value in (("employee_id",employee),("action",action),("status",status)):
        if value:
            where.append(column+"=%s")
            args.append(value)
    if group:
        if store.testing:
            where.append("EXISTS (SELECT 1 FROM json_each(group_ids) WHERE value=%s)")
            args.append(group)
        else:
            where.append("JSON_CONTAINS(group_ids,%s)")
            args.append(json.dumps(group))
    if day:
        where.append("created_at >= %s AND created_at < %s")
        args.extend((day.isoformat(),(day+timedelta(days=1)).isoformat()))
    rows = store.run("SELECT id,actor_id,employee_id,group_ids,target_id,action,resource,"
                     "operation_id,status,created_at FROM audit_logs WHERE "+" AND ".join(where)
                     +" ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s", *args,limit,offset)
    for row in rows:
        row["group_ids"] = json.loads(row["group_ids"] or "[]")
    return rows
