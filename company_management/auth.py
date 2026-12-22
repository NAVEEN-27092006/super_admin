"""Owner sessions are stored as SHA-256 digests of random opaque tokens."""
import hashlib
import hmac
import os
import secrets
import time
from collections import deque
from contextlib import contextmanager
from datetime import timedelta
from threading import Lock
from uuid import uuid4

import pymysql
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr, model_validator
from . import db, mail
from .models import Contact, Name
from .service import now

router = APIRouter(prefix="/api/auth")
lock = Lock()
attempts = deque()
TTL = 1800
VERIFY = "email_verification_tokens"
RESET = "password_reset_tokens"


def company_id():
    return os.getenv("ADMIN_COMPANY_ID", "demo")


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def throttle():
    with lock:
        clock = time.monotonic()
        while attempts and attempts[0] <= clock - 60:
            attempts.popleft()
        if len(attempts) >= 10:
            raise HTTPException(429, "Please retry in one minute", headers={"Retry-After":"60"})
        attempts.append(clock)


@contextmanager
def database():
    try:
        with db.connect() as conn:
            conn.begin()
            yield db.Store(conn, None)
            conn.commit()
    except pymysql.IntegrityError:
        raise HTTPException(409, "Account already exists")
    except (pymysql.MySQLError, OSError, ValueError):
        raise HTTPException(503, "Account service unavailable")


class Login(BaseModel):
    username: str | None = Field(None, max_length=254)
    email: str | None = Field(None, max_length=254)
    password: SecretStr = Field(max_length=256)
    remember_me: bool = False

    @model_validator(mode="after")
    def identifier(self):
        if not (self.email or self.username):
            raise ValueError("Email required")
        return self


class Password(BaseModel):
    password: SecretStr = Field(min_length=12, max_length=256)
    confirm_password: SecretStr = Field(max_length=256)

    @model_validator(mode="after")
    def match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords must match")
        return self


class Registration(Password, Contact):
    full_name: Name
    company_name: Name

    @model_validator(mode="after")
    def require_names(self):
        self.full_name = self.full_name.strip()
        self.company_name = self.company_name.strip()
        if not self.full_name or not self.company_name:
            raise ValueError("Names required")
        return self


class Change(Password):
    current_password: SecretStr = Field(max_length=256)


class Token(BaseModel):
    token: SecretStr = Field(min_length=32, max_length=128)


class Reset(Password, Token):
    pass


def locking(store):
    return "" if store.testing else " FOR UPDATE"


def cookie():
    return "__Host-superadmin" if db.production() else "superadmin"


def session_token(request):
    header = request.headers.get("authorization", "")
    return header[7:] if header.startswith("Bearer ") else request.cookies.get(cookie(), "")


def audit(store, actor, action, status="success"):
    store.insert("audit_logs", id=str(uuid4()), actor_id=actor, action=action,
                 resource="auth", operation_id="auth."+action, status=status)


def owner(request: Request):
    token = session_token(request)
    if token:
        with database() as store:
            rows = store.run("SELECT s.company_id,s.admin_id FROM user_sessions s JOIN "
                "company_administrators a ON s.company_id=a.company_id AND s.admin_id=a.id "
                "WHERE s.token_hash=%s AND s.revoked_at IS NULL AND s.expires_at>%s "
                "AND a.is_owner=1 AND (a.email IS NULL OR a.email_verified=1)",digest(token),now())
            if rows:
                request.state.admin_id = rows[0]["admin_id"]
                return rows[0]["company_id"]
    raise HTTPException(401, "Administrator login required")


def issue(store, admin, table, tasks):
    purpose = "verify-email" if table == VERIFY else "reset-password"
    raw = secrets.token_urlsafe(32)
    store.run(f"UPDATE {table} SET used_at=%s WHERE company_id=%s AND admin_id=%s "
              "AND used_at IS NULL", now(), store.company, admin["id"])
    store.insert(table, id=str(uuid4()), admin_id=admin["id"], token_hash=digest(raw),
                 expires_at=now()+timedelta(hours=24 if table == VERIFY else 1))
    tasks.add_task(mail.deliver, admin["email"], raw, purpose)


def consume(store, table, data):
    rows = store.run(f"SELECT * FROM {table} WHERE token_hash=%s AND used_at IS NULL "
                     "AND expires_at>%s"+locking(store), digest(data.token.get_secret_value()), now())
    if not rows:
        raise HTTPException(400, "Invalid or expired link")
    row = rows[0]
    store.company = row["company_id"]
    store.update(table, row["id"], used_at=now())
    return row["admin_id"]


def new_hash(data):
    salt = secrets.token_bytes(16)
    return dict(salt=salt, password_hash=derive(data.password.get_secret_value(), salt))


@router.post("/register", status_code=201)
def register(data: Registration, tasks: BackgroundTasks):
    throttle()
    mail.config()
    with database() as store:
        store.company = str(uuid4())
        admin = dict(id=str(uuid4()), email=data.email)
        store.insert("companies", name=data.company_name)
        store.insert("company_settings", email=data.email, description="", address="", logo="", date_format="ISO")
        store.insert("company_administrators", **admin, username=admin["id"], full_name=data.full_name,
                     email_verified=0, is_owner=1, **new_hash(data))
        issue(store, admin, VERIFY, tasks)
        audit(store, admin["id"], "register")
    return {"verification_required": True}


@router.post("/verify-email", status_code=204)
def verify(data: Token):
    with database() as store:
        actor = consume(store, VERIFY, data)
        store.update("company_administrators", actor, email_verified=1)
        audit(store, actor, "verify-email")


@router.post("/login")
def login(data: Login, response: Response, request: Request):
    throttle()
    name = (data.email or data.username).strip().lower()
    with database() as store:
        if "@" in name:
            rows = store.run("SELECT * FROM company_administrators WHERE email=%s"+locking(store),name)
        else:
            rows = store.run("SELECT * FROM company_administrators WHERE company_id=%s "
                             "AND username=%s AND email IS NULL"+locking(store),company_id(),name)
        row = rows[0] if rows else None
        hashed = derive(data.password.get_secret_value(), row["salt"] if row else bytes(16))
        if not row:
            raise HTTPException(401,"Invalid credentials")
        store.company = row["company_id"]
        if not row["is_owner"] or not hmac.compare_digest(hashed,row["password_hash"]):
            audit(store,row["id"],"login","denied")
            store.connection.commit()
            raise HTTPException(401,"Invalid credentials")
        if row["email"] and not row["email_verified"]:
            audit(store,row["id"],"login","denied")
            store.connection.commit()
            raise HTTPException(403,"Verify your email before signing in")
        token = secrets.token_urlsafe(32)
        ttl = 604800 if data.remember_me else TTL
        store.insert("user_sessions",id=str(uuid4()), admin_id=row["id"],token_hash=digest(token),
                     remember_me=int(data.remember_me),expires_at=now()+timedelta(seconds=ttl))
        audit(store,row["id"],"login")
    response.set_cookie(cookie(),token,httponly=True,secure=db.production(),samesite="strict",
                        max_age=ttl if data.remember_me else None)
    if request.headers.get("origin") or request.headers.get("sec-fetch-site"):
        return {"expires_in":ttl}
    return {"token":token,"expires_in":ttl}


@router.get("/session")
def session(company=Depends(owner)):
    return {"authenticated":True}


def revoke(store, actor):
    store.run("UPDATE user_sessions SET revoked_at=%s WHERE company_id=%s AND admin_id=%s "
              "AND revoked_at IS NULL",now(),store.company,actor)


def forget(response):
    response.delete_cookie(cookie(),secure=db.production(),httponly=True,samesite="strict")


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    with database() as store:
        rows = store.run("SELECT id,company_id,admin_id FROM user_sessions WHERE token_hash=%s "
                         "AND revoked_at IS NULL"+locking(store),digest(session_token(request)))
        if rows:
            row = rows[0]
            store.company = row["company_id"]
            store.update("user_sessions",row["id"],revoked_at=now())
            audit(store,row["admin_id"],"logout")
    forget(response)


@router.post("/logout-all", status_code=204)
def logout_all(request: Request, response: Response, company=Depends(owner)):
    with database() as store:
        store.company = company
        revoke(store,request.state.admin_id)
        audit(store,request.state.admin_id,"logout-all")
    forget(response)


def update_password(store, actor, data):
    store.update("company_administrators",actor,**new_hash(data))
    store.run("UPDATE password_reset_tokens SET used_at=%s WHERE company_id=%s AND admin_id=%s "
              "AND used_at IS NULL",now(),store.company,actor)
    revoke(store,actor)
    audit(store,actor,"password-reset" if isinstance(data,Reset) else "password-changed")


@router.post("/change-password",status_code=204)
def change(data: Change, request: Request, response: Response, company=Depends(owner)):
    throttle()
    with database() as store:
        store.company = company
        actor = request.state.admin_id
        row = store.run("SELECT * FROM company_administrators WHERE company_id=%s AND id=%s"+
                        locking(store),company,actor)[0]
        if not hmac.compare_digest(derive(data.current_password.get_secret_value(),row["salt"]),
                                  row["password_hash"]):
            raise HTTPException(400,"Current password is incorrect")
        update_password(store,actor,data)
    forget(response)


@router.post("/forgot-password",status_code=202)
def forgot(data: Contact, tasks: BackgroundTasks):
    throttle()
    mail.config()
    with database() as store:
        rows = store.run("SELECT * FROM company_administrators WHERE email=%s AND is_owner=1"+
                         locking(store),data.email)
        if rows:
            admin = rows[0]
            store.company = admin["company_id"]
            issue(store,admin,RESET if admin["email_verified"] else VERIFY,tasks)
    return {"accepted":True}


@router.post("/reset-password",status_code=204)
def reset(data: Reset, response: Response):
    throttle()
    with database() as store:
        update_password(store,consume(store,RESET,data),data)
    forget(response)
