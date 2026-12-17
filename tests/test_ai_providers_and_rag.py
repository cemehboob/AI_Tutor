"""Tests for free-only AI providers, fallback, quota exhaustion, timeouts, secret redaction, and RAG."""

from __future__ import annotations

import pytest

from ai_providers.base import (
    AIProviderError,
    AIQuotaExhaustedError,
    AIRateLimitError,
    AIRequest,
    AIResponse,
    AITimeoutError,
    BaseAIAdapter,
)
from ai_providers.provider_manager import AIProviderManager, QuotaPolicy
from config import redact_secrets
from services.ai_orchestrator import AIOrchestrator
from services.curriculum_service import CurriculumService
from services.rag_service import CurriculumRAGService


class MockAdapter(BaseAIAdapter):
    def __init__(self, name: str, configured: bool = True, behavior: str = "ok", reply: str = "Hello"):
        self.provider_name = name
        self.model = f"{name}-free-model"
        self._configured = configured
        self._behavior = behavior
        self._reply = reply

    def is_configured(self) -> bool:
        return self._configured

    def generate(self, request: AIRequest) -> AIResponse:
        if self._behavior == "timeout":
            raise AITimeoutError(f"{self.provider_name} timed out")
        if self._behavior == "rate_limit":
            raise AIRateLimitError(f"{self.provider_name} 429")
        if self._behavior == "error":
            raise AIProviderError(f"{self.provider_name} outage", code="upstream_5xx")
        return AIResponse(text=self._reply, provider=self.provider_name, model=self.model, total_tokens=40)


def test_free_only_fallback_from_groq_to_gemini():
    events = []
    mgr = AIProviderManager(
        adapters={
            "groq": MockAdapter("groq", behavior="timeout"),
            "gemini": MockAdapter("gemini", behavior="ok", reply="Gemini free answer"),
        },
        priority=("groq", "gemini"),
        usage_logger=events.append,
    )
    resp = mgr.generate("user-1", AIRequest(system_prompt="sys", user_prompt="hi"))
    assert resp.provider == "gemini"
    assert resp.text == "Gemini free answer"
    statuses = [e.status for e in events]
    assert "timeout" in statuses
    assert "fallback" in statuses
    assert "success" in statuses


def test_paid_fallback_is_strictly_rejected():
    with pytest.raises(ValueError):
        AIProviderManager(
            adapters={"groq": MockAdapter("groq")},
            quota_policy=QuotaPolicy(allow_paid_fallback=True),
        )


def test_quota_exhaustion_and_graceful_tutor_fallback():
    mgr = AIProviderManager(
        adapters={"groq": MockAdapter("groq", behavior="ok", reply="Hi")},
        quota_policy=QuotaPolicy(max_requests_per_user_per_day=1, max_requests_per_user_per_minute=5),
    )
    # First request succeeds
    r1 = mgr.generate("u-quota", AIRequest(system_prompt="s", user_prompt="q1"))
    assert r1.provider == "groq"

    # Second request hits daily quota
    with pytest.raises(AIQuotaExhaustedError):
        mgr.generate("u-quota", AIRequest(system_prompt="s", user_prompt="q2"))

    # AI Orchestrator handles quota exhaustion gracefully with curriculum fallback
    curr = CurriculumService()
    rag = CurriculumRAGService(curr)
    orch = AIOrchestrator(mgr, rag)
    reply = orch.ask_tutor("u-quota", "What is a fraction?", subject_id="math", current_topic_id="math_frac")
    assert reply.is_fallback is True
    assert reply.quota_exhausted is True
    assert "math_frac" in reply.retrieved_topic_ids


def test_secret_redaction_and_rag_isolation():
    leaked = "Failed request with key gsk_supersecretkey1234567890"
    cleaned = redact_secrets(leaked, ["gsk_supersecretkey1234567890"])
    assert "gsk_supersecretkey1234567890" not in cleaned
    assert "[REDACTED]" in cleaned

    curr = CurriculumService()
    rag = CurriculumRAGService(curr)
    chunks = rag.retrieve("multiplication equal groups", subject_id="math")
    assert len(chunks) >= 1
    isolated = rag.format_isolated_context(chunks)
    assert isolated.startswith("<CURRICULUM_CONTEXT>")
    assert isolated.endswith("</CURRICULUM_CONTEXT>")


def test_out_of_context_question_warns_then_announces_and_answers_on_confirmation():
    curr = CurriculumService()
    rag = CurriculumRAGService(curr)

    # First call: model returns [OUT_OF_CONTEXT]
    mgr_ooc = AIProviderManager(adapters={"groq": MockAdapter("groq", reply="[OUT_OF_CONTEXT]")})
    orch_ooc = AIOrchestrator(mgr_ooc, rag)
    r1 = orch_ooc.ask_tutor("u-ooc", "Who won the cricket world cup?", subject_id="math", current_topic_id="math_pct")
    assert r1.is_out_of_context is True
    assert "not relevant" in r1.answer_text.lower()

    # Second call: learner confirms allow_out_of_context=True -> announces out-of-context & answers
    mgr_ans = AIProviderManager(adapters={"groq": MockAdapter("groq", reply="Cricket is a bat-and-ball sport.")})
    orch_ans = AIOrchestrator(mgr_ans, rag)
    r2 = orch_ans.ask_tutor(
        "u-ooc", "Who won the cricket world cup?", subject_id="math", current_topic_id="math_pct", allow_out_of_context=True
    )
    assert r2.is_out_of_context is False
    assert "out of context" in r2.answer_text.lower()
    assert "Cricket is a bat-and-ball sport." in r2.answer_text


def test_open_context_unclear_subject_or_topic_never_flags_out_of_context():
    curr = CurriculumService()
    rag = CurriculumRAGService(curr)
    captured_requests: list[AIRequest] = []

    class CapturingAdapter(MockAdapter):
        def generate(self, request: AIRequest) -> AIResponse:
            captured_requests.append(request)
            return super().generate(request)

    mgr = AIProviderManager(
        adapters={"groq": CapturingAdapter("groq", reply="Photosynthesis is how plants make food using sunlight.")}
    )
    orch = AIOrchestrator(mgr, rag)
    reply = orch.ask_tutor(
        "u-open",
        "How do plants make their food?",
        subject_id=None,
        current_topic_id=None,
        open_context=True,
    )
    assert reply.is_out_of_context is False
    assert "Photosynthesis" in reply.answer_text
    assert "out of context" not in reply.answer_text.lower()
    assert len(captured_requests) == 1
    assert "Do NOT say the question is out of context" in captured_requests[0].system_prompt


def test_groq_adapter_uses_openai_responses_create_api():
    from types import SimpleNamespace
    from ai_providers.groq_adapter import GroqAdapter

    captured = {}

    class FakeResponses:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                output_text="Fast models help learners get immediate feedback.",
                usage=SimpleNamespace(input_tokens=12, output_tokens=8, total_tokens=20),
            )

    fake_client = SimpleNamespace(responses=FakeResponses())
    adapter = GroqAdapter(api_key="gsk_test_12345678", model="openai/gpt-oss-20b", openai_client=fake_client)
    resp = adapter.generate(AIRequest(system_prompt="Be concise.", user_prompt="Explain fast models"))

    assert adapter.base_url == "https://api.groq.com/openai/v1"
    assert captured["model"] == "openai/gpt-oss-20b"
    assert captured["input"] == "Explain fast models"
    assert resp.text == "Fast models help learners get immediate feedback."
    assert resp.total_tokens == 20
