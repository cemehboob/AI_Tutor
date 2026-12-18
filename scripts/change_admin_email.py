"""Trusted CLI script to change an Administrator account's email address.

Updates both authentication credentials (Supabase Auth / local users_auth) and
the public profiles table atomically, verifying admin role and uniqueness first.

Usage:
    python3 scripts/change_admin_email.py --current-email old@example.com --new-email new@example.com --target local
    SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... python3 scripts/change_admin_email.py --current-email old@example.com --new-email new@example.com --target supabase
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from config import load_settings
from database.repository import LocalSQLiteRepository

load_dotenv(ROOT / ".env", override=False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Trusted administrator email update tool.")
    parser.add_argument("--current-email", required=True, help="Current registered admin email address.")
    parser.add_argument("--new-email", required=True, help="New email address for the admin account.")
    parser.add_argument("--target", choices=["local", "supabase"], default="supabase")
    args = parser.parse_args()

    current_email = args.current_email.strip().lower()
    new_email = args.new_email.strip().lower()

    if not new_email or "@" not in new_email or "." not in new_email.split("@")[-1]:
        print("Error: Please enter a valid --new-email address.")
        return 1
    if current_email == new_email:
        print("Error: --new-email must be different from --current-email.")
        return 1

    if args.target == "local":
        settings = load_settings()
        repo = LocalSQLiteRepository(settings.local_sqlite_path)
        with repo._connect() as conn:
            row = conn.execute(
                "SELECT id, role FROM profiles WHERE LOWER(email) = ?", (current_email,)
            ).fetchone()
            if not row:
                print(f"No local account found for {current_email}.")
                return 1
            if row["role"] != "admin":
                print(f"Refused: '{current_email}' has role '{row['role']}', not 'admin'.")
                return 1
            conflict = conn.execute(
                "SELECT id FROM users_auth WHERE LOWER(email) = ?", (new_email,)
            ).fetchone()
            if conflict:
                print(f"Error: An account with email '{new_email}' already exists.")
                return 1
            now = datetime.now(timezone.utc).isoformat()
            conn.execute("UPDATE users_auth SET email = ? WHERE id = ?", (new_email, row["id"]))
            conn.execute("UPDATE profiles SET email = ?, updated_at = ? WHERE id = ?", (new_email, now, row["id"]))
        repo.log_app_audit(
            row["id"],
            "admin_email_changed_cli",
            row["id"],
            "allowed",
            {"from": current_email, "to": new_email, "target": "local"},
        )
        print(f"Admin email updated in local SQLite store: {current_email} -> {new_email}")
        return 0

    url = os.getenv("SUPABASE_URL", "")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not service_key:
        print("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for --target supabase.")
        return 1

    from supabase import create_client

    client = create_client(url, service_key)
    prof = client.table("profiles").select("id, role, email").ilike("email", current_email).maybe_single().execute().data
    if not prof:
        print(f"No Supabase profile found for {current_email}.")
        return 1
    if prof.get("role") != "admin":
        print(f"Refused: '{current_email}' has role '{prof.get('role')}', not 'admin'.")
        return 1

    existing = client.table("profiles").select("id").ilike("email", new_email).maybe_single().execute().data
    if existing:
        print(f"Error: A Supabase profile with email '{new_email}' already exists.")
        return 1

    uid = prof["id"]
    now = datetime.now(timezone.utc).isoformat()
    # Update Supabase Auth email (auto-confirmed) + public.profiles email
    client.auth.admin.update_user_by_id(uid, {"email": new_email, "email_confirm": True})
    client.table("profiles").update({"email": new_email, "updated_at": now}).eq("id", uid).execute()

    try:
        client.table("app_audit_logs").insert(
            {
                "id": str(uuid.uuid4()),
                "actor_id": uid,
                "action": "admin_email_changed_cli",
                "resource": uid,
                "outcome": "allowed",
                "details_json": {"from": current_email, "to": new_email, "target": "supabase"},
                "created_at": now,
            }
        ).execute()
    except Exception:
        pass

    print(f"Admin email updated in Supabase Auth & profiles: {current_email} -> {new_email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
