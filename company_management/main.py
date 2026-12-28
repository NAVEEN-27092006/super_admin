import os
import secrets
from datetime import date
from urllib.parse import urlsplit
from typing import Annotated
import pymysql
from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from pydantic import Field, SecretStr
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from . import auth, audit, business, db, employee_auth, mail, models as m, service as s

def local_development():
    return os.getenv("APP_ENV") == "development" and not any(
        key in os.environ for key in ("RENDER", "RENDER_SERVICE_ID", "VERCEL"))


def development_owner(request: Request):
    if (not local_development() or not request.client or
            request.client.host not in {"127.0.0.1", "::1"}):
        raise HTTPException(403, "Development owner disabled")
    return "demo"


api = APIRouter(prefix="/api", dependencies=[Depends(auth.owner)])
mock = APIRouter(prefix="/api")


def transaction(company=Depends(auth.owner)):
    connection = None
    try:
        connection = db.connect()
        connection.begin()
        store = db.Store(connection, company)
        # Serialize related writes, including invitation expiry, within one tenant.
        if not store.run("SELECT company_id FROM companies WHERE company_id=%s FOR UPDATE", company):
            raise HTTPException(404, "Company not seeded")
        yield store
        connection.commit()
    except pymysql.IntegrityError:
        raise HTTPException(409, "Duplicate record or conflicting relationship")
    except (pymysql.MySQLError, OSError, ValueError):
        raise HTTPException(503, "Database unavailable. Check configuration and schema.")
    finally:
        if connection:
            connection.close()  # Uncommitted work rolls back on disconnect.


def attributed(request: Request, store=Depends(transaction, scope="function")):
    store.actor = getattr(request.state,"admin_id","local-demo")
    return store


Database = Annotated[db.Store, Depends(attributed)]


@api.get("/monitoring")
def monitoring(store: Database, employee: str = "", group: str = "", action: str = "",
               status: str = "", day: date | None = Query(None, alias="date",lt=date.max),
               limit: int = Query(100,ge=1,le=200), offset: int = Query(0,ge=0)):
    return audit.events(store,employee,group,action,status,day,limit,offset)


def health() -> dict[str, str]:
    return {"status":"ok"}


@api.get("/ready")
def ready(company=Depends(auth.owner)) -> dict[str, str]:
    try:
        with db.connect() as connection:
            store = db.Store(connection, company)
            if store.run("SELECT 1 FROM companies c JOIN company_settings s "
                         "ON c.company_id=s.company_id WHERE c.company_id=%s", company):
                return {"status": "ready"}
    except (pymysql.MySQLError, OSError, ValueError, HTTPException):
        pass
    raise HTTPException(503, "Company database unavailable")


@api.get("/resources")
def resources(store: Database) -> dict:
    catalog = s.catalog(store)
    return {"resources":catalog,
            "schema_version":2,"operation_ids":s.operation_ids(s.pairs(catalog,catalog))}


@api.post("/permissions/validate")
def validate(store: Database, data: m.Permissions) -> m.Permissions:
    if "operation_ids" in data:
        if len(data) != 1:
            raise HTTPException(422,"Use one permission format")
        try:
            data = m.from_ids(data,"permissions")["permissions"]
        except ValueError:
            raise HTTPException(422,"Invalid operation IDs")
    return s.mapping(s.pairs(data,s.catalog(store)))


@api.get("/groups")
def groups(store: Database) -> list[m.Group]:
    audit.record(store,"groups","list",None,groups=[])
    return s.groups(store)


@api.post("/groups", status_code=201)
def create_group(store: Database, data: m.GroupInput) -> m.Group:
    result = s.save_group(store, data)
    audit.record(store,"groups","create",result.id)
    return result


@api.get("/groups/{key}")
def group(store: Database, key: str) -> m.Group:
    result = s.find(s.groups(store), key)
    audit.record(store,"groups","read",key)
    return result


@api.put("/groups/{key}")
def edit_group(store: Database, key: str, data: m.GroupInput) -> m.Group:
    previous = s.find(s.groups(store),key)
    result = s.save_group(store, data, key)
    audit.record(store,"groups","update",key)
    if previous.permissions != result.permissions:
        audit.record(store,"groups","permissions",key)
    return result


@api.get("/groups/{key}/members")
def members(store: Database, key: str) -> list[m.Employee]:
    store.one("groups", id=key)
    return [e for e in s.employees(store) if key in e.groups]


@api.get("/groups/{key}/permissions")
def group_permissions(store: Database, key: str) -> m.Permissions:
    return group(store, key).permissions


@api.put("/groups/{key}/permissions")
def grant(store: Database, key: str, data: m.Permissions) -> m.Group:
    grants = validate(store,data)
    return edit_group(store, key, m.GroupInput(name=group(store,key).name, permissions=grants))


@api.delete("/groups/{key}", status_code=204)
def delete_group(store: Database, key: str):
    s.remove_record(store,"groups", key)
    audit.record(store,"groups","delete",key)


@api.get("/employees")
def employees(store: Database) -> list[m.Employee]:
    audit.record(store,"employees","list",None,groups=[])
    return s.employees(store)


@api.get("/employees/{key}")
def employee(store: Database, key: str) -> m.Employee:
    result = s.find(s.employees(store), key)
    audit.record(store,"employees","read",key,groups=result.groups)
    return result


@api.put("/employees/{key}")
def profile(store: Database, key: str, data: m.Profile) -> m.Employee:
    store.one("employees", id=key)
    s.expire(store)
    if store.rows("invitations", pending_email=data.email):
        raise HTTPException(409,"Pending invitation uses this email")
    store.update("employees", key, **data.model_dump())
    audit.record(store,"employees","update",key)
    return s.find(s.employees(store),key)


@api.put("/employees/{key}/groups")
def assign(store: Database, key: str, data: m.Ids) -> m.Employee:
    old = {r["group_id"] for r in store.rows("employee_groups",employee_id=key)}
    s.assign(store,key,data)
    audit.record(store,"employees","assign",key,groups=sorted(old.union(data)))
    return s.find(s.employees(store),key)


@api.get("/employees/{key}/permissions")
def effective(store: Database, key: str) -> m.Employee:
    return employee(store,key)


@api.put("/employees/{key}/permissions")
def restrict(store: Database, key: str,
             data: m.Limits) -> m.Employee:
    s.restrict(store,key,data.restrictions)
    audit.record(store,"employees","permissions",key)
    return s.find(s.employees(store),key)


@api.delete("/employees/{key}", status_code=204)
def delete_employee(store: Database, key: str):
    audit.record(store,"employees","delete",key)
    s.remove_record(store,"employees",key)


@api.get("/invitations")
def invitations(store: Database) -> list[m.Invitation]:
    return s.invitations(store)


class CreatedInvitation(m.Invitation):
    invite_link: str | None = None


@api.post("/invitations",status_code=201,response_model_exclude_none=True)
def invite(store: Database, data: m.Invite, tasks: BackgroundTasks, request: Request) -> CreatedInvitation:
    token = None
    if not request.app.state.disposable:
        base = mail.app_url()
        token = secrets.token_urlsafe(32)
    result = s.invite(store,data,auth.digest(token) if token else None)
    audit.record(store,"invitations","create",result.id,groups=result.groups)
    if token:
        tasks.add_task(mail.deliver, result.email, token, "accept-invite")
        return CreatedInvitation(**result.model_dump(),invite_link=f"{base}/#/accept-invite?token={token}")
    return CreatedInvitation(**result.model_dump())


class AcceptInvite(auth.Token):
    full_name: m.Name
    password: SecretStr = Field(min_length=12,max_length=256)


def accept_invite(data: AcceptInvite):
    name = data.full_name.strip()
    if not name:
        raise HTTPException(422,"Full name required")
    with auth.database() as store:
        rows = store.run("SELECT company_id,id FROM invitations WHERE invite_token_hash=%s "
                         "AND status='pending' AND expires_at>%s"+auth.locking(store),
                         auth.digest(data.token.get_secret_value()),s.now())
        if not rows:
            raise HTTPException(400,"Invalid or expired invitation")
        store.company = rows[0]["company_id"]
        s.transition(store, rows[0]["id"], m.Acceptance(name=name),auth.new_hash(data))
    return {"status":"accepted"}


@api.get("/invitations/{key}")
def invitation(store: Database, key: str) -> m.Invitation:
    return s.find(s.invitations(store),key)


@api.patch("/invitations/{key}")
def cancel(store: Database, key: str, data: m.Transition) -> m.Invitation:
    result = s.transition(store,key)
    audit.record(store,"invitations","cancel",key,groups=result.groups)
    return result


@mock.post("/invitations/{key}/mock-accept", dependencies=[Depends(development_owner)])
def mock_accept(store: Database, key: str, data: m.Acceptance) -> m.Invitation:
    return s.transition(store,key,data)


@api.get("/settings")
def settings(store: Database) -> m.Settings:
    return s.settings(store)


@api.put("/settings")
def save_settings(store: Database, data: m.Settings) -> m.Settings:
    store.one("company_settings")
    store.update("companies", name=data.name)
    store.update("company_settings", **data.model_dump(exclude={"name"}))
    return s.settings(store)


@api.get("/dashboard")
def dashboard(store: Database) -> m.Dashboard:
    s.expire(store)
    counts = store.run("SELECT COUNT(*) AS total, COUNT(CASE WHEN status='active' THEN 1 END) "
                       "AS active FROM employees WHERE company_id=%s",store.company)[0]
    return m.Dashboard(company=s.settings(store), employees=counts["total"], active=counts["active"],
        groups=len(store.rows("groups")), pending=len(store.rows("invitations",status="pending")))


def create_app(*, disposable=False):
    local = local_development()
    application = FastAPI(title="Company management", redoc_url=None,
                          docs_url="/docs" if local else None,
                          openapi_url="/openapi.json" if local else None)
    origins = [v.strip() for v in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173" if local else "").split(",") if v.strip()]
    for origin in origins:
        parsed = urlsplit(origin)
        if (not parsed.hostname or parsed.username is not None or "*" in origin
                or any(c.isspace() for c in origin) or parsed.path or parsed.query or parsed.fragment
                or parsed.scheme not in ({"http","https"} if local else {"https"})):
            raise RuntimeError("Use explicit HTTPS CORS origins for hosting")

    @application.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # FastAPI includes submitted values by default, including sensitive fields.
        if request.url.path == "/api/invitations/accept":
            return JSONResponse(status_code=422, content={"detail":"Invalid invitation or employee details"})
        if request.url.path.startswith(("/api/auth/", "/api/employee/")):
            return JSONResponse(status_code=422, content={"detail":"Invalid login request"})
        return JSONResponse(status_code=422, content={"detail":[
            {"loc": e["loc"][:2], "msg": e["msg"]} for e in exc.errors()[:10]]})

    @application.middleware("http")
    async def security_headers(request, call_next):
        origin = request.headers.get("origin")
        if request.method not in {"GET","HEAD","OPTIONS"} and (
                (origin and origin not in origins) or
                request.headers.get("sec-fetch-site") == "cross-site" and not origin):
            response = JSONResponse(status_code=403, content={"detail":"Untrusted request origin"})
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not local:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response
    application.add_middleware(CORSMiddleware, allow_origins=origins,
        allow_credentials=True, allow_methods=["GET","POST","PUT","PATCH","DELETE"],
        allow_headers=["Content-Type","Authorization"])
    application.add_api_route("/health", health, methods=["GET"])
    application.state.disposable = disposable
    if disposable:
        if not local:
            raise RuntimeError("SQLite demo is local only")
        application.dependency_overrides[auth.owner] = development_owner
        application.include_router(mock)
    else:
        application.include_router(auth.router)
        application.include_router(employee_auth.router)
        application.include_router(business.router)
        application.add_api_route("/api/invitations/accept",accept_invite,methods=["POST"])
    application.include_router(api)
    return application


app = create_app()
