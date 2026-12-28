"""Use APP_URL and RESEND_API_KEY (optional RESEND_FROM), or SMTP.
Only local development without either provider writes links to .deps.
"""
import json
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from http.client import HTTPSConnection
from urllib.parse import urlsplit
from fastapi import HTTPException
from . import db


def app_url():
    base = os.getenv("APP_URL", "" if db.production() else "http://localhost:5173").rstrip("/")
    url = urlsplit(base)
    local = not db.production() and os.getenv("APP_ENV") == "development"
    if (not url.hostname or url.username or url.path or url.fragment or url.query or
            (url.scheme != "https" and not (local and url.scheme == "http"
             and url.hostname in {"localhost", "127.0.0.1"}))):
        raise HTTPException(503, "Email service is not configured")
    return base


def config():
    base = app_url()
    sender = os.getenv("SMTP_FROM")
    host = os.getenv("SMTP_HOST")
    local = not db.production() and os.getenv("APP_ENV") == "development"
    if (not local and not os.getenv("RESEND_API_KEY", "").strip()
             and (not sender or not host or not os.getenv("SMTP_USER")
                            or not os.getenv("SMTP_PASSWORD"))):
        raise HTTPException(503, "Email service is not configured")
    return base, host, sender


def deliver(email, token, purpose):
    key = os.getenv("RESEND_API_KEY", "").strip()
    try:
        base, host, sender = config()
        link = f"{base}/#/{purpose}?token={token}"
        subject = {"verify-email":"Verify your email",
                   "reset-password":"Reset your password",
                   "accept-invite":"Accept your employee invitation"}[purpose]
        text = "Open this single-use link to continue. If you did not request it, ignore this email.\n" + link
        if key:
            payload = {"from": os.getenv("RESEND_FROM") or "Super Admin <onboarding@resend.dev>",
                       "to": [email], "subject": subject, "text": text}
            conn = HTTPSConnection("api.resend.com", timeout=10)
            try:
                conn.request("POST", "/emails", json.dumps(payload),
                             {"Authorization": "Bearer " + key, "Content-Type": "application/json",
                              "User-Agent": "SuperAdmin/1.0"})
                response = conn.getresponse()
                if not 200 <= response.status < 300:
                    logging.error("Resend delivery failed (HTTP %d)", response.status)
                else:
                    logging.info("Resend accepted email")
            finally:
                conn.close()
            return
        if not host:
            folder = db.ROOT / ".deps" / "mail"
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            with open(folder / (purpose + ".secret"), "w", encoding="utf-8",
                    opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
                f.write(link)
            logging.info("Dev link saved privately in .deps/mail/%s.secret", purpose)
            return
        message = EmailMessage()
        message["From"], message["To"] = sender, email
        message["Subject"] = subject
        message.set_content(text)
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            smtp.send_message(message)
    except Exception:
        logging.error("%s email delivery failed", "Resend" if key else "SMTP")
