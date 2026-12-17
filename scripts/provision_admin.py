"""Trusted CLI script to provision an Administrator account.

Users can NEVER self-assign the 'admin' role in the UI or API.
Only an operator with direct CLI/service-role access can run this script.

Usage:
    python3 scripts/provision_admin.py --email admin@example.com --target local
    SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... python3 scripts/provision_admin.py --email admin@example.com --target supabase
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from config import load_settings
from database.repository import LocalSQLiteRepository

load_dotenv(ROOT / ".env", override=False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Trusted administrator provisioning tool.")
    parser.add_argument("--email", required=True, help="Registered user email to promote to admin.")
    parser.add_argument("--target", choices=["local", "supabase"], default="local")
    args = parser.parse_args()

    email = args.email.strip().lower()
    if args.target == "local":
        settings = load_settings()
        repo = LocalSQLiteRepository(settings.local_sqlite_path)
        updated = repo.provision_admin_trusted(email)
        if not updated:
            print(f"No local account found for {email}. Register the user first.")
            return 1
        print(f"Promoted {email} to 'admin' in local SQLite store ({settings.local_sqlite_path}).")
        return 0

    url = os.getenv("SUPABASE_URL", "")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not service_key:
        print("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for --target supabase.")
        return 1

    from supabase import create_client

    client = create_client(url, service_key)
    res = client.table("profiles").update({"role": "admin"}).eq("email", email).execute()
    if not res.data:
        print(f"No Supabase profile found for {email}. Register the user first.")
        return 1
    print(f"Promoted {email} to 'admin' in Supabase.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
