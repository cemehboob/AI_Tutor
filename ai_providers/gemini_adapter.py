"""Google Gemini free-tier REST adapter (Google AI Studio)."""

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

# Free-tier Flash-class models via Google AI Studio
GEMINI_FREE_MODELS = {
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash-lite",
}


class GeminiAdapter(BaseAIAdapter):
    provider_name = "gemini"
    base_url = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        timeout_seconds: int = 20,
        http_client: httpx.Client | None = None,
    ):
        self.api_key = (api_key or "").strip()
        self.model = (model or "gemini-3.5-flash-lite").strip()
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    def is_configured(self) -> bool:
        return bool(self.api_key and self.model)

    def generate(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise AIProviderError("Gemini API key is not configured.", code="not_configured")

        url = f"{self.base_url}/{self.model}:generateContent"
        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        generation_config: dict = {
            "maxOutputTokens": min(request.max_tokens, 1000),
            "temperature": request.temperature,
        }
        if request.json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload = {
            "systemInstruction": {"parts": [{"text": request.system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": request.user_prompt}]}],
            "generationConfig": generation_config,
        }

        start = time.monotonic()
        try:
            if self._http_client is not None:
                resp = self._http_client.post(
                    url, headers=headers, json=payload, timeout=self.timeout_seconds
                )
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise AITimeoutError("Gemini request timed out.") from exc
        except httpx.HTTPError as exc:
            safe_msg = redact_secrets(str(exc), [self.api_key])
            raise AIProviderError(f"Gemini network error: {safe_msg}", code="network_error", retryable=True) from exc

        latency_ms = int((time.monotonic() - start) * 1000)

        if resp.status_code == 429:
            raise AIRateLimitError("Gemini free-tier rate limit reached (HTTP 429).")
        if resp.status_code in (401, 403):
            raise AIProviderError("Gemini authentication failed.", code="auth_error", retryable=False)
        if resp.status_code >= 500:
            raise AIProviderError(f"Gemini service unavailable (HTTP {resp.status_code}).", code="upstream_5xx", retryable=True)
        if resp.status_code >= 400:
            safe_body = redact_secrets(resp.text[:200], [self.api_key])
            raise AIProviderError(f"Gemini request error (HTTP {resp.status_code}): {safe_body}", code="bad_request")

        try:
            data = resp.json()
            candidates = data.get("candidates", [])
            parts = candidates[0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)
            if not text.strip():
                raise ValueError("Empty text returned.")
            usage = data.get("usageMetadata", {})
        except Exception as exc:
            raise AIProviderError("Gemini returned an invalid response structure.", code="invalid_output") from exc

        prompt_toks = int(usage.get("promptTokenCount", 0))
        comp_toks = int(usage.get("candidatesTokenCount", 0))
        total_toks = int(usage.get("totalTokenCount", prompt_toks + comp_toks))

        return AIResponse(
            text=text.strip(),
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=prompt_toks,
            completion_tokens=comp_toks,
            total_tokens=total_toks,
            latency_ms=latency_ms,
        )
