"""Personalized Learning Plan generation, versioning, approval, editing, and rejection."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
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
        reuse_plan_id = existing["id"] if (existing and existing.get("status") != "archived") else None
        plan = self.repo.save_learning_plan(
            actor_user_id=actor_user_id,
            subject_id=subject_id,
            status="proposed",
            rationale_en=rationale_en,
            rationale_ur=rationale_ur,
            activities=activities,
            learner_note="Generated from diagnostic assessment.",
            plan_id=reuse_plan_id,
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

    def check_diagnostic_eligibility(self, actor_user_id: str) -> dict[str, Any]:
        """Check whether a student is within the admin-configured diagnostic retake limit."""
        policy = self.repo.get_diagnostic_policy()
        max_attempts = int(policy.get("max_attempts", 2))
        window_days = int(policy.get("window_days", 7))
        now = datetime.now(timezone.utc)
        since = now - timedelta(days=window_days)
        run_timestamps = self.repo.list_diagnostic_run_timestamps(actor_user_id, since.isoformat())
        used = len(run_timestamps)

        if used >= max_attempts and run_timestamps:
            earliest_raw = run_timestamps[0]
            try:
                earliest_dt = datetime.fromisoformat(str(earliest_raw).replace("Z", "+00:00"))
                if earliest_dt.tzinfo is None:
                    earliest_dt = earliest_dt.replace(tzinfo=timezone.utc)
            except ValueError:
                earliest_dt = now
            next_allowed_dt = earliest_dt + timedelta(days=window_days)
            return {
                "allowed": False,
                "used": used,
                "max_attempts": max_attempts,
                "window_days": window_days,
                "next_allowed_at": next_allowed_dt.strftime("%Y-%m-%d %H:%M UTC"),
            }

        return {
            "allowed": True,
            "used": used,
            "max_attempts": max_attempts,
            "window_days": window_days,
            "next_allowed_at": None,
        }

    def check_plan_regeneration_eligibility(self, actor_user_id: str) -> dict[str, Any]:
        """Check whether a student is within the admin-configured plan regeneration limit."""
        policy = self.repo.get_plan_regeneration_policy()
        max_attempts = int(policy.get("max_attempts", 2))
        window_days = int(policy.get("window_days", 7))
        now = datetime.now(timezone.utc)
        since = now - timedelta(days=window_days)
        run_timestamps = self.repo.list_plan_regeneration_timestamps(actor_user_id, since.isoformat())
        used = len(run_timestamps)

        if used >= max_attempts and run_timestamps:
            earliest_raw = run_timestamps[0]
            try:
                earliest_dt = datetime.fromisoformat(str(earliest_raw).replace("Z", "+00:00"))
                if earliest_dt.tzinfo is None:
                    earliest_dt = earliest_dt.replace(tzinfo=timezone.utc)
            except ValueError:
                earliest_dt = now
            next_allowed_dt = earliest_dt + timedelta(days=window_days)
            return {
                "allowed": False,
                "used": used,
                "max_attempts": max_attempts,
                "window_days": window_days,
                "next_allowed_at": next_allowed_dt.strftime("%Y-%m-%d %H:%M UTC"),
            }

        return {
            "allowed": True,
            "used": used,
            "max_attempts": max_attempts,
            "window_days": window_days,
            "next_allowed_at": None,
        }

    def regenerate_subject_plan(
        self,
        actor_user_id: str,
        subject_id: str,
        study_days_per_week: int = 5,
    ) -> dict[str, Any]:
        """Regenerate a subject's plan within admin limits, stamping a stop date on any started/approved plan."""
        elig = self.check_plan_regeneration_eligibility(actor_user_id)
        if not elig["allowed"]:
            raise ValueError(
                f"Plan regeneration limit exhausted ({elig['used']}/{elig['max_attempts']} per {elig['window_days']} day(s)). "
                f"Try again after {elig['next_allowed_at']}."
            )

        existing = self.repo.get_learning_plan(actor_user_id, subject_id)
        stop_date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        stopped_original = False

        if existing and existing.get("status") not in ("archived", "completed"):
            has_started = existing.get("status") == "approved" or any(
                a.get("status") in ("in_progress", "completed") for a in existing.get("activities", [])
            )
            if has_started:
                stop_note = f"Original plan stopped on {stop_date_str} because the learner regenerated a new plan."
                stopped_original = self.repo.archive_subject_plan(actor_user_id, subject_id, stop_note)

        new_plan = self.propose_plan_from_diagnostic(
            actor_user_id=actor_user_id,
            subject_id=subject_id,
            study_days_per_week=study_days_per_week,
        )
        self.repo.record_history(
            actor_user_id,
            subject_id,
            None,
            "plan_updated",
            "ai_led",
            {"action": "regenerated", "stopped_original": stopped_original, "stop_date": stop_date_str},
        )
        return {"plan": new_plan, "stopped_original": stopped_original, "stop_date": stop_date_str}

    def propose_multi_subject_plans(
        self,
        actor_user_id: str,
        subject_ids: list[str],
        per_topic_scores: dict[str, dict[str, float]] | None = None,
        study_days_per_week: int = 5,
        supersede_existing: bool = True,
    ) -> list[dict[str, Any]]:
        """Generate personalized learning plans covering ALL selected populated subjects.

        When `supersede_existing=True` (default on diagnostic retake), stops/archives
        all prior active/approved plans with an explicit re-evaluation note first.
        """
        if supersede_existing:
            reason_note = (
                "Stopped automatically because the user ran the diagnostic assessment again to re-evaluate themselves."
            )
            self.repo.archive_all_active_plans(actor_user_id, reason_note)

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

    def get_open_activity_for_topic(
        self,
        actor_user_id: str,
        subject_id: str,
        topic_id: str,
        activity_types: tuple[str, ...] = ("lesson", "revision"),
    ) -> dict[str, Any] | None:
        """Return the first pending/in_progress plan activity matching (subject, topic, activity_types)."""
        plan = self.repo.get_learning_plan(actor_user_id, subject_id)
        if not plan or plan.get("status") in ("archived", "rejected"):
            return None
        for act in plan.get("activities", []):
            if (
                act.get("topic_id") == topic_id
                and act.get("activity_type") in activity_types
                and act.get("status") in ("pending", "in_progress")
            ):
                return act
        return None

    def mark_matching_activity_completed(
        self,
        actor_user_id: str,
        subject_id: str,
        topic_id: str,
        activity_types: tuple[str, ...] = ("quiz", "practice"),
    ) -> list[str]:
        """Automatically mark matching pending/in_progress plan activities as completed."""
        plan = self.repo.get_learning_plan(actor_user_id, subject_id)
        if not plan or plan.get("status") in ("archived", "rejected"):
            return []
        completed_ids: list[str] = []
        for act in plan.get("activities", []):
            if (
                act.get("topic_id") == topic_id
                and act.get("activity_type") in activity_types
                and act.get("status") in ("pending", "in_progress")
            ):
                self.repo.update_plan_activity_status(actor_user_id, act["id"], "completed")
                completed_ids.append(act["id"])
        return completed_ids

    def close_plans_for_removed_subjects(
        self,
        actor_user_id: str,
        new_subject_ids: list[str],
    ) -> dict[str, Any]:
        """Close/archive any open plans and mark pending/in_progress tasks as 'skipped' for deselected subjects."""
        keep_set = set(new_subject_ids or [])
        stop_date = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        closed_subjects: list[str] = []
        closed_tasks_count = 0

        for plan in self.repo.list_user_plans(actor_user_id):
            sid = plan.get("subject_id")
            if not sid or sid in keep_set:
                continue
            has_open_tasks = False
            for act in plan.get("activities", []):
                if act.get("status") in ("pending", "in_progress"):
                    self.repo.update_plan_activity_status(actor_user_id, act["id"], "skipped")
                    closed_tasks_count += 1
                    has_open_tasks = True
            if plan.get("status") not in ("archived", "completed", "rejected") or has_open_tasks:
                stop_note = (
                    f"Closed automatically on {stop_date} because the user removed '{sid}' from Subjects of Interest."
                )
                self.repo.archive_subject_plan(actor_user_id, sid, stop_note)
                closed_subjects.append(sid)
                self.repo.record_history(
                    actor_user_id,
                    sid,
                    None,
                    "plan_updated",
                    "student_led",
                    {"action": "closed_on_subject_removed", "stop_date": stop_date},
                )

        return {
            "closed_subjects": closed_subjects,
            "closed_tasks_count": closed_tasks_count,
            "stop_date": stop_date,
        }
