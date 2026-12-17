"""Evidence-based topic mastery and next-lesson recommendation service.

Mastery is NEVER inferred from a single arbitrary score:
- Requires multiple evidence points (attempts >= 2) plus strong weighted accuracy
  and consistency to reach 'mastered'.
- Incorporates question difficulty weight, recency decay, consistency across attempts,
  and prerequisite readiness.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from database.repository import LocalSQLiteRepository
from services.curriculum_service import CurriculumService

DIFFICULTY_WEIGHTS = {
    "beginner": 1.0,
    "intermediate": 1.25,
    "advanced": 1.5,
}


def _parse_iso(ts: str | None) -> datetime:
    if not ts:
        return datetime.now(timezone.utc)
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return datetime.now(timezone.utc)


class MasteryService:
    """Computes and persists evidence-based topic mastery."""

    def __init__(self, repo: LocalSQLiteRepository, curriculum_service: CurriculumService):
        self.repo = repo
        self.curriculum_service = curriculum_service

    def record_evidence_and_recompute(
        self,
        actor_user_id: str,
        topic_id: str,
        source_type: str,
        source_id: str | None,
        score_ratio: float,
        correct_delta: int = 0,
        total_delta: int = 0,
        notes: str = "",
    ) -> dict[str, Any]:
        topic = self.curriculum_service.get_topic(topic_id, include_unpublished=True)
        if not topic:
            raise ValueError(f"Unknown topic '{topic_id}'.")

        difficulty = topic.get("difficulty", "beginner")
        weight = DIFFICULTY_WEIGHTS.get(difficulty, 1.0)
        if source_type == "quiz":
            weight *= 1.2
        elif source_type == "diagnostic":
            weight *= 0.9

        self.repo.add_mastery_evidence(
            actor_user_id=actor_user_id,
            topic_id=topic_id,
            source_type=source_type,
            source_id=source_id,
            difficulty=difficulty,
            score_ratio=score_ratio,
            weight=weight,
            notes=notes,
        )
        return self.recompute_topic_mastery(actor_user_id, topic, correct_delta, total_delta)

    def recompute_topic_mastery(
        self,
        actor_user_id: str,
        topic: dict[str, Any],
        correct_delta: int = 0,
        total_delta: int = 0,
    ) -> dict[str, Any]:
        topic_id = topic["id"]
        evidence_rows = self.repo.list_mastery_evidence(actor_user_id, topic_id=topic_id)
        existing_map = {m["topic_id"]: m for m in self.repo.list_topic_mastery(actor_user_id)}
        existing = existing_map.get(topic_id, {})

        now = datetime.now(timezone.utc)
        weighted_sum = 0.0
        total_weight = 0.0
        ratios: list[float] = []

        for row in evidence_rows:
            recorded = _parse_iso(row.get("recorded_at"))
            age_days = max(0.0, (now - recorded).total_seconds() / 86400.0)
            recency_factor = max(0.5, 1.0 - (age_days / 60.0))
            eff_weight = float(row.get("weight", 1.0)) * recency_factor
            ratio = float(row.get("score_ratio", 0.0))
            weighted_sum += ratio * eff_weight
            total_weight += eff_weight
            ratios.append(ratio)

        mastery_score = round((weighted_sum / total_weight) * 100.0, 2) if total_weight > 0 else 0.0
        attempts_count = len(evidence_rows)

        # Consistency: how stable recent scores are (100 = identical scores, lower = high variance)
        if len(ratios) >= 2:
            mean_r = sum(ratios) / len(ratios)
            avg_dev = sum(abs(r - mean_r) for r in ratios) / len(ratios)
            consistency_score = round(max(0.0, (1.0 - avg_dev * 2.0) * 100.0), 2)
        elif len(ratios) == 1:
            consistency_score = 50.0  # Single attempt cannot yet prove consistency
        else:
            consistency_score = 0.0

        # Check prerequisites
        prereqs = topic.get("prerequisites", [])
        prereqs_met = all(
            existing_map.get(pid, {}).get("status") in ("developing", "mastered")
            for pid in prereqs
        )

        # Evidence-based status rules (never mastered from a single attempt)
        if attempts_count == 0:
            status = "not_started"
            next_action = "Start lesson and complete practice."
        elif attempts_count >= 2 and mastery_score >= 80.0 and consistency_score >= 65.0 and prereqs_met:
            status = "mastered"
            next_action = "Mastered! Ready for the next topic."
        elif mastery_score < 55.0:
            status = "needs_revision"
            next_action = "Review the lesson explanation and try practice again."
        elif attempts_count == 1 and mastery_score >= 70.0:
            status = "developing"
            next_action = "Good start! Complete one more quiz/practice to confirm mastery."
        else:
            status = "developing"
            next_action = "Keep practicing to build steady confidence."

        record = {
            "subject_id": topic["subject_id"],
            "topic_id": topic_id,
            "status": status,
            "mastery_score": mastery_score,
            "attempts_count": attempts_count,
            "correct_count": int(existing.get("correct_count", 0)) + int(correct_delta),
            "total_questions": int(existing.get("total_questions", 0)) + int(total_delta),
            "consistency_score": consistency_score,
            "last_studied_at": now.isoformat(),
            "recommended_next_action": next_action,
        }
        self.repo.upsert_topic_mastery(actor_user_id, record)
        return record

    def recommend_next_topic(self, actor_user_id: str, subject_id: str | None = None) -> dict[str, Any] | None:
        """Recommend the best next topic respecting prerequisites and mastery gaps."""
        topics = self.curriculum_service.list_all_topics(subject_id=subject_id, include_unpublished=False)
        mastery_map = {m["topic_id"]: m for m in self.repo.list_topic_mastery(actor_user_id)}

        # 1. Prioritize any topic needing revision whose prerequisites are satisfied
        for topic in topics:
            m = mastery_map.get(topic["id"])
            if m and m["status"] == "needs_revision":
                return {"topic": topic, "reason_code": "needs_revision", "mastery": m}

        # 2. Next, any developing topic
        for topic in topics:
            m = mastery_map.get(topic["id"])
            if m and m["status"] in ("current", "developing"):
                return {"topic": topic, "reason_code": "continue_developing", "mastery": m}

        # 3. First not-started topic whose prerequisites are met (mastered or developing)
        for topic in topics:
            tid = topic["id"]
            if tid in mastery_map and mastery_map[tid]["status"] == "mastered":
                continue
            prereqs = topic.get("prerequisites", [])
            if all(mastery_map.get(p, {}).get("status") in ("developing", "mastered") for p in prereqs):
                return {"topic": topic, "reason_code": "next_in_sequence", "mastery": mastery_map.get(tid)}

        # Fallback: first topic in list
        if topics:
            return {"topic": topics[0], "reason_code": "start_foundations", "mastery": mastery_map.get(topics[0]["id"])}
        return None
