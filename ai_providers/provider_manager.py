"""Central Free-Only AI Provider Manager & Quota Controller.

Responsibilities:
- Provider priority & free-only fallback (Groq -> Gemini by default)
- Strictly prohibits paid fallbacks
- Per-user daily and per-minute rate limiting
- Usage audit logging
- Graceful quota exhaustion & outage handling with secret redaction
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from ai_providers.base import (
    AIProviderError,
    AIQuotaExhaustedError,
    AIRateLimitError,
    AIRequest,
    AIResponse,
    AITimeoutError,
    BaseAIAdapter,
)
from config import redact_secrets


@dataclass
class QuotaPolicy:
    max_requests_per_user_per_day: int = 30
    max_requests_per_user_per_minute: int = 5
    max_tokens_per_request: int = 800
    allow_paid_fallback: bool = False  # Enforced False


@dataclass
class UsageEvent:
    user_id: str | None
    provider: str
    model: str
    feature: str
    status: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    error_code: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class AIProviderManager:
    """Orchestrates free-tier AI providers with strict quota & audit controls."""

    def __init__(
        self,
        adapters: dict[str, BaseAIAdapter],
        priority: tuple[str, ...] = ("groq", "gemini"),
        quota_policy: QuotaPolicy | None = None,
        usage_logger: Callable[[UsageEvent], None] | None = None,
        usage_counter: Callable[[str, datetime], int] | None = None,
    ):
        self.adapters = adapters
        self.priority = tuple(p for p in priority if p in adapters)
        self.quota_policy = quota_policy or QuotaPolicy()
        if self.quota_policy.allow_paid_fallback:
            raise ValueError("Paid AI fallback is strictly prohibited by project policy.")
        self._usage_logger = usage_logger
        self._usage_counter = usage_counter
        # In-memory sliding window for per-minute and fallback daily accounting
        self._recent_requests: dict[str, list[datetime]] = {}

    def get_available_providers(self) -> list[str]:
        return [name for name in self.priority if self.adapters[name].is_configured()]

    def _count_requests_since(self, user_id: str, since: datetime) -> int:
        if self._usage_counter is not None:
            return self._usage_counter(user_id, since)
        timestamps = self._recent_requests.get(user_id, [])
        return sum(1 for ts in timestamps if ts >= since)

    def _record_local_timestamp(self, user_id: str, now: datetime) -> None:
        cutoff = now - timedelta(hours=24)
        existing = [ts for ts in self._recent_requests.get(user_id, []) if ts >= cutoff]
        existing.append(now)
        self._recent_requests[user_id] = existing

    def _log_usage(self, event: UsageEvent) -> None:
        if self._usage_logger is not None:
            try:
                self._usage_logger(event)
            except Exception:
                pass

    def check_quota(self, user_id: str) -> tuple[bool, str]:
        now = datetime.now(timezone.utc)
        minute_count = self._count_requests_since(user_id, now - timedelta(minutes=1))
        if minute_count >= self.quota_policy.max_requests_per_user_per_minute:
            return False, "per_minute_limit"

        day_count = self._count_requests_since(user_id, now - timedelta(hours=24))
        if day_count >= self.quota_policy.max_requests_per_user_per_day:
            return False, "daily_limit"

        return True, "ok"

    def remaining_daily_quota(self, user_id: str) -> int:
        now = datetime.now(timezone.utc)
        used = self._count_requests_since(user_id, now - timedelta(hours=24))
        return max(0, self.quota_policy.max_requests_per_user_per_day - used)

    def generate(self, user_id: str, request: AIRequest) -> AIResponse:
        """Execute request across configured free-tier providers with quota guardrails."""
        if self.quota_policy.allow_paid_fallback:
            raise ValueError("Paid AI fallback is strictly prohibited.")

        allowed, reason = self.check_quota(user_id)
        if not allowed:
            self._log_usage(
                UsageEvent(
                    user_id=user_id,
                    provider="quota_controller",
                    model="none",
                    feature=request.feature,
                    status="quota_exhausted" if reason == "daily_limit" else "rate_limited",
                    error_code=reason,
                )
            )
            if reason == "per_minute_limit":
                raise AIRateLimitError(
                    "You are asking questions very quickly. Please wait a minute before sending another AI request."
                )
            raise AIQuotaExhaustedError(
                "Your daily free AI quota has been reached. All lessons, practice quizzes, and progress tracking remain fully available."
            )

        available = self.get_available_providers()
        if not available:
            self._log_usage(
                UsageEvent(
                    user_id=user_id,
                    provider="none",
                    model="none",
                    feature=request.feature,
                    status="quota_exhausted",
                    error_code="no_free_provider_configured",
                )
            )
            raise AIQuotaExhaustedError(
                "No free-tier AI provider API key is currently configured. Non-AI lessons, quizzes, and progress tracking continue to work normally."
            )

        bounded_request = AIRequest(
            system_prompt=request.system_prompt,
            user_prompt=request.user_prompt,
            max_tokens=min(request.max_tokens, self.quota_policy.max_tokens_per_request),
            temperature=request.temperature,
            json_mode=request.json_mode,
            feature=request.feature,
        )

        last_error: AIProviderError | None = None
        for idx, provider_name in enumerate(available):
            adapter = self.adapters[provider_name]
            model_name = getattr(adapter, "model", "unknown")
            try:
                response = adapter.generate(bounded_request)
                self._record_local_timestamp(user_id, datetime.now(timezone.utc))
                self._log_usage(
                    UsageEvent(
                        user_id=user_id,
                        provider=response.provider,
                        model=response.model,
                        feature=request.feature,
                        status="success",
                        prompt_tokens=response.prompt_tokens,
                        completion_tokens=response.completion_tokens,
                        total_tokens=response.total_tokens,
                        latency_ms=response.latency_ms,
                    )
                )
                return response
            except AITimeoutError as exc:
                last_error = exc
                self._log_usage(
                    UsageEvent(
                        user_id=user_id,
                        provider=provider_name,
                        model=model_name,
                        feature=request.feature,
                        status="timeout",
                        error_code=exc.code,
                    )
                )
            except AIRateLimitError as exc:
                last_error = exc
                self._log_usage(
                    UsageEvent(
                        user_id=user_id,
                        provider=provider_name,
                        model=model_name,
                        feature=request.feature,
                        status="rate_limited",
                        error_code=exc.code,
                    )
                )
            except AIProviderError as exc:
                last_error = exc
                self._log_usage(
                    UsageEvent(
                        user_id=user_id,
                        provider=provider_name,
                        model=model_name,
                        feature=request.feature,
                        status="error",
                        error_code=exc.code,
                    )
                )

            # Log free-only fallback if another free provider remains
            if idx + 1 < len(available):
                self._log_usage(
                    UsageEvent(
                        user_id=user_id,
                        provider=available[idx + 1],
                        model=getattr(self.adapters[available[idx + 1]], "model", "unknown"),
                        feature=request.feature,
                        status="fallback",
                        error_code=last_error.code if last_error else "fallback",
                    )
                )

        safe_message = redact_secrets(str(last_error) if last_error else "All free AI providers are temporarily unavailable.")
        if isinstance(last_error, AIRateLimitError):
            raise AIQuotaExhaustedError(
                "All configured free-tier AI providers have reached their current rate limits. Your work is saved, and all non-AI features remain usable."
            ) from last_error
        raise AIProviderError(safe_message, code=last_error.code if last_error else "all_providers_failed")
