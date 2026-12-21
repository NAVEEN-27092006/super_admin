import os
from urllib.parse import urlsplit
from typing import Annotated
import pymysql
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from . import auth, db, models as m, service as s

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


Database = Annotated[db.Store, Depends(transaction, scope="function")]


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
def resources() -> dict:
    return s.CONFIG


@api.post("/permissions/validate")
def validate(data: m.Permissions) -> m.Permissions:
    return s.mapping(s.pairs(data))


@api.get("/groups")
def groups(store: Database) -> list[m.Group]:
    return s.groups(store)


@api.post("/groups", status_code=201)
def create_group(store: Database, data: m.GroupInput) -> m.Group:
    return s.save_group(store, data)


@api.get("/groups/{key}")
def group(store: Database, key: str) -> m.Group:
    return s.find(s.groups(store), key)


@api.put("/groups/{key}")
def edit_group(store: Database, key: str, data: m.GroupInput) -> m.Group:
    return s.save_group(store, data, key)


@api.get("/groups/{key}/members")
def members(store: Database, key: str) -> list[m.Employee]:
    store.one("groups", id=key)
    return [e for e in s.employees(store) if key in e.groups]


@api.get("/groups/{key}/permissions")
def group_permissions(store: Database, key: str) -> m.Permissions:
    return group(store, key).permissions


@api.put("/groups/{key}/permissions")
def grant(store: Database, key: str, data: m.Permissions) -> m.Group:
    return edit_group(store, key, m.GroupInput(name=group(store,key).name, permissions=data))


@api.delete("/groups/{key}", status_code=204)
def delete_group(store: Database, key: str):
    s.remove_record(store,"groups", key)


@api.get("/employees")
def employees(store: Database) -> list[m.Employee]:
    return s.employees(store)


@api.get("/employees/{key}")
def employee(store: Database, key: str) -> m.Employee:
    return s.find(s.employees(store), key)


@api.put("/employees/{key}")
def profile(store: Database, key: str, data: m.Profile) -> m.Employee:
    store.one("employees", id=key)
    s.expire(store)
    if store.rows("invitations", pending_email=data.email):
        raise HTTPException(409,"Pending invitation uses this email")
    store.update("employees", key, **data.model_dump())
    return employee(store,key)


@api.put("/employees/{key}/groups")
def assign(store: Database, key: str, data: m.Ids) -> m.Employee:
    s.assign(store,key,data)
    return employee(store,key)


@api.get("/employees/{key}/permissions")
def effective(store: Database, key: str) -> m.Employee:
    return employee(store,key)


@api.put("/employees/{key}/permissions")
def restrict(store: Database, key: str,
             data: m.Limits) -> m.Employee:
    s.restrict(store,key,data.restrictions)
    return employee(store,key)


@api.delete("/employees/{key}", status_code=204)
def delete_employee(store: Database, key: str):
    s.remove_record(store,"employees",key)


@api.get("/invitations")
def invitations(store: Database) -> list[m.Invitation]:
    return s.invitations(store)


@api.post("/invitations",status_code=201)
def invite(store: Database, data: m.Invite) -> m.Invitation:
    return s.invite(store,data)


@api.get("/invitations/{key}")
def invitation(store: Database, key: str) -> m.Invitation:
    return s.find(s.invitations(store),key)


@api.patch("/invitations/{key}")
def cancel(store: Database, key: str, data: m.Transition) -> m.Invitation:
    return s.transition(store,key)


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
        if request.url.path.startswith("/api/auth/"):
            return JSONResponse(status_code=422, content={"detail":"Invalid login request"})
        return JSONResponse(status_code=422, content={"detail":[
            {"loc": e["loc"][:2], "msg": e["msg"]} for e in exc.errors()[:10]]})

    @application.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not local:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response
    application.add_middleware(CORSMiddleware, allow_origins=origins,
        allow_methods=["GET","POST","PUT","PATCH","DELETE"], allow_headers=["Content-Type","Authorization"])
    application.add_api_route("/health", health, methods=["GET"])
    if disposable:
        if not local:
            raise RuntimeError("SQLite demo is local only")
        application.dependency_overrides[auth.owner] = development_owner
        application.include_router(mock)
    else:
        application.include_router(auth.router)
    application.include_router(api)
    return application


app = create_app()
