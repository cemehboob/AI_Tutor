"""Base interface and data structures for free-tier AI provider adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class AIProviderError(Exception):
    """Base error for AI provider calls."""

    def __init__(self, message: str, code: str = "provider_error", retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class AIQuotaExhaustedError(AIProviderError):
    """Raised when free-tier quota or local rate limit is reached."""

    def __init__(self, message: str = "Free AI quota exhausted."):
        super().__init__(message, code="quota_exhausted", retryable=False)


class AIRateLimitError(AIProviderError):
    """Raised on HTTP 429 or per-minute limit."""

    def __init__(self, message: str = "Rate limit reached."):
        super().__init__(message, code="rate_limited", retryable=True)


class AITimeoutError(AIProviderError):
    """Raised when a provider request times out."""

    def __init__(self, message: str = "Provider request timed out."):
        super().__init__(message, code="timeout", retryable=True)


@dataclass
class AIRequest:
    system_prompt: str
    user_prompt: str
    max_tokens: int = 600
    temperature: float = 0.3
    json_mode: bool = False
    feature: str = "tutor"


@dataclass
class AIResponse:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    raw_metadata: dict = field(default_factory=dict)


class BaseAIAdapter(ABC):
    """Abstract adapter for a single free-tier AI provider."""

    provider_name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if credentials and free-tier model are configured."""

    @abstractmethod
    def generate(self, request: AIRequest) -> AIResponse:
        """Execute a bounded completion request against the free-tier endpoint."""
