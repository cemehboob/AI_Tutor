"""Trusted CLI script to clear today's generated quizzes, practice tests, and surprise tests,
plus measure database query latency to diagnose bottlenecks.

Usage:
    # Preview counts + measure DB latency (safe dry-run, deletes nothing):
    SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... .venv/bin/python scripts/clear_today_generated_tests.py --target supabase --dry-run

    # Delete today's generated quiz & practice batches:
    SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... .venv/bin/python scripts/clear_today_generated_tests.py --target supabase

    # Also clear today's surprise test assignments and student assessment attempts:
    SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... .venv/bin/python scripts/clear_today_generated_tests.py --target supabase --include-surprise --include-attempts

    # Local SQLite:
    .venv/bin/python scripts/clear_today_generated_tests.py --target local --dry-run
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from config import load_settings
from database.repository import LocalSQLiteRepository

load_dotenv(ROOT / ".env", override=False)


def _today_utc_start_iso(date_str: str | None = None) -> str:
    if date_str:
        return f"{date_str.strip()}T00:00:00+00:00"
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT00:00:00+00:00")


def _run_local(since_iso: str, dry_run: bool, include_surprise: bool, include_attempts: bool) -> int:
    settings = load_settings()
    repo = LocalSQLiteRepository(settings.local_sqlite_path)
    tables = [("generated_quiz_batches", "created_at")]
    if include_surprise:
        tables.append(("surprise_test_assignments", "created_at"))
    if include_attempts:
        tables.append(("student_assessments", "submitted_at"))

    print(f"Target: Local SQLite ({settings.local_sqlite_path}) | Since UTC: {since_iso} | Dry-run: {dry_run}")
    with repo._connect() as conn:
        for table, col in tables:
            t0 = time.perf_counter()
            cnt = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {col} >= ?", (since_iso,)).fetchone()[0]
            ms = round((time.perf_counter() - t0) * 1000, 1)
            print(f"  - {table}: {cnt} row(s) matching >= {since_iso} (query took {ms} ms)")
            if not dry_run and cnt > 0:
                conn.execute(f"DELETE FROM {table} WHERE {col} >= ?", (since_iso,))
                print(f"    -> Deleted {cnt} row(s) from {table}.")
    return 0


def _run_supabase(since_iso: str, dry_run: bool, include_surprise: bool, include_attempts: bool) -> int:
    url = os.getenv("SUPABASE_URL", "")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not service_key:
        print("Error: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for --target supabase.")
        return 1

    from supabase import create_client

    t_init = time.perf_counter()
    client = create_client(url, service_key)
    print(f"Target: Supabase ({url}) | Since UTC: {since_iso} | Dry-run: {dry_run}")
    print(f"  - Client init: {round((time.perf_counter() - t_init) * 1000, 1)} ms")

    # Quick latency benchmark on core student tables
    print("\n--- Database Latency Check ---")
    for bench_tbl in ("profiles", "learning_history", "generated_quiz_batches", "surprise_test_assignments"):
        t0 = time.perf_counter()
        try:
            res = client.table(bench_tbl).select("id", count="exact").limit(1).execute()
            ms = round((time.perf_counter() - t0) * 1000, 1)
            print(f"  - {bench_tbl}: total={res.count} rows | round-trip={ms} ms")
        except Exception as exc:
            ms = round((time.perf_counter() - t0) * 1000, 1)
            print(f"  - {bench_tbl}: skipped ({exc}) | {ms} ms")

    tables = [("generated_quiz_batches", "created_at")]
    if include_surprise:
        tables.append(("surprise_test_assignments", "created_at"))
    if include_attempts:
        tables.append(("student_assessments", "submitted_at"))

    print("\n--- Cleanup ---")
    for table, col in tables:
        t0 = time.perf_counter()
        try:
            rows = client.table(table).select("id", count="exact").gte(col, since_iso).execute()
            cnt = int(rows.count or len(rows.data or []))
            ms = round((time.perf_counter() - t0) * 1000, 1)
            print(f"  - {table}: {cnt} row(s) matching {col} >= {since_iso} ({ms} ms)")
            if not dry_run and cnt > 0:
                t_del = time.perf_counter()
                client.table(table).delete().gte(col, since_iso).execute()
                del_ms = round((time.perf_counter() - t_del) * 1000, 1)
                print(f"    -> Deleted {cnt} row(s) from {table} in {del_ms} ms.")
        except Exception as exc:
            print(f"  - {table}: error ({exc})")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Clear today's generated quiz/practice/exam records & check DB latency.")
    parser.add_argument("--target", choices=["local", "supabase"], default="supabase")
    parser.add_argument("--date", default=None, help="UTC date YYYY-MM-DD (default: today UTC).")
    parser.add_argument("--include-surprise", action="store_true", help="Also remove today's surprise_test_assignments.")
    parser.add_argument("--include-attempts", action="store_true", help="Also remove today's student_assessments.")
    parser.add_argument("--dry-run", action="store_true", help="Preview counts & latency without deleting anything.")
    args = parser.parse_args()

    since_iso = _today_utc_start_iso(args.date)
    if args.target == "local":
        return _run_local(since_iso, args.dry_run, args.include_surprise, args.include_attempts)
    return _run_supabase(since_iso, args.dry_run, args.include_surprise, args.include_attempts)


if __name__ == "__main__":
    raise SystemExit(main())
