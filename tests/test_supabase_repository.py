"""Tests verifying get_repository routes to SupabaseRepository when Supabase is configured."""

from __future__ import annotations

from config import AppSettings
from database.repository import LocalSQLiteRepository, get_repository
from database.supabase_repository import SupabaseRepository


def test_get_repository_selects_supabase_when_configured():
    settings = AppSettings(
        storage_mode="supabase",
        supabase_url="https://abc123.supabase.co",
        supabase_anon_key="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.test",
        local_sqlite_path=":memory:",
        ai_provider_priority=("groq", "gemini"),
        groq_api_key="",
        groq_model="openai/gpt-oss-20b",
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        ai_max_requests_per_user_per_day=30,
        ai_max_requests_per_user_per_minute=5,
        ai_max_tokens_per_request=800,
        ai_request_timeout_seconds=20,
        ai_allow_paid_fallback=False,
    )
    repo = get_repository(settings, access_token="test-jwt-token")
    assert isinstance(repo, SupabaseRepository)


def test_get_repository_falls_back_to_sqlite_when_unconfigured(tmp_path):
    settings = AppSettings(
        storage_mode="supabase",
        supabase_url="",
        supabase_anon_key="",
        local_sqlite_path=str(tmp_path / "fallback.db"),
        ai_provider_priority=("groq", "gemini"),
        groq_api_key="",
        groq_model="openai/gpt-oss-20b",
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        ai_max_requests_per_user_per_day=30,
        ai_max_requests_per_user_per_minute=5,
        ai_max_tokens_per_request=800,
        ai_request_timeout_seconds=20,
        ai_allow_paid_fallback=False,
    )
    repo = get_repository(settings)
    assert isinstance(repo, LocalSQLiteRepository)
