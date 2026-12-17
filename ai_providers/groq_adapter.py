"""Groq free-tier adapter using the OpenAI SDK Responses API pointed at Groq."""

from __future__ import annotations

import time
from typing import Any

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)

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
    base_url = "https://api.groq.com/openai/v1"

    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-20b",
        timeout_seconds: int = 20,
        openai_client: Any | None = None,
    ):
        self.api_key = (api_key or "").strip()
        self.model = (model or "openai/gpt-oss-20b").strip()
        self.timeout_seconds = timeout_seconds
        self._openai_client = openai_client

    def is_configured(self) -> bool:
        return bool(self.api_key and self.model)

    def _get_client(self) -> Any:
        if self._openai_client is not None:
            return self._openai_client
        return OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout_seconds,
        )

    def generate(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise AIProviderError("Groq API key is not configured.", code="not_configured")

        instructions = request.system_prompt
        if request.json_mode and "json" not in instructions.lower():
            instructions += "\nRespond with valid JSON only."

        client = self._get_client()
        # Reasoning models (e.g. openai/gpt-oss-20b) use internal reasoning tokens before output_text;
        # ensure a safe floor so short health-check prompts do not exhaust tokens before emitting output_text.
        max_out = min(max(request.max_tokens, 256), 1000)
        start = time.monotonic()
        try:
            response = client.responses.create(
                input=request.user_prompt,
                instructions=instructions,
                model=self.model,
                max_output_tokens=max_out,
                temperature=request.temperature,
            )
        except APITimeoutError as exc:
            raise AITimeoutError("Groq request timed out.") from exc
        except RateLimitError as exc:
            raise AIRateLimitError("Groq free-tier rate limit reached (HTTP 429).") from exc
        except AuthenticationError as exc:
            raise AIProviderError("Groq authentication failed.", code="auth_error", retryable=False) from exc
        except APIStatusError as exc:
            status = getattr(exc, "status_code", 500)
            safe_msg = redact_secrets(str(exc)[:200], [self.api_key])
            if status >= 500:
                raise AIProviderError(
                    f"Groq service unavailable (HTTP {status}).", code="upstream_5xx", retryable=True
                ) from exc
            raise AIProviderError(f"Groq request error (HTTP {status}): {safe_msg}", code="bad_request") from exc
        except APIConnectionError as exc:
            safe_msg = redact_secrets(str(exc), [self.api_key])
            raise AIProviderError(f"Groq network error: {safe_msg}", code="network_error", retryable=True) from exc
        except Exception as exc:
            safe_msg = redact_secrets(str(exc)[:200], [self.api_key])
            raise AIProviderError(f"Groq error: {safe_msg}", code="provider_error") from exc

        latency_ms = int((time.monotonic() - start) * 1000)

        text = (getattr(response, "output_text", None) or "").strip()
        if not text:
            raise AIProviderError("Groq returned an empty response.", code="invalid_output")

        usage = getattr(response, "usage", None)
        prompt_tokens = int(getattr(usage, "input_tokens", 0) or 0) if usage else 0
        completion_tokens = int(getattr(usage, "output_tokens", 0) or 0) if usage else 0
        total_tokens = int(getattr(usage, "total_tokens", prompt_tokens + completion_tokens) or 0) if usage else 0

        return AIResponse(
            text=text,
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
        )
