"""Create one test-only user per role (plus one without a role) in the E2E database.

Requires the E2E backend (backend.py --serve) on :8001. Passwords are random,
written only to e2e/users.json (git-ignored) and never printed. Re-running
generates new passwords only for users that do not exist yet; existing users
keep the credentials already stored in users.json.
"""
import json
import secrets
import urllib.error
import urllib.request
from pathlib import Path

import e2e_db  # noqa: F401  (must be first: binds the app to the E2E database)

from sqlalchemy import text

from app import cli
from app.db.session import SessionLocal
from e2e_db import E2E_DB_NAME

HERE = Path(__file__).resolve().parent
USERS_FILE = HERE / "users.json"
API = "http://127.0.0.1:8001/api/v1"
ROLES = ["ADMIN", "MANAGER", "SALES", "ANALYST", None]

users = json.loads(USERS_FILE.read_text(encoding="utf-8")) if USERS_FILE.exists() else {}

with SessionLocal() as db:
    assert db.execute(text("select current_database()")).scalar() == E2E_DB_NAME
    for role in ROLES:
        key = (role or "norole").lower()
        if key in users:
            print(f"{key}: already configured")
            continue
        email = f"e2e-{key}@nexasales-test.example.com"
        password = secrets.token_urlsafe(18)
        body = json.dumps({"first_name": "E2E", "last_name": key.capitalize(), "email": email, "password": password}).encode()
        request = urllib.request.Request(f"{API}/auth/register", data=body, method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request) as response:
                status = response.status
        except urllib.error.HTTPError as error:
            status = error.code
        if status != 201:
            raise SystemExit(f"register {key}: HTTP {status}. Remove the user from {E2E_DB_NAME} or restore users.json.")
        print(f"register {key}: HTTP {status}")
        if role:
            print(" ", cli.assign_role(db, email, role).replace(email, f"<{key} user>"))
        users[key] = {"email": email, "password": password}

USERS_FILE.write_text(json.dumps(users), encoding="utf-8")
print("saved test credentials to e2e/users.json (not shown)")
