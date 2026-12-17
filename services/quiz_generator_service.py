"""Nightly (00:00) & Manual Quiz/Practice Generator with Per-Subject Approval Workflow.

Respects:
1. Admin job mode ('automatic' vs 'manual'): scheduled 00:00 runs skip when mode == 'manual'.
2. Per-subject policy:
   - require_admin_approval == True  -> saved with status='in_review' (NOT published until admin approves)
   - require_admin_approval == False -> auto-published with status='published'
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from services.curriculum_service import CurriculumService


class QuizGeneratorService:
    """Generates daily bilingual quiz & practice batches per subject."""

    def __init__(self, repo: Any, curriculum_service: CurriculumService):
        self.repo = repo
        self.curriculum_service = curriculum_service

    def _build_practice_and_quiz_items(self, topic: dict[str, Any], batch_type: str) -> list[dict[str, Any]]:
        """Generate grounded bilingual practice/quiz questions derived from published topic content."""
        today_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
        base_qs = [q for q in topic.get("questions", []) if q["question_type"] in ("mcq", "true_false")]
        generated: list[dict[str, Any]] = []

        # Create fresh versioned practice/quiz variants grounded in the topic's verified questions & objectives
        for idx, q in enumerate(base_qs[:2], start=1):
            generated.append(
                {
                    "id": f"gen_{batch_type}_{topic['id']}_{today_tag}_{idx}_{uuid.uuid4().hex[:6]}",
                    "topic_id": topic["id"],
                    "question_type": q["question_type"],
                    "difficulty": q.get("difficulty", "beginner"),
                    "prompt_en": f"[{batch_type.title()} {today_tag}] {q['prompt_en']}",
                    "prompt_ur": f"[{('مشق' if batch_type == 'practice' else 'کوئز')} {today_tag}] {q['prompt_ur']}",
                    "options": q.get("options", []),
                    "correct_answer": q.get("correct_answer"),
                    "explanation_en": q.get("explanation_en", ""),
                    "explanation_ur": q.get("explanation_ur", ""),
                    "points": q.get("points", 1.0),
                }
            )

        if not generated:
            generated.append(
                {
                    "id": f"gen_{batch_type}_{topic['id']}_{today_tag}_{uuid.uuid4().hex[:6]}",
                    "topic_id": topic["id"],
                    "question_type": "true_false",
                    "difficulty": topic.get("difficulty", "beginner"),
                    "prompt_en": f"True or False: Reviewing '{topic['title_en']}' helps build foundational understanding.",
                    "prompt_ur": f"درست یا غلط: '{topic['title_ur']}' کی دہرائی بنیادی سمجھ کو مضبوط بناتی ہے۔",
                    "options": [
                        {"key": "TRUE", "en": "True", "ur": "درست"},
                        {"key": "FALSE", "en": "False", "ur": "غلط"},
                    ],
                    "correct_answer": "TRUE",
                    "explanation_en": topic.get("explanation_en", "")[:160],
                    "explanation_ur": topic.get("explanation_ur", "")[:160],
                    "points": 1.0,
                }
            )
        return generated

    def run_generation_job(
        self,
        actor_user_id: str | None,
        actor_role: str,
        trigger_mode: str = "manual",
    ) -> dict[str, Any]:
        """Execute quiz & practice generation for all enabled subjects.

        If trigger_mode == 'automatic_00h' and admin set mode == 'manual', exits without generating.
        """
        if trigger_mode not in ("automatic_00h", "manual"):
            raise ValueError("trigger_mode must be 'automatic_00h' or 'manual'.")

        job_cfg = self.repo.get_nightly_job_config()
        if trigger_mode == "automatic_00h" and job_cfg.get("mode") != "automatic":
            return {
                "ran": False,
                "reason": "Nightly job is set to manual mode by administrator.",
                "created_in_review": 0,
                "created_published": 0,
                "batches": [],
            }

        policies = {p["subject_id"]: p for p in self.repo.list_subject_generation_policies()}
        subjects = self.curriculum_service.list_subjects()

        created_in_review = 0
        created_published = 0
        batches: list[dict[str, Any]] = []

        for subj in subjects:
            sid = subj["id"]
            pol = policies.get(sid, {"auto_generate_enabled": True, "require_admin_approval": True})
            if not pol.get("auto_generate_enabled", True):
                continue

            topics = self.curriculum_service.list_all_topics(subject_id=sid, include_unpublished=False)
            if not topics:
                continue

            # Pick a topic deterministically rotated by day-of-year so nightly runs cover different topics
            day_idx = datetime.now(timezone.utc).timetuple().tm_yday
            topic = topics[day_idx % len(topics)]

            status = "in_review" if pol.get("require_admin_approval", True) else "published"
            for batch_type in ("practice", "quiz"):
                items = self._build_practice_and_quiz_items(topic, batch_type)
                batch = self.repo.create_generated_quiz_batch(
                    actor_user_id=actor_user_id,
                    actor_role=actor_role,
                    subject_id=sid,
                    topic_id=topic["id"],
                    batch_type=batch_type,
                    trigger_mode=trigger_mode,
                    status=status,
                    questions=items,
                )
                batches.append(batch)
                if status == "in_review":
                    created_in_review += 1
                else:
                    created_published += 1

        self.repo.update_nightly_job_config(
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            mode=job_cfg.get("mode", "automatic"),
            last_run_at=datetime.now(timezone.utc).isoformat(),
        )
        return {
            "ran": True,
            "reason": "completed",
            "created_in_review": created_in_review,
            "created_published": created_published,
            "batches": batches,
        }
