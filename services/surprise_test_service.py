"""Skill-, Age-, and Today's-Study-Adaptive AI Surprise Test Service.

Supports 3 test formats tailored to today's studied topics, subjects, and age:
- 'quiz': Objective MCQ / True-False quiz (deterministic scoring)
- 'written': Open-ended written test (advisory AI rubric feedback + model explanation)
- 'reading': Reading comprehension passage from today's studied lessons + questions
"""

from __future__ import annotations

import copy
import random
from datetime import datetime, timezone
from typing import Any

from services.curriculum_service import CurriculumService


class SurpriseTestService:
    """Builds personalized surprise tests grounded in today's study, age, subjects, and mastery."""

    def __init__(self, repo: Any, curriculum_service: CurriculumService):
        self.repo = repo
        self.curriculum_service = curriculum_service

    def _get_today_studied_topic_ids(self, actor_user_id: str) -> list[str]:
        today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        history = self.repo.list_history(actor_user_id, limit=60)
        topic_ids: list[str] = []
        for h in history:
            if str(h.get("created_at", "")).startswith(today_prefix) and h.get("topic_id"):
                if h["topic_id"] not in topic_ids:
                    topic_ids.append(h["topic_id"])
        return topic_ids

    def count_consecutive_missed(self, actor_user_id: str) -> int:
        """Count how many AI Surprise Tests the learner missed consecutively since their last completed one."""
        history = self.repo.list_history(actor_user_id, limit=60)
        missed = 0
        for h in history:
            meta = h.get("metadata") or {}
            ev_type = str(meta.get("type") or "")
            if ev_type == "surprise_missed":
                missed += 1
            elif ev_type.startswith("surprise_"):
                break
        return missed

    def record_missed_surprise_test(self, actor_user_id: str) -> int:
        """Record a missed/skipped AI Surprise Test and return the updated consecutive missed count."""
        self.repo.record_history(
            actor_user_id,
            None,
            None,
            "quiz_completed",
            "ai_led",
            {"type": "surprise_missed"},
        )
        return self.count_consecutive_missed(actor_user_id)

    def build_surprise_test(
        self,
        actor_user_id: str,
        count: int = 5,
        attempt_nonce: str = "",
        test_format: str = "auto",
    ) -> dict[str, Any]:
        bundle = self.repo.get_profile_bundle(actor_user_id, actor_user_id)
        sp = bundle.get("student_profile", {})
        prefs = bundle.get("preferences", {})
        age_range = sp.get("age_range") or "10-13"
        selected_subjects = list(prefs.get("subjects_of_interest") or ["math", "english", "urdu"])

        today_topic_ids = set(self._get_today_studied_topic_ids(actor_user_id))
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

        if test_format not in ("mcq", "quiz", "written", "reading"):
            test_format = rng.choice(["mcq", "quiz", "written", "reading"])

        # Collect candidate topics prioritized by:
        # Tier 0: Studied today | Tier 1: needs_revision | Tier 2: developing | Tier 3: age-matched in selected subjects
        t0_topics, t1_topics, t2_topics, t3_topics = [], [], [], []
        for sid in selected_subjects:
            for topic in self.curriculum_service.list_all_topics(subject_id=sid, include_unpublished=False):
                tid = topic["id"]
                status = mastery_map.get(tid, {}).get("status", "not_started")
                if tid in today_topic_ids:
                    t0_topics.append(topic)
                elif status == "needs_revision":
                    t1_topics.append(topic)
                elif status in ("developing", "current"):
                    t2_topics.append(topic)
                elif topic.get("difficulty", "beginner") in preferred_diffs:
                    t3_topics.append(topic)

        for b in (t0_topics, t1_topics, t2_topics, t3_topics):
            rng.shuffle(b)

        ordered_topics = t0_topics + t1_topics + t2_topics + t3_topics
        if not ordered_topics:
            ordered_topics = self.curriculum_service.list_all_topics(include_unpublished=False)[:count]

        questions: list[dict[str, Any]] = []
        reading_passage: dict[str, str] | None = None

        if test_format == "written":
            # Build open-ended written questions grounded in today's/selected topics
            for topic in ordered_topics[: min(3, count)]:
                short_qs = [q for q in topic.get("questions", []) if q["question_type"] == "short_answer"]
                if short_qs:
                    q_copy = copy.deepcopy(short_qs[0])
                    q_copy["subject_id"] = topic["subject_id"]
                    q_copy["topic_id"] = topic["id"]
                    questions.append(q_copy)
                else:
                    questions.append(
                        {
                            "id": f"surp_written_{topic['id']}",
                            "subject_id": topic["subject_id"],
                            "topic_id": topic["id"],
                            "question_type": "short_answer",
                            "difficulty": topic.get("difficulty", "beginner"),
                            "prompt_en": f"In your own words, explain the main idea of '{topic['title_en']}' and give one everyday example.",
                            "prompt_ur": f"اپنے الفاظ میں سبق '{topic['title_ur']}' کا مرکزی خیال بیان کریں اور ایک روزمرہ مثال دیں۔",
                            "options": [],
                            "correct_answer": None,
                            "explanation_en": topic.get("explanation_en", ""),
                            "explanation_ur": topic.get("explanation_ur", ""),
                            "rubric": {
                                "criteria": ["Accurately explains the core concept", "Provides a relevant example"],
                                "max_score": 2.0,
                            },
                            "points": 2.0,
                        }
                    )
        elif test_format == "reading":
            # Build a Reading Test using a studied topic's explanation as passage + comprehension questions
            focus_topic = ordered_topics[0]
            reading_passage = {
                "subject_id": focus_topic["subject_id"],
                "title_en": focus_topic["title_en"],
                "title_ur": focus_topic["title_ur"],
                "body_en": focus_topic.get("explanation_en", ""),
                "body_ur": focus_topic.get("explanation_ur", ""),
            }
            for topic in ordered_topics:
                for q in topic.get("questions", []):
                    if q["question_type"] in ("mcq", "true_false"):
                        q_copy = copy.deepcopy(q)
                        q_copy["subject_id"] = topic["subject_id"]
                        q_copy["topic_id"] = topic["id"]
                        questions.append(q_copy)
                        if len(questions) >= min(3, count):
                            break
                if len(questions) >= min(3, count):
                    break
        elif test_format == "mcq":
            # Pure MCQ format ONLY (no true/false or written mixed in)
            seen_ids: set[str] = set()
            seen_topics: set[str] = set()
            for topic in ordered_topics:
                if topic["id"] in seen_topics:
                    continue
                mcq_qs = [q for q in topic.get("questions", []) if q["question_type"] == "mcq"]
                rng.shuffle(mcq_qs)
                for q in mcq_qs:
                    if q["id"] in seen_ids:
                        continue
                    q_copy = copy.deepcopy(q)
                    q_copy["subject_id"] = topic["subject_id"]
                    q_copy["topic_id"] = topic["id"]
                    questions.append(q_copy)
                    seen_ids.add(q["id"])
                    seen_topics.add(topic["id"])
                    break
                if len(questions) >= count:
                    break
        else:
            # 'quiz' format: True/False & Fill-in-Blank prioritized by today's study & mastery (MCQ fallback only if pool is short)
            seen_ids = set()
            seen_topics = set()
            for q_types in (("true_false", "fill_blank"), ("mcq",)):
                for topic in ordered_topics:
                    if topic["id"] in seen_topics:
                        continue
                    obj_qs = [q for q in topic.get("questions", []) if q["question_type"] in q_types]
                    rng.shuffle(obj_qs)
                    for q in obj_qs:
                        if q["id"] in seen_ids:
                            continue
                        q_copy = copy.deepcopy(q)
                        q_copy["subject_id"] = topic["subject_id"]
                        q_copy["topic_id"] = topic["id"]
                        questions.append(q_copy)
                        seen_ids.add(q["id"])
                        seen_topics.add(topic["id"])
                        break
                    if len(questions) >= count:
                        break
                if len(questions) >= count:
                    break

        return {
            "test_format": test_format,
            "age_range": age_range,
            "based_on_today_study": bool(today_topic_ids),
            "subjects_covered": sorted({q["subject_id"] for q in questions}),
            "reading_passage": reading_passage,
            "questions": questions,
        }

    @staticmethod
    def compute_improvement_stats(attempts: list[dict[str, Any]]) -> dict[str, Any]:
        """Compute genuine score improvement metrics across tests & quizzes."""
        scored = [a for a in reversed(attempts) if float(a.get("objective_possible", 0)) > 0]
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
