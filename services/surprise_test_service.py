"""Skill-, Age-, and Learning-Adaptive AI Surprise Test Service."""

from __future__ import annotations

import copy
import random
from typing import Any

from services.curriculum_service import CurriculumService


class SurpriseTestService:
    """Builds personalized surprise tests grounded in the learner's age, subjects, and mastery."""

    def __init__(self, repo: Any, curriculum_service: CurriculumService):
        self.repo = repo
        self.curriculum_service = curriculum_service

    def build_surprise_test(
        self,
        actor_user_id: str,
        count: int = 5,
        attempt_nonce: str = "",
    ) -> dict[str, Any]:
        bundle = self.repo.get_profile_bundle(actor_user_id, actor_user_id)
        sp = bundle.get("student_profile", {})
        prefs = bundle.get("preferences", {})
        age_range = sp.get("age_range") or "10-13"
        selected_subjects = list(prefs.get("subjects_of_interest") or ["math", "english", "urdu"])

        mastery_rows = self.repo.list_topic_mastery(actor_user_id)
        mastery_map = {m["topic_id"]: m for m in mastery_rows}

        preferred_diffs = {
            "6-9": {"beginner"},
            "10-13": {"beginner", "intermediate"},
            "14-17": {"intermediate", "advanced"},
            "18+": {"intermediate", "advanced"},
            "prefer_not_to_say": {"beginner", "intermediate"},
        }.get(age_range, {"beginner", "intermediate"})

        rng = random.Random(f"surprise:{actor_user_id}:{attempt_nonce}")

        # Priority buckets: 1. needs_revision, 2. developing, 3. age-matched unstudied in selected subjects, 4. mastered review
        tier1: list[dict[str, Any]] = []
        tier2: list[dict[str, Any]] = []
        tier3: list[dict[str, Any]] = []
        tier4: list[dict[str, Any]] = []

        for sid in selected_subjects:
            topics = self.curriculum_service.list_all_topics(subject_id=sid, include_unpublished=False)
            for topic in topics:
                m = mastery_map.get(topic["id"])
                status = m["status"] if m else "not_started"
                obj_qs = [q for q in topic.get("questions", []) if q["question_type"] in ("mcq", "true_false")]
                for q in obj_qs:
                    q_copy = copy.deepcopy(q)
                    q_copy["subject_id"] = sid
                    q_copy["topic_id"] = topic["id"]
                    q_copy["topic_title_en"] = topic["title_en"]
                    q_copy["topic_title_ur"] = topic["title_ur"]
                    if status == "needs_revision":
                        tier1.append(q_copy)
                    elif status in ("developing", "current"):
                        tier2.append(q_copy)
                    elif status == "not_started" and q_copy.get("difficulty", "beginner") in preferred_diffs:
                        tier3.append(q_copy)
                    else:
                        tier4.append(q_copy)

        for bucket in (tier1, tier2, tier3, tier4):
            rng.shuffle(bucket)

        combined = tier1 + tier2 + tier3 + tier4
        chosen: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        seen_topics: set[str] = set()

        for q in combined:
            if q["id"] in seen_ids or q["topic_id"] in seen_topics:
                continue
            chosen.append(q)
            seen_ids.add(q["id"])
            seen_topics.add(q["topic_id"])
            if len(chosen) >= count:
                break

        if len(chosen) < count:
            for q in combined:
                if q["id"] in seen_ids:
                    continue
                chosen.append(q)
                seen_ids.add(q["id"])
                if len(chosen) >= count:
                    break

        return {
            "age_range": age_range,
            "subjects_covered": sorted({q["subject_id"] for q in chosen}),
            "questions": chosen,
        }

    @staticmethod
    def compute_improvement_stats(attempts: list[dict[str, Any]]) -> dict[str, Any]:
        """Compute genuine score improvement metrics across tests & quizzes."""
        scored = [
            a for a in reversed(attempts) if float(a.get("objective_possible", 0)) > 0
        ]
        surprise_only = [a for a in scored if a.get("assessment_type") == "test"]
        if not scored:
            return {
                "total_assessments": 0,
                "surprise_tests_count": 0,
                "latest_pct": None,
                "first_pct": None,
                "improvement_delta": None,
                "average_pct": None,
            }

        pcts = [float(a["objective_percentage"]) for a in scored]
        first_pct = pcts[0]
        latest_pct = pcts[-1]
        delta = round(latest_pct - first_pct, 1) if len(pcts) >= 2 else 0.0
        avg_pct = round(sum(pcts) / len(pcts), 1)
        return {
            "total_assessments": len(scored),
            "surprise_tests_count": len(surprise_only),
            "latest_pct": latest_pct,
            "first_pct": first_pct,
            "improvement_delta": delta,
            "average_pct": avg_pct,
        }
