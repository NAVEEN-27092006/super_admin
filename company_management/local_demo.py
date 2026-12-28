"""Explicit disposable demo. Never selected automatically by the TiDB server."""
import os
import json
import sqlite3
from pathlib import Path
from threading import Lock
from fastapi import Depends, HTTPException
from .main import create_app, transaction, development_owner, db, local_development
from .migrate import additions

if not local_development():
    raise RuntimeError("Set APP_ENV=development for the local demo")

app = create_app(disposable=True)
connection = sqlite3.connect(":memory:", check_same_thread=False)
connection.row_factory = sqlite3.Row
connection.execute("PRAGMA foreign_keys=ON")
for filename in ("schema.sql", "seed.sql"):
    sql = Path(__file__).with_name(filename).read_text().split("USE super_admin_dev;")[1]
    connection.executescript(sql.replace(" ON UPDATE CURRENT_TIMESTAMP", "")
                             .replace("INSERT IGNORE", "INSERT OR IGNORE"))
for statement in additions():
    connection.execute(statement.replace("ADD COLUMN IF NOT EXISTS", "ADD COLUMN"))
fixtures = json.loads(Path(__file__).with_name("resources.json").read_text())
connection.execute("UPDATE companies SET approved_operations=? WHERE approved_operations IS NULL",
                   (json.dumps(fixtures["resources"]),))
connection.commit()
lock = Lock()


async def demo_transaction(company=Depends(development_owner)):
    # Avoid blocking the event loop while sync handlers use the shared database.
    import asyncio
    while not lock.acquire(blocking=False):
        await asyncio.sleep(.01)
    try:
        with connection:
            yield db.Store(connection, company, True)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Duplicate record or conflicting relationship")
    finally:
        lock.release()


app.dependency_overrides[transaction] = demo_transaction
