"""Trusted CLI script to change an Administrator account's password.

Supports both local SQLite (--target local) and Supabase Auth (--target supabase).
Never exposes SUPABASE_SERVICE_ROLE_KEY in the web application runtime.

Usage:
    python3 scripts/change_admin_password.py --email admin@example.com --target local
    SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... python3 scripts/change_admin_password.py --email admin@example.com --target supabase
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from config import load_settings
from database.repository import LocalSQLiteRepository, _hash_password

load_dotenv(ROOT / ".env", override=False)


def _prompt_password(cli_password: str | None) -> str:
    if cli_password:
        pw = cli_password
    else:
        pw = getpass.getpass("New Admin Password (min 8 chars): ")
        confirm = getpass.getpass("Confirm New Admin Password: ")
        if pw != confirm:
            raise ValueError("Passwords do not match.")
    if len(pw) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    return pw


def main() -> int:
    parser = argparse.ArgumentParser(description="Trusted administrator password reset tool.")
    parser.add_argument("--email", required=True, help="Registered admin email address.")
    parser.add_argument("--password", default=None, help="New password (omit to enter interactively).")
    parser.add_argument("--target", choices=["local", "supabase"], default="supabase")
    args = parser.parse_args()

    email = args.email.strip().lower()
    try:
        new_password = _prompt_password(args.password)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    if args.target == "local":
        settings = load_settings()
        repo = LocalSQLiteRepository(settings.local_sqlite_path)
        with repo._connect() as conn:
            row = conn.execute(
                "SELECT id, role FROM profiles WHERE LOWER(email) = ?", (email,)
            ).fetchone()
            if not row:
                print(f"No local account found for {email}.")
                return 1
            if row["role"] != "admin":
                print(f"Refused: '{email}' has role '{row['role']}', not 'admin'.")
                return 1
            conn.execute(
                "UPDATE users_auth SET password_hash = ?, reset_token = NULL WHERE id = ?",
                (_hash_password(new_password), row["id"]),
            )
        repo.log_app_audit(row["id"], "admin_password_changed_cli", row["id"], "allowed", {"target": "local"})
        print(f"Admin password updated successfully in local SQLite store for {email}.")
        return 0

    url = os.getenv("SUPABASE_URL", "")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not service_key:
        print("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for --target supabase.")
        return 1

    from supabase import create_client

    client = create_client(url, service_key)
    prof = client.table("profiles").select("id, role, email").ilike("email", email).maybe_single().execute().data
    if not prof:
        print(f"No Supabase profile found for {email}.")
        return 1
    if prof.get("role") != "admin":
        print(f"Refused: '{email}' has role '{prof.get('role')}', not 'admin'.")
        return 1

    uid = prof["id"]
    client.auth.admin.update_user_by_id(uid, {"password": new_password})
    try:
        client.table("app_audit_logs").insert(
            {
                "id": str(uuid.uuid4()),
                "actor_id": uid,
                "action": "admin_password_changed_cli",
                "resource": uid,
                "outcome": "allowed",
                "details_json": {"target": "supabase"},
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        ).execute()
    except Exception:
        pass

    print(f"Admin password updated successfully in Supabase Auth for {email}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
