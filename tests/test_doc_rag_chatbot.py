"""Tests for the 'Tutor' FAISS Documentation RAG Help Chatbot."""

from __future__ import annotations

from ai_providers.base import AIRequest, AIResponse, BaseAIAdapter
from ai_providers.provider_manager import AIProviderManager
from services.doc_rag_service import DocumentationFAISSIndex, TutorHelpChatbotService


class _MockHelpAdapter(BaseAIAdapter):
    provider_name = "groq"
    model = "openai/gpt-oss-20b"

    def is_configured(self) -> bool:
        return True

    def generate(self, request: AIRequest) -> AIResponse:
        assert "<DOCUMENTATION_CONTEXT>" in request.user_prompt
        return AIResponse(
            text="Open Subjects & Lessons, select Foundational Mathematics, and click Mathematics Question Solver.",
            provider=self.provider_name,
            model=self.model,
            total_tokens=45,
        )


def test_faiss_documentation_index_loads_all_docs_and_retrieves_accurately():
    idx = DocumentationFAISSIndex()
    assert idx.index_backend == "faiss"
    assert len(idx.doc_files) >= 12
    assert len(idx.chunks) >= 30
    assert idx.embedding_dim > 0

    # Student query: Educational Simulation Studio
    sim_hits = idx.search("How do I use the Educational Simulation Studio and download offline HTML?", top_k=3)
    assert len(sim_hits) == 3
    assert any("simulation" in (h.chunk.section + " " + h.chunk.text).lower() for h in sim_hits)

    # Admin query: Nightly 00:00 Quiz Job & Approval Queue
    admin_hits = idx.search("How do admins approve nightly 00:00 quiz batches in Approval Queue?", top_k=3)
    assert len(admin_hits) == 3
    assert any("approval" in (h.chunk.section + " " + h.chunk.text).lower() for h in admin_hits)


def test_tutor_help_chatbot_answers_with_ai_and_offline_faiss_fallback():
    idx = DocumentationFAISSIndex()

    # 1. With free-tier AI provider
    mgr = AIProviderManager(adapters={"groq": _MockHelpAdapter()})
    bot = TutorHelpChatbotService(doc_index=idx, provider_manager=mgr)
    reply = bot.ask("u-help", "How does the Mathematics Question Solver work?", language="en")
    assert reply.is_fallback is False
    assert reply.index_backend == "faiss"
    assert "Mathematics Question Solver" in reply.answer_text
    assert len(reply.sources) >= 1

    # 2. Offline / no AI provider fallback -> still answers directly from FAISS docs
    bot_offline = TutorHelpChatbotService(doc_index=idx, provider_manager=None)
    off_reply = bot_offline.ask("u-help", "How does the daily study timer change colors?", language="en")
    assert off_reply.is_fallback is True
    assert off_reply.provider == "faiss_docs_direct"
    assert off_reply.index_backend == "faiss"
    assert len(off_reply.answer_text) > 20
