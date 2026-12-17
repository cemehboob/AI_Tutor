"""Personalized Learning Plan generation, versioning, approval, editing, and rejection."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from database.repository import LocalSQLiteRepository
from services.curriculum_service import CurriculumService


class LearningPlanService:
    """Creates and manages versioned, learner-controlled learning plans."""

    def __init__(self, repo: LocalSQLiteRepository, curriculum_service: CurriculumService):
        self.repo = repo
        self.curriculum_service = curriculum_service

    def propose_plan_from_diagnostic(
        self,
        actor_user_id: str,
        subject_id: str,
        per_topic_scores: dict[str, dict[str, float]] | None = None,
        study_days_per_week: int = 5,
    ) -> dict[str, Any]:
        """Generate a personalized, prerequisite-ordered plan based on diagnostic evidence."""
        topics = self.curriculum_service.list_all_topics(subject_id=subject_id, include_unpublished=False)
        if not topics:
            raise ValueError(f"No published lessons available yet for subject '{subject_id}'.")

        scores = per_topic_scores or {}
        gaps: list[dict[str, Any]] = []
        developing: list[dict[str, Any]] = []
        strengths: list[dict[str, Any]] = []

        for topic in topics:
            tid = topic["id"]
            st = scores.get(tid)
            if not st or st.get("possible", 0) == 0:
                gaps.append(topic)
            else:
                ratio = st["earned"] / st["possible"]
                if ratio < 0.6:
                    gaps.append(topic)
                elif ratio < 0.9:
                    developing.append(topic)
                else:
                    strengths.append(topic)

        # Preserve prerequisite order while prioritizing gaps -> developing -> quick revision for strengths
        ordered_topics = gaps + developing + strengths
        seen: set[str] = set()
        unique_topics: list[dict[str, Any]] = []
        for t in ordered_topics:
            if t["id"] not in seen:
                seen.add(t["id"])
                unique_topics.append(t)

        activities: list[dict[str, Any]] = []
        step_days = max(1, round(7 / max(1, min(7, study_days_per_week))))
        current_date = date.today()

        for topic in unique_topics:
            tid = topic["id"]
            st = scores.get(tid)
            is_strong = bool(st and st.get("possible", 0) > 0 and (st["earned"] / st["possible"]) >= 0.9)

            if is_strong:
                activities.append(
                    {
                        "topic_id": tid,
                        "activity_type": "revision",
                        "recommended_date": current_date.isoformat(),
                        "status": "pending",
                    }
                )
                current_date += timedelta(days=step_days)
            else:
                activities.append(
                    {
                        "topic_id": tid,
                        "activity_type": "lesson",
                        "recommended_date": current_date.isoformat(),
                        "status": "pending",
                    }
                )
                activities.append(
                    {
                        "topic_id": tid,
                        "activity_type": "quiz",
                        "recommended_date": (current_date + timedelta(days=1)).isoformat(),
                        "status": "pending",
                    }
                )
                current_date += timedelta(days=step_days + 1)

        rationale_en = (
            f"Personalized plan based on your diagnostic evidence: "
            f"{len(gaps)} foundational gap(s), {len(developing)} developing topic(s), and {len(strengths)} strength(s). "
            f"You can approve, edit, or reject this plan anytime."
        )
        rationale_ur = (
            f"آپ کے تشخیصی جائزے کی بنیاد پر ذاتی منصوبہ: "
            f"{len(gaps)} بنیادی کمی، {len(developing)} بہتری کی طرف موضوعات، اور {len(strengths)} مضبوط موضوعات۔ "
            f"آپ اس منصوبے کو منظور، تبدیل یا مسترد کر سکتے ہیں۔"
        )

        existing = self.repo.get_learning_plan(actor_user_id, subject_id)
        plan = self.repo.save_learning_plan(
            actor_user_id=actor_user_id,
            subject_id=subject_id,
            status="proposed",
            rationale_en=rationale_en,
            rationale_ur=rationale_ur,
            activities=activities,
            learner_note="Generated from diagnostic assessment.",
            plan_id=existing["id"] if existing else None,
        )
        self.repo.record_history(
            actor_user_id, subject_id, None, "plan_updated", "ai_led", {"action": "proposed", "version": plan["active_version"]}
        )
        return plan

    def decide_plan(
        self,
        actor_user_id: str,
        subject_id: str,
        decision: str,
        edited_activities: list[dict[str, Any]] | None = None,
        learner_note: str = "",
    ) -> dict[str, Any]:
        """Learner approves, edits, or rejects a proposed plan (creating a new version)."""
        if decision not in ("approved", "edited", "rejected"):
            raise ValueError("Decision must be 'approved', 'edited', or 'rejected'.")
        existing = self.repo.get_learning_plan(actor_user_id, subject_id)
        if not existing:
            raise ValueError("No learning plan found for this subject.")

        activities = edited_activities if edited_activities is not None else existing["activities"]
        plan = self.repo.save_learning_plan(
            actor_user_id=actor_user_id,
            subject_id=subject_id,
            status=decision,
            rationale_en=existing["rationale_en"],
            rationale_ur=existing["rationale_ur"],
            activities=activities,
            learner_note=learner_note,
            plan_id=existing["id"],
        )
        self.repo.record_history(
            actor_user_id,
            subject_id,
            None,
            "plan_updated",
            "ai_led",
            {"action": decision, "version": plan["active_version"]},
        )
        return plan

    def propose_multi_subject_plans(
        self,
        actor_user_id: str,
        subject_ids: list[str],
        per_topic_scores: dict[str, dict[str, float]] | None = None,
        study_days_per_week: int = 5,
    ) -> list[dict[str, Any]]:
        """Generate personalized learning plans covering ALL selected populated subjects."""
        plans: list[dict[str, Any]] = []
        for sid in subject_ids:
            subj = self.curriculum_service.get_subject(sid)
            if not subj or subj.get("content_readiness") != "populated":
                continue
            plan = self.propose_plan_from_diagnostic(
                actor_user_id=actor_user_id,
                subject_id=sid,
                per_topic_scores=per_topic_scores,
                study_days_per_week=study_days_per_week,
            )
            plans.append(plan)
        return plans
