"""Application configuration loader.

Reads from environment variables (.env) and optionally Streamlit secrets.
Never loads or exposes SUPABASE_SERVICE_ROLE_KEY in the application runtime.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _get_secret(key: str, default: str = "") -> str:
    """Read a config value from environment variables or Streamlit secrets."""
    val = os.getenv(key)
    if val is not None and val != "":
        return val
    try:
        import streamlit as st

        if hasattr(st, "secrets") and key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return default


def _get_int(key: str, default: int) -> int:
    raw = _get_secret(key, str(default))
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class AppSettings:
    storage_mode: str
    supabase_url: str
    supabase_anon_key: str
    local_sqlite_path: str
    ai_provider_priority: tuple[str, ...]
    groq_api_key: str
    groq_model: str
    gemini_api_key: str
    gemini_model: str
    ai_max_requests_per_user_per_day: int
    ai_max_requests_per_user_per_minute: int
    ai_max_tokens_per_request: int
    ai_request_timeout_seconds: int
    ai_allow_paid_fallback: bool = False  # Always False by policy
    # Free SMTP & Admin One-Click Email Approval settings (optional)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    admin_notification_email: str = ""
    admin_approval_secret: str = ""
    app_base_url: str = "https://ai-tutor2.streamlit.app"

    def is_smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_username and self.smtp_password and self.admin_notification_email)

    def is_supabase_configured(self) -> bool:
        return bool(
            self.supabase_url
            and self.supabase_anon_key
            and "your-project-ref" not in self.supabase_url
        )

    def effective_storage_mode(self) -> str:
        if self.storage_mode == "supabase" and self.is_supabase_configured():
            return "supabase"
        return "local_sqlite"


def load_settings() -> AppSettings:
    priority_raw = _get_secret("AI_PROVIDER_PRIORITY", "groq,gemini")
    priority = tuple(p.strip().lower() for p in priority_raw.split(",") if p.strip())
    if not priority:
        priority = ("groq", "gemini")

    raw_gemini_model = _get_secret("GEMINI_MODEL", "gemini-3.5-flash-lite")
    if raw_gemini_model in ("gemini-2.5-flash", "gemini-2.0-flash", "models/gemini-2.5-flash"):
        raw_gemini_model = "gemini-3.5-flash-lite"

    return AppSettings(
        storage_mode=_get_secret("AI_TUTOR_STORAGE_MODE", "supabase").lower(),
        supabase_url=_get_secret("SUPABASE_URL", ""),
        supabase_anon_key=_get_secret("SUPABASE_ANON_KEY", ""),
        local_sqlite_path=_get_secret("LOCAL_SQLITE_PATH", str(PROJECT_ROOT / "ai_tutor_local.db")),
        ai_provider_priority=priority,
        groq_api_key=_get_secret("GROQ_API_KEY", ""),
        groq_model=_get_secret("GROQ_MODEL", "openai/gpt-oss-20b"),
        gemini_api_key=_get_secret("GEMINI_API_KEY", ""),
        gemini_model=raw_gemini_model,
        ai_max_requests_per_user_per_day=_get_int("AI_MAX_REQUESTS_PER_USER_PER_DAY", 30),
        ai_max_requests_per_user_per_minute=_get_int("AI_MAX_REQUESTS_PER_USER_PER_MINUTE", 5),
        ai_max_tokens_per_request=_get_int("AI_MAX_TOKENS_PER_REQUEST", 800),
        ai_request_timeout_seconds=_get_int("AI_REQUEST_TIMEOUT_SECONDS", 20),
        ai_allow_paid_fallback=False,
        smtp_host=_get_secret("SMTP_HOST", ""),
        smtp_port=_get_int("SMTP_PORT", 587),
        smtp_username=_get_secret("SMTP_USERNAME", ""),
        smtp_password=_get_secret("SMTP_PASSWORD", ""),
        smtp_from_email=_get_secret("SMTP_FROM_EMAIL", _get_secret("SMTP_USERNAME", "")),
        admin_notification_email=_get_secret("ADMIN_NOTIFICATION_EMAIL", ""),
        admin_approval_secret=_get_secret("ADMIN_APPROVAL_SECRET", ""),
        app_base_url=_get_secret("APP_BASE_URL", "https://ai-tutor2.streamlit.app").rstrip("/"),
    )


def redact_secrets(text: str, secrets_to_mask: list[str] | None = None) -> str:
    """Remove any API keys or bearer tokens from logs or error messages."""
    if not text:
        return text
    masked = text
    candidates = list(secrets_to_mask or [])
    for env_key in (
        "GROQ_API_KEY",
        "GEMINI_API_KEY",
        "SUPABASE_ANON_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SMTP_PASSWORD",
        "ADMIN_APPROVAL_SECRET",
    ):
        val = os.getenv(env_key)
        if val and len(val) > 6:
            candidates.append(val)
    for secret in candidates:
        if secret and len(secret) > 6:
            masked = masked.replace(secret, "[REDACTED]")
    return masked
