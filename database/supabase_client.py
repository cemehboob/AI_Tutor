"""Per-user Supabase client factory.

SECURITY RULE:
- Never globally cache an authenticated Supabase client (never @st.cache_resource).
- Never use SUPABASE_SERVICE_ROLE_KEY in the application runtime.
- Always bind the authenticated user's JWT so PostgreSQL RLS enforces isolation.
"""

from __future__ import annotations

from typing import Any

from config import AppSettings


def create_anon_supabase_client(settings: AppSettings) -> Any:
    """Create a fresh unauthenticated Supabase client using the public anon key."""
    if not settings.is_supabase_configured():
        raise RuntimeError("Supabase URL and ANON key are not configured.")
    from supabase import create_client

    return create_client(settings.supabase_url, settings.supabase_anon_key)


def create_user_supabase_client(settings: AppSettings, access_token: str) -> Any:
    """Create a fresh per-request/per-user Supabase client bound to a user's JWT."""
    if not access_token:
        raise ValueError("An authenticated user access_token is required.")
    client = create_anon_supabase_client(settings)
    client.postgrest.auth(access_token)
    return client
