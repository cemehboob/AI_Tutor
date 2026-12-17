"""AI Learning Mentor Service (P1).

Monitors ONLY actual persisted learning records and schedule preferences.
- Supportive, age-appropriate, and non-judgmental.
- Never fabricates missed lessons, struggles, or personal facts.
- Works deterministically when free AI quota is unavailable.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from ai_providers.base import AIProviderError, AIRequest
from ai_providers.provider_manager import AIProviderManager
from database.repository import LocalSQLiteRepository
from services.curriculum_service import CurriculumService


class MentorService:
    """Generates honest, supportive mentor check-ins grounded in persisted evidence."""

    def __init__(
        self,
        repo: LocalSQLiteRepository,
        curriculum_service: CurriculumService,
        provider_manager: AIProviderManager | None = None,
    ):
        self.repo = repo
        self.curriculum_service = curriculum_service
        self.provider_manager = provider_manager

    def build_evidence_snapshot(self, actor_user_id: str) -> dict[str, Any]:
        bundle = self.repo.get_profile_bundle(actor_user_id, actor_user_id)
        prefs = bundle.get("preferences", {})
        mastery_rows = self.repo.list_topic_mastery(actor_user_id)
        plans = self.repo.list_user_plans(actor_user_id)
        attempts = self.repo.list_assessment_attempts(actor_user_id)

        today_iso = date.today().isoformat()
        overdue_activities = []
        completed_activities = 0
        for p in plans:
            for act in p.get("activities", []):
                if act.get("status") == "completed":
                    completed_activities += 1
                elif act.get("status") in ("pending", "in_progress") and act.get("recommended_date"):
                    if act["recommended_date"] < today_iso:
                        overdue_activities.append(act["topic_id"])

        needs_revision = [m["topic_id"] for m in mastery_rows if m["status"] == "needs_revision"]
        mastered = [m["topic_id"] for m in mastery_rows if m["status"] == "mastered"]
        developing = [m["topic_id"] for m in mastery_rows if m["status"] == "developing"]

        return {
            "daily_study_minutes": prefs.get("daily_study_minutes", 30),
            "study_days_per_week": prefs.get("study_days_per_week", 5),
            "preferred_time_of_day": prefs.get("preferred_time_of_day", "afternoon"),
            "assessments_completed": len(attempts),
            "completed_plan_activities": completed_activities,
            "overdue_activity_topics": overdue_activities,
            "needs_revision_topics": needs_revision,
            "developing_topics": developing,
            "mastered_topics": mastered,
        }

    def generate_checkin(self, actor_user_id: str, language: str = "en", use_ai: bool = True) -> dict[str, Any]:
        snapshot = self.build_evidence_snapshot(actor_user_id)
        recs: list[str] = []

        if language == "ur":
            if snapshot["mastered_topics"]:
                recs.append(f"شاباش! آپ نے {len(snapshot['mastered_topics'])} موضوعات میں مہارت حاصل کر لی ہے۔")
            if snapshot["needs_revision_topics"]:
                recs.append(f"{len(snapshot['needs_revision_topics'])} موضوعات میں دہرائی فائدہ مند ہوگی۔")
            if snapshot["overdue_activity_topics"]:
                recs.append(
                    f"آپ کے منصوبے میں {len(snapshot['overdue_activity_topics'])} سرگرمیاں باقی ہیں۔ کیا آپ اپنا روزانہ مطالعہ وقت ({snapshot['daily_study_minutes']} منٹ) کم یا زیادہ کرنا چاہیں گے؟"
                )
            if not recs:
                recs.append("آپ ایک نئے آغاز پر ہیں! روزانہ 15 سے 20 منٹ کا مطالعہ بہترین عادت بناتا ہے۔")
            recs.append("ہر 20 منٹ کے مطالعے کے بعد 5 منٹ کا مختصر وقفہ لینا یاد رکھیں۔")
            det_text = " ".join(recs)
        else:
            if snapshot["mastered_topics"]:
                recs.append(f"Well done! You have built solid mastery in {len(snapshot['mastered_topics'])} topic(s).")
            if snapshot["needs_revision_topics"]:
                recs.append(
                    f"Your recorded attempts suggest revisiting {len(snapshot['needs_revision_topics'])} topic(s) for calm revision."
                )
            if snapshot["overdue_activity_topics"]:
                recs.append(
                    f"You have {len(snapshot['overdue_activity_topics'])} scheduled activity item(s) past their target date. "
                    f"Is your current {snapshot['daily_study_minutes']} min/day schedule manageable, or would you like to adjust it?"
                )
            if not recs:
                recs.append("You are just getting started! Completing one short lesson today is a great first step.")
            recs.append("Remember to take a short 5-minute break after every 20 minutes of focused study.")
            det_text = " ".join(recs)

        guidance_text = det_text
        provider_used = "deterministic"

        if use_ai and self.provider_manager is not None and self.provider_manager.get_available_providers():
            try:
                sys_prompt = (
                    "You are a kind, age-appropriate, non-judgmental AI Learning Mentor. "
                    "Use ONLY the exact facts in <EVIDENCE>. Never invent missed lessons, struggles, or scores. "
                    "Never shame or pressure the learner. Respond in "
                    + ("simple Urdu." if language == "ur" else "simple English.")
                )
                resp = self.provider_manager.generate(
                    user_id=actor_user_id,
                    request=AIRequest(
                        system_prompt=sys_prompt,
                        user_prompt=f"<EVIDENCE>\n{snapshot}\n</EVIDENCE>\nWrite a brief (<=120 words) supportive check-in.",
                        max_tokens=250,
                        temperature=0.3,
                        feature="mentor",
                    ),
                )
                guidance_text = resp.text
                provider_used = resp.provider
            except AIProviderError:
                pass

        self.repo.save_mentor_interaction(
            actor_user_id=actor_user_id,
            language=language,
            evidence_snapshot=snapshot,
            guidance_text=guidance_text,
            recommendations=recs,
            provider_used=provider_used,
        )
        return {
            "evidence_snapshot": snapshot,
            "guidance_text": guidance_text,
            "recommendations": recs,
            "provider_used": provider_used,
        }
