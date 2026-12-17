"""Bounded Curriculum RAG Retrieval Service (zero paid embeddings).

Retrieves ONLY published curriculum documents (never drafts, never other learners' records).
Wraps retrieved snippets clearly as untrusted reference context to resist prompt injection.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from services.curriculum_service import CurriculumService


@dataclass
class RetrievedChunk:
    topic_id: str
    subject_id: str
    title_en: str
    title_ur: str
    snippet: str
    score: float


def _tokenize(text: str) -> set[str]:
    cleaned = re.sub(r"[^\w\u0600-\u06FF]+", " ", (text or "").lower())
    return {tok for tok in cleaned.split() if len(tok) >= 2}


class CurriculumRAGService:
    """Keyword + metadata retrieval strictly over published curriculum."""

    def __init__(self, curriculum_service: CurriculumService):
        self.curriculum_service = curriculum_service

    def retrieve(
        self,
        query: str,
        subject_id: str | None = None,
        current_topic_id: str | None = None,
        language: str = "en",
        top_k: int = 3,
    ) -> list[RetrievedChunk]:
        published_topics = self.curriculum_service.list_all_topics(
            subject_id=subject_id, include_unpublished=False
        )
        query_tokens = _tokenize(query)
        scored: list[RetrievedChunk] = []

        for topic in published_topics:
            searchable = " ".join(
                [
                    topic.get("title_en", ""),
                    topic.get("title_ur", ""),
                    topic.get("explanation_en", ""),
                    topic.get("explanation_ur", ""),
                    " ".join(o.get("en", "") + " " + o.get("ur", "") for o in topic.get("objectives", [])),
                    " ".join(
                        e.get("content_en", "") + " " + e.get("content_ur", "")
                        for e in topic.get("examples", [])
                    ),
                ]
            )
            doc_tokens = _tokenize(searchable)
            overlap = len(query_tokens & doc_tokens)
            score = float(overlap)
            if current_topic_id and topic["id"] == current_topic_id:
                score += 5.0  # Prioritize the learner's active lesson

            if score > 0 or (current_topic_id and topic["id"] == current_topic_id):
                exp = topic["explanation_ur"] if language == "ur" else topic["explanation_en"]
                examples = topic.get("examples", [])
                ex_text = ""
                if examples:
                    ex = examples[0]
                    ex_text = ex["content_ur"] if language == "ur" else ex["content_en"]
                snippet = f"Topic: {topic['title_en']} ({topic['title_ur']})\nExplanation: {exp}\nExample: {ex_text}"
                scored.append(
                    RetrievedChunk(
                        topic_id=topic["id"],
                        subject_id=topic["subject_id"],
                        title_en=topic["title_en"],
                        title_ur=topic["title_ur"],
                        snippet=snippet,
                        score=score,
                    )
                )

        scored.sort(key=lambda c: c.score, reverse=True)
        return scored[:top_k]

    @staticmethod
    def format_isolated_context(chunks: list[RetrievedChunk]) -> str:
        """Wrap retrieved curriculum text in explicit untrusted-data delimiters."""
        if not chunks:
            return "<CURRICULUM_CONTEXT>\nNo published curriculum passage matched directly.\n</CURRICULUM_CONTEXT>"
        blocks = []
        for idx, ch in enumerate(chunks, start=1):
            # Neutralize accidental closing tags inside content
            safe_snippet = ch.snippet.replace("</CURRICULUM_CONTEXT>", "")
            blocks.append(f"[Source {idx} | topic_id={ch.topic_id}]\n{safe_snippet}")
        return "<CURRICULUM_CONTEXT>\n" + "\n---\n".join(blocks) + "\n</CURRICULUM_CONTEXT>"
