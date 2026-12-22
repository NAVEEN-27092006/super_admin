"""Configure SMTP_HOST, SMTP_FROM, SMTP_USER, SMTP_PASSWORD and APP_URL.
Only local development without SMTP writes links to the ignored .deps directory.
"""
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit
from fastapi import HTTPException
from . import db


def config():
    base = os.getenv("APP_URL", "" if db.production() else "http://localhost:5173").rstrip("/")
    url = urlsplit(base)
    sender = os.getenv("SMTP_FROM")
    host = os.getenv("SMTP_HOST")
    local = not db.production() and os.getenv("APP_ENV") == "development"
    if (not url.hostname or url.username or url.path or url.fragment or url.query or
            (url.scheme != "https" and not (local and url.scheme == "http"
             and url.hostname in {"localhost", "127.0.0.1"})) or
            (not local and (not sender or not host or not os.getenv("SMTP_USER")
                            or not os.getenv("SMTP_PASSWORD")))):
        raise HTTPException(503, "Email service is not configured")
    return base, host, sender


def deliver(email, token, purpose):
    try:
        base, host, sender = config()
        link = f"{base}/#/{purpose}?token={token}"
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
        message["Subject"] = {"verify-email":"Verify your email",
                              "reset-password":"Reset your password",
                              "accept-invite":"Accept your employee invitation"}[purpose]
        message.set_content("Open this single-use link to continue. If you did not request it, ignore this email.\n" + link)
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            smtp.send_message(message)
    except Exception:
        logging.error("Email delivery failed. Check SMTP configuration.")
