"""Single-company administrator for one FastAPI worker. Sessions die on restart."""
import hashlib
import hmac
import os
import secrets
import time
from collections import deque
from threading import Lock
import pymysql
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, SecretStr
from . import db

router = APIRouter(prefix="/api/auth")
bearer = HTTPBearer(auto_error=False)
lock = Lock()
attempts = deque()
sessions = {}
TTL = 1800


def company_id():
    return os.getenv("ADMIN_COMPANY_ID", "demo")


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)


def account():
    try:
        with db.connect() as conn:
            rows = db.Store(conn, company_id()).rows("company_administrators")
            if rows:
                return rows[0]
    except (pymysql.MySQLError, OSError, ValueError):
        pass
    raise HTTPException(503, "Administrator service unavailable")


class Login(BaseModel):
    username: str
    password: SecretStr


def digest(token):
    return hashlib.sha256(token.encode()).digest()


@router.post("/login")
def login(data: Login, response: Response):
    # One account per service. Bound password checks even behind a shared proxy.
    with lock:
        now = time.monotonic()
        while attempts and attempts[0] <= now - 60:
            attempts.popleft()
        if len(attempts) >= 10:
            raise HTTPException(429, "Please retry in one minute", headers={"Retry-After":"60"})
        attempts.append(now)
    row = account()
    password = data.password.get_secret_value()
    if (len(password) > 256 or not hmac.compare_digest(derive(password, row["salt"]),
            row["password_hash"]) or data.username != row["username"]):
        raise HTTPException(401, "Invalid administrator credentials")
    token = secrets.token_urlsafe(32)
    with lock:
        now = time.monotonic()
        for key, (_, expiry) in list(sessions.items()):
            if expiry <= now:
                del sessions[key]
        if len(sessions) >= 10:
            del sessions[next(iter(sessions))]
        sessions[digest(token)] = (row["company_id"], now + TTL)
    response.headers["Cache-Control"] = "no-store"
    return {"token": token, "expires_in": TTL}


def owner(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials:
        key = digest(credentials.credentials)
        with lock:
            session = sessions.get(key)
            if session and session[1] > time.monotonic() and session[0] == company_id():
                return session[0]
            sessions.pop(key, None)
    raise HTTPException(401, "Administrator login required", headers={"WWW-Authenticate":"Bearer"})


@router.post("/logout", status_code=204)
def logout(credentials=Depends(bearer)):
    if credentials:
        with lock:
            sessions.pop(digest(credentials.credentials), None)
