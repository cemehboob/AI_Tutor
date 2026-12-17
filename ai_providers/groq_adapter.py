"""Groq free-tier OpenAI-compatible HTTP adapter."""

from __future__ import annotations

import time
import httpx

from ai_providers.base import (
    AIProviderError,
    AIRateLimitError,
    AIRequest,
    AIResponse,
    AITimeoutError,
    BaseAIAdapter,
)
from config import redact_secrets

# Allowlist of known free-tier Groq models (configurable, never paid-only)
GROQ_FREE_MODELS = {
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "llama-3.1-8b-instant",
    "llama-3.3-70b-versatile",
    "qwen/qwen3-32b",
}


class GroqAdapter(BaseAIAdapter):
    provider_name = "groq"
    endpoint = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-20b",
        timeout_seconds: int = 20,
        http_client: httpx.Client | None = None,
    ):
        self.api_key = (api_key or "").strip()
        self.model = (model or "openai/gpt-oss-20b").strip()
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    def is_configured(self) -> bool:
        return bool(self.api_key and self.model)

    def generate(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise AIProviderError("Groq API key is not configured.", code="not_configured")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "max_tokens": min(request.max_tokens, 1000),
            "temperature": request.temperature,
        }
        if request.json_mode:
            payload["response_format"] = {"type": "json_object"}

        start = time.monotonic()
        try:
            if self._http_client is not None:
                resp = self._http_client.post(
                    self.endpoint, headers=headers, json=payload, timeout=self.timeout_seconds
                )
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.post(self.endpoint, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise AITimeoutError("Groq request timed out.") from exc
        except httpx.HTTPError as exc:
            safe_msg = redact_secrets(str(exc), [self.api_key])
            raise AIProviderError(f"Groq network error: {safe_msg}", code="network_error", retryable=True) from exc

        latency_ms = int((time.monotonic() - start) * 1000)

        if resp.status_code == 429:
            raise AIRateLimitError("Groq free-tier rate limit reached (HTTP 429).")
        if resp.status_code in (401, 403):
            raise AIProviderError("Groq authentication failed.", code="auth_error", retryable=False)
        if resp.status_code >= 500:
            raise AIProviderError(f"Groq service unavailable (HTTP {resp.status_code}).", code="upstream_5xx", retryable=True)
        if resp.status_code >= 400:
            safe_body = redact_secrets(resp.text[:200], [self.api_key])
            raise AIProviderError(f"Groq request error (HTTP {resp.status_code}): {safe_body}", code="bad_request")

        try:
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Empty content returned.")
            usage = data.get("usage", {})
        except Exception as exc:
            raise AIProviderError("Groq returned an invalid response structure.", code="invalid_output") from exc

        return AIResponse(
            text=text.strip(),
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            total_tokens=int(usage.get("total_tokens", 0)),
            latency_ms=latency_ms,
        )
