"""Tenant-scoped bridge to the integration service. Never expose its key to a client."""
import os
import re
from urllib.parse import quote, urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, JsonValue

from . import auth, employee_auth, service

router = APIRouter(prefix="/api/business")
ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


class Execution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path_parameters: dict[str, JsonValue] = Field(default_factory=dict)
    query_parameters: dict[str, JsonValue] = Field(default_factory=dict)
    request_body: JsonValue = None


def connector(method, path, payload=None):
    url = os.getenv("CONNECTOR_BASE_URL", "http://localhost:8000").rstrip("/")
    key = os.getenv("CONNECTOR_ADMIN_KEY", "").strip()
    base = urlsplit(url)
    local = base.hostname in {"localhost","127.0.0.1","::1"}
    if (not key or not base.hostname or base.username is not None or base.query or base.fragment
            or not (base.scheme == "https" or (local and base.scheme == "http"))):
        raise HTTPException(503, "Configure CONNECTOR_BASE_URL and CONNECTOR_ADMIN_KEY on the server.")
    try:
        with httpx.Client(timeout=30, trust_env=False, follow_redirects=False) as client:
            response = client.request(method, url+path, headers={"X-Admin-Key":key}, json=payload)
            if response.status_code in (401,403):
                raise HTTPException(502, "Integration service rejected the server credential.")
            if method == "POST" and response.status_code in (400,409,422):
                raise HTTPException(response.status_code, "Integration service rejected the request parameters.")
            response.raise_for_status()
            if key in response.text:
                raise HTTPException(502, "Unsafe integration response.")
            return None if response.status_code == 204 else response.json()
    except httpx.TimeoutException:
        raise HTTPException(504, "Integration timed out. Check the result before retrying.")
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Integration service unavailable or returned invalid JSON.")


def permissions(request):
    employee = auth.session_token(request).startswith("emp_")
    company = None if employee else auth.owner(request)
    with auth.database() as store:
        if employee:
            row = employee_auth.identity(store, employee_auth.session(request))
            person = service.find(service.employees(store, row["id"]), row["id"])
            allowed = person.effective
        else:
            store.company = company
            allowed = service.catalog(store)
        return store.company, {op for ops in allowed.values() for op in ops if " /" in op}


def approved(company, allowed):
    if not allowed:
        return {}
    if not ID.fullmatch(company):
        raise HTTPException(422, "Invalid application ID")
    raw = connector("GET", f"/api/endpoints/{quote(company)}?status=approved")
    if isinstance(raw, dict):
        raw = raw.get("endpoints", raw.get("items", raw.get("data")))
    if not isinstance(raw, list):
        raise HTTPException(502, "Unexpected approved endpoint list.")
    result = {}
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            raise HTTPException(502, "Invalid endpoint metadata.")
        key = str(item.get("id") or "")
        if not ID.fullmatch(key) or key in seen:
            raise HTTPException(502, "Missing or ambiguous endpoint ID.")
        seen.add(key)
        if (item.get("status","approved") != "approved" or item.get("approved") is False
                or any(str(item[k]) != company for k in ("application_id","company_id") if k in item)):
            continue
        method = str(item.get("method","")).upper()
        path = item.get("path")
        if not isinstance(path,str) or not path.startswith("/") or f"{method} {path}" not in allowed:
            continue
        result[key] = dict(id=key, method=method, path=path, request_schema=item.get("request_schema"),
                           query_parameters=item.get("query_parameters",[]),
                           path_parameters=item.get("path_parameters",[]))
    return result


@router.get("/operations")
def operations(request: Request):
    return list(approved(*permissions(request)).values())


@router.post("/execute/{endpoint_id}")
def execute(endpoint_id: str, data: Execution, request: Request):
    company, allowed = permissions(request)
    endpoint = approved(company, allowed).get(endpoint_id)
    if not endpoint:
        raise HTTPException(403, "Operation not assigned or no longer approved.")
    # Re-check after the network call, without holding a database lock during I/O.
    current, grants = permissions(request)
    if current != company or f"{endpoint['method']} {endpoint['path']}" not in grants:
        raise HTTPException(403, "Permissions changed. Refresh your workspace.")
    return connector("POST", "/api/connector/execute/"+endpoint_id, data.model_dump())
