"""Genuine Progress Dashboard & Knowledge and Skills Map data service.

NEVER fabricates progress, hardcoded achievements, or invented learner activity.
"""

from __future__ import annotations

from typing import Any

from database.repository import LocalSQLiteRepository
from services.curriculum_service import CurriculumService


class ProgressService:
    """Computes genuine persisted progress summaries and Knowledge Map nodes/edges."""

    def __init__(self, repo: LocalSQLiteRepository, curriculum_service: CurriculumService):
        self.repo = repo
        self.curriculum_service = curriculum_service

    def get_dashboard_summary(self, actor_user_id: str) -> dict[str, Any]:
        mastery_rows = self.repo.list_topic_mastery(actor_user_id)
        attempts = self.repo.list_assessment_attempts(actor_user_id)
        history = self.repo.list_history(actor_user_id, limit=100)
        bookmarks = self.repo.list_bookmarks(actor_user_id)

        mastered_count = sum(1 for m in mastery_rows if m["status"] == "mastered")
        developing_count = sum(1 for m in mastery_rows if m["status"] == "developing")
        revision_count = sum(1 for m in mastery_rows if m["status"] == "needs_revision")

        obj_scores = [float(a["objective_percentage"]) for a in attempts if float(a.get("objective_possible", 0)) > 0]
        avg_objective_pct = round(sum(obj_scores) / len(obj_scores), 1) if obj_scores else None

        return {
            "topics_studied": len(mastery_rows),
            "mastered_count": mastered_count,
            "developing_count": developing_count,
            "needs_revision_count": revision_count,
            "assessments_completed": len(attempts),
            "average_objective_pct": avg_objective_pct,
            "bookmarks_count": len(bookmarks),
            "recent_history": history[:20],
            "attempts": attempts,
            "mastery_rows": mastery_rows,
        }

    def build_knowledge_map(self, actor_user_id: str | None, subject_id: str) -> dict[str, Any]:
        """Build hierarchical Knowledge and Skills Map nodes & prerequisite edges."""
        topics = self.curriculum_service.list_all_topics(subject_id=subject_id, include_unpublished=False)
        mastery_map = (
            {m["topic_id"]: m for m in self.repo.list_topic_mastery(actor_user_id)}
            if actor_user_id
            else {}
        )

        nodes: list[dict[str, Any]] = []
        edges: list[tuple[str, str]] = []

        for idx, topic in enumerate(topics):
            tid = topic["id"]
            m = mastery_map.get(tid)
            status = m["status"] if m else "not_started"
            prereqs = topic.get("prerequisites", [])
            prereq_statuses = [
                {
                    "topic_id": pid,
                    "status": mastery_map.get(pid, {}).get("status", "not_started"),
                }
                for pid in prereqs
            ]
            prereqs_met = all(ps["status"] in ("developing", "mastered") for ps in prereq_statuses)

            nodes.append(
                {
                    "id": tid,
                    "index": idx,
                    "title_en": topic["title_en"],
                    "title_ur": topic["title_ur"],
                    "chapter_en": topic.get("chapter_title_en", ""),
                    "chapter_ur": topic.get("chapter_title_ur", ""),
                    "difficulty": topic.get("difficulty", "beginner"),
                    "status": status,
                    "mastery_score": float(m["mastery_score"]) if m else 0.0,
                    "attempts_count": int(m["attempts_count"]) if m else 0,
                    "last_studied_at": m.get("last_studied_at") if m else None,
                    "recommended_next_action": m.get("recommended_next_action", "Start lesson") if m else "Start lesson",
                    "prerequisites": prereqs,
                    "prereqs_met": prereqs_met,
                }
            )
            for pid in prereqs:
                edges.append((pid, tid))

        return {"subject_id": subject_id, "nodes": nodes, "edges": edges}
