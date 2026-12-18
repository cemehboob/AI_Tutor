"""Next-Step Decision Engine — Central Intelligence for AI-Led Personalized Learning.

Implements the 6-stage hybrid architecture:
  Stage A: Evidence preparation (18 learner & curriculum dimensions)
  Stage B: Optional AI educational interpretation (free-tier only, allow_paid_fallback=False)
  Stage C: Independent Application Validation (curriculum, prerequisites, difficulty cap, policies, auth)
  Stage D: Recommendation persistence & transparent Decision Audit Log
  Stage E: Student Approval & Control (Accept, Postpone, Reject, Request Alternative, Ask Why)
  Stage F: Idempotent Activity Completion, Automatic Evaluation, Mastery Update & Next-Step Trigger
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

from ai_providers.base import AIProviderError, AIQuotaExhaustedError, AIRateLimitError, AIRequest
from services.curriculum_service import CurriculumService
from services.fallback_decision_engine import FallbackDecisionEngine
from services.learning_policy_service import (
    ACTIVITY_TYPE_TO_PAGE,
    DIFFICULTY_RANK,
    VALID_ACTIVITY_TYPES,
    LearningPolicyService,
)


class NextStepDecisionEngine:
    """Central AI-Led learning decision engine with strict application validation and zero-cost fallback."""

    def __init__(
        self,
        repo: Any,
        curriculum_service: CurriculumService,
        mastery_service: Any,
        provider_manager: Any = None,
    ):
        self.repo = repo
        self.curriculum = curriculum_service
        self.mastery = mastery_service
        self.provider_manager = provider_manager
        self.policy_service = LearningPolicyService(repo=repo)
        self.fallback_engine = FallbackDecisionEngine(curriculum_service=curriculum_service)

    # -------------------------------------------------------------------------
    # Stage A: Evidence Preparation
    # -------------------------------------------------------------------------
    def collect_student_evidence(self, actor_user_id: str) -> dict[str, Any]:
        bundle = self.repo.get_profile_bundle(actor_user_id, actor_user_id)
        profile = bundle.get("profile") or {}
        sp = bundle.get("student_profile") or {}
        prefs = bundle.get("preferences") or {}

        selected_subjects = list(prefs.get("subjects_of_interest") or [])
        if not selected_subjects:
            selected_subjects = [s["id"] for s in self.curriculum.list_subjects()[:3]]

        mastery_rows = self.repo.list_topic_mastery(actor_user_id)
        mastery_map = {m["topic_id"]: m for m in mastery_rows}
        attempts = self.repo.list_assessment_attempts(actor_user_id)
        history = self.repo.list_history(actor_user_id, limit=60)
        bookmarks = self.repo.list_bookmarks(actor_user_id)
        plans = self.repo.list_user_plans(actor_user_id)
        recent_recs = self.repo.list_learning_recommendations(actor_user_id, limit=20)
        recent_completions = self.repo.list_activity_completions(actor_user_id, limit=20)

        today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        consecutive_done = sum(
            1 for c in recent_completions if str(c.get("created_at") or "").startswith(today_prefix)
        )
        has_diagnostic = any(a.get("assessment_type") == "diagnostic" for a in attempts)

        # Compute recent trend from objective scores
        scored = [float(a["objective_percentage"]) for a in reversed(attempts) if float(a.get("objective_possible") or 0) > 0]
        trend = "insufficient_data"
        if len(scored) >= 2:
            delta = scored[-1] - scored[0]
            trend = "improving" if delta >= 5 else ("declining" if delta <= -5 else "steady")

        return {
            "user_id": actor_user_id,
            "age_range": sp.get("age_range") or "10-13",
            "learning_mode": sp.get("current_learning_mode") or "ai_led",
            "education_background": sp.get("education_background") or "",
            "learning_goals": sp.get("learning_goals") or "",
            "preferred_language": profile.get("preferred_language") or "en",
            "daily_study_minutes": int(prefs.get("daily_study_minutes") or 30),
            "selected_subjects": selected_subjects,
            "mastery_map": mastery_map,
            "attempts": attempts[:15],
            "history": history[:25],
            "bookmarks": bookmarks,
            "plans": plans,
            "recent_recommendations": recent_recs,
            "recent_completions": recent_completions,
            "consecutive_completed_today": consecutive_done,
            "has_diagnostic": has_diagnostic,
            "performance_trend": trend,
        }

    # -------------------------------------------------------------------------
    # Stage B: Optional AI Educational Interpretation (Zero-Cost Policy)
    # -------------------------------------------------------------------------
    def _propose_with_ai(
        self,
        actor_user_id: str,
        evidence: dict[str, Any],
        policy: dict[str, Any],
        exclude_topic_ids: set[str],
    ) -> dict[str, Any] | None:
        if self.provider_manager is None or not self.provider_manager.get_available_providers():
            return None

        # Gather compact published candidate catalog for the student's selected subjects
        candidates: list[dict[str, Any]] = []
        for sid in evidence["selected_subjects"][:5]:
            for t in self.curriculum.list_all_topics(subject_id=sid, include_unpublished=False)[:6]:
                if t["id"] not in exclude_topic_ids:
                    candidates.append({
                        "topic_id": t["id"],
                        "subject_id": t["subject_id"],
                        "title_en": t["title_en"],
                        "difficulty": t.get("difficulty", "beginner"),
                        "prerequisites": t.get("prerequisites") or [],
                    })
        if not candidates:
            return None

        mastery_brief = [
            {"topic_id": tid, "status": m["status"], "score": round(float(m.get("mastery_score") or 0), 1), "attempts": int(m.get("attempts_count") or 0)}
            for tid, m in list(evidence["mastery_map"].items())[:12]
        ]

        system_prompt = (
            "You are AI Tutor's Next-Step Decision Engine. Analyze the student's learning evidence and pick ONE best next learning activity.\n"
            "Return STRICT valid JSON only (no markdown fences) with keys:\n"
            "topic_id (must be from Candidates), activity_type (one of: start_lesson, continue_lesson, simpler_explanation, "
            "different_examples, guided_worked_example, interactive_simulation, graphical_demonstration, basic_practice, "
            "targeted_practice, short_quiz, formal_assessment, review_earlier_topic, review_prerequisite, remedial_learning, "
            "challenge, mastery_confirmation, next_topic, short_break, diagnostic), "
            "reason_en (concise, encouraging 1-2 sentences), reason_ur (natural Urdu 1-2 sentences), "
            "encouragement_en, encouragement_ur.\n"
            "Respect prerequisites and never shame the learner."
        )
        user_prompt = (
            f"Learner age: {evidence['age_range']} | Language: {evidence['preferred_language']} | Trend: {evidence['performance_trend']}\n"
            f"Policy authority: {policy.get('decision_authority')} | Min progression score: {policy.get('min_progression_score')}%\n"
            f"Mastery evidence: {json.dumps(mastery_brief)}\n"
            f"Candidates: {json.dumps(candidates[:18])}"
        )

        max_retries = max(0, int(policy.get("max_ai_retries", 1)))
        for _ in range(max_retries + 1):
            try:
                resp = self.provider_manager.generate(
                    user_id=actor_user_id,
                    request=AIRequest(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        max_tokens=450,
                        temperature=0.35,
                        json_mode=True,
                        feature="mentor",
                    ),
                )
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", resp.text.strip(), flags=re.IGNORECASE | re.DOTALL).strip()
                parsed = json.loads(raw)
                if isinstance(parsed, dict) and parsed.get("topic_id") and parsed.get("activity_type"):
                    parsed["_provider"] = resp.provider
                    parsed["_model"] = resp.model
                    return parsed
            except (AIProviderError, AIQuotaExhaustedError, AIRateLimitError, ValueError, KeyError, TypeError):
                break
        return None

    # -------------------------------------------------------------------------
    # Stage C: Independent Application Validation
    # -------------------------------------------------------------------------
    def validate_recommendation(
        self,
        proposal: dict[str, Any],
        evidence: dict[str, Any],
        policy: dict[str, Any],
        exclude_topic_ids: set[str] | None = None,
    ) -> tuple[bool, list[str], dict[str, Any] | None]:
        """Independently validate an AI or candidate recommendation against curriculum, prereqs & policies."""
        errors: list[str] = []
        excluded = set(exclude_topic_ids or set())
        tid = str(proposal.get("topic_id") or "").strip()
        act_type = str(proposal.get("activity_type") or "").strip()

        if act_type not in VALID_ACTIVITY_TYPES:
            errors.append(f"Unsupported activity_type '{act_type}'.")

        topic = self.curriculum.get_topic(tid, include_unpublished=False)
        if not topic:
            errors.append(f"Topic '{tid}' does not exist or is not published.")
            return False, errors, None

        if tid in excluded:
            errors.append(f"Topic '{tid}' is in excluded/alternative set.")

        # Prerequisite validation (Principle 1: AI can NEVER bypass required prerequisites)
        mastery_map = evidence.get("mastery_map") or {}
        if policy.get("require_prerequisites", True) and act_type not in ("review_prerequisite", "diagnostic", "short_break"):
            for pid in topic.get("prerequisites") or []:
                pm = mastery_map.get(pid)
                if not pm or pm.get("status") not in ("developing", "mastered"):
                    errors.append(f"Missing prerequisite '{pid}' for topic '{tid}'.")

        # Strict mode / difficulty jump cap validation
        max_jump = int(policy.get("max_difficulty_increase", 1))
        if policy.get("decision_authority") == "ai_led_strict":
            max_jump = min(max_jump, 1)
        completed_ranks = [
            DIFFICULTY_RANK.get(
                (self.curriculum.get_topic(mtid, include_unpublished=True) or {}).get("difficulty", "beginner"), 0
            )
            for mtid, m in mastery_map.items()
            if m.get("status") in ("developing", "mastered")
        ]
        current_max_rank = max(completed_ranks) if completed_ranks else 0
        target_rank = DIFFICULTY_RANK.get(topic.get("difficulty", "beginner"), 0)
        if target_rank - current_max_rank > max_jump and act_type not in ("diagnostic", "short_break", "review_prerequisite"):
            errors.append(f"Difficulty jump from rank {current_max_rank} to {target_rank} exceeds policy max_difficulty_increase={max_jump}.")

        # Repeat cap check
        max_rep = int(policy.get("max_repeated_recommendations", 2))
        rep_cnt = sum(
            1
            for r in (evidence.get("recent_recommendations") or [])[:12]
            if r.get("topic_id") == tid and r.get("activity_type") == act_type and r.get("status") in ("pending_approval", "postponed", "rejected")
        )
        if rep_cnt >= max_rep:
            errors.append(f"Recommendation ({tid}, {act_type}) exceeded max_repeated_recommendations={max_rep}.")

        if errors:
            return False, errors, None

        objs = topic.get("objectives") or []
        est = max(
            int(policy.get("min_study_duration_min", 10)),
            min(int(policy.get("max_study_duration_min", 30)), int(topic.get("estimated_minutes") or 15)),
        )
        validated = {
            "subject_id": topic["subject_id"],
            "chapter_id": topic.get("chapter_id"),
            "topic_id": topic["id"],
            "activity_type": act_type,
            "target_page": ACTIVITY_TYPE_TO_PAGE.get(act_type, "subjects"),
            "difficulty": topic.get("difficulty", "beginner"),
            "estimated_minutes": est,
            "learning_objective_en": objs[0]["en"] if objs else f"Master {topic['title_en']}.",
            "learning_objective_ur": objs[0]["ur"] if objs else f"{topic['title_ur']} میں مہارت حاصل کریں۔",
            "reason_en": str(proposal.get("reason_en") or f"Recommended next step: {topic['title_en']}.").strip(),
            "reason_ur": str(proposal.get("reason_ur") or f"تجویز کردہ اگلا مرحلہ: {topic['title_ur']}۔").strip(),
            "guidance": {
                "encouragement_en": str(proposal.get("encouragement_en") or "You are making steady progress — take this step at your own pace!"),
                "encouragement_ur": str(proposal.get("encouragement_ur") or "آپ مسلسل بہتر ہو رہے ہیں — اپنی رفتار سے آگے بڑھیں!"),
            },
            "decision_source": "ai",
            "provider_used": str(proposal.get("_provider") or "ai"),
            "model_used": str(proposal.get("_model") or "free_tier"),
            "validation_outcome": "valid",
            "validation_notes": "Passed curriculum, prerequisite, difficulty, and frequency policy checks.",
        }
        return True, [], validated

    # -------------------------------------------------------------------------
    # Stage D: Generate, Validate, Persist & Audit Recommendation
    # -------------------------------------------------------------------------
    def get_or_generate_recommendation(
        self,
        actor_user_id: str,
        force_new: bool = False,
        exclude_topic_ids: set[str] | None = None,
        use_ai: bool = True,
        completion_event_id: str | None = None,
    ) -> dict[str, Any]:
        """Return existing pending recommendation (reusing validated results!) or generate a new one."""
        if not force_new:
            pending = self.repo.list_learning_recommendations(actor_user_id, status="pending_approval", limit=1)
            if pending:
                return pending[0]

        policy = self.policy_service.get_policy()
        evidence = self.collect_student_evidence(actor_user_id)
        excluded = set(exclude_topic_ids or set())

        # Supersede any old pending_approval recommendations when generating a fresh one
        for old in self.repo.list_learning_recommendations(actor_user_id, status="pending_approval", limit=5):
            self.repo.update_learning_recommendation(actor_user_id, old["id"], {"status": "superseded"})

        chosen: dict[str, Any] | None = None
        ai_validation_notes = ""

        if use_ai:
            ai_proposal = self._propose_with_ai(actor_user_id, evidence, policy, excluded)
            if ai_proposal:
                ok, errs, validated = self.validate_recommendation(ai_proposal, evidence, policy, excluded)
                if ok and validated:
                    chosen = validated
                else:
                    ai_validation_notes = "AI proposal rejected by application validator: " + "; ".join(errs)

        if chosen is None:
            chosen = self.fallback_engine.decide(evidence, policy, exclude_topic_ids=excluded)
            if ai_validation_notes:
                chosen["validation_outcome"] = "corrected_by_validator"
                chosen["validation_notes"] = ai_validation_notes
            else:
                chosen["validation_outcome"] = "fallback_used" if use_ai else "valid"
                chosen["validation_notes"] = "Generated by deterministic FallbackDecisionEngine within admin policies."

        active_plan = next((p for p in evidence["plans"] if p.get("subject_id") == chosen["subject_id"]), None)
        chosen["plan_id"] = chosen.get("plan_id") or (active_plan["id"] if active_plan else None)
        chosen["plan_version"] = int((active_plan or {}).get("active_version") or 1)
        chosen["policy_version"] = int(policy.get("version") or 1)
        chosen["evidence_summary"] = {
            "topics_with_evidence": len(evidence["mastery_map"]),
            "has_diagnostic": evidence["has_diagnostic"],
            "performance_trend": evidence["performance_trend"],
            "consecutive_completed_today": evidence["consecutive_completed_today"],
            "decision_authority": policy.get("decision_authority"),
        }

        saved = self.repo.create_learning_recommendation(actor_user_id, chosen)

        # Record transparent decision audit log
        self.repo.log_learning_decision(
            actor_user_id,
            {
                "recommendation_id": saved["id"],
                "completion_event_id": completion_event_id,
                "plan_id": saved.get("plan_id"),
                "plan_version": saved.get("plan_version", 1),
                "subject_id": saved["subject_id"],
                "topic_id": saved["topic_id"],
                "activity_type": saved["activity_type"],
                "decision_source": saved["decision_source"],
                "provider_used": saved["provider_used"],
                "model_used": saved["model_used"],
                "policy_version": saved["policy_version"],
                "validation_outcome": saved["validation_outcome"],
                "evidence_refs": saved["evidence_summary"],
                "explanation": saved["reason_en"],
                "student_action": "pending_approval",
            },
        )
        return saved

    # -------------------------------------------------------------------------
    # Stage E: Student Control Actions (Never Punitive)
    # -------------------------------------------------------------------------
    def handle_student_action(
        self,
        actor_user_id: str,
        recommendation_id: str,
        action: str,
        note: str = "",
        use_ai: bool = False,
    ) -> dict[str, Any]:
        """Process student's accept / postpone / reject / request_alternative action."""
        status_map = {
            "accept": "accepted",
            "postpone": "postponed",
            "reject": "rejected",
            "alternative": "alternative_requested",
        }
        if action not in status_map:
            raise ValueError("Unsupported student action.")

        updated = self.repo.update_learning_recommendation(
            actor_user_id,
            recommendation_id,
            {"status": status_map[action], "student_action_note": note},
        )
        self.repo.log_learning_decision(
            actor_user_id,
            {
                "recommendation_id": recommendation_id,
                "subject_id": updated.get("subject_id"),
                "topic_id": updated.get("topic_id"),
                "activity_type": updated.get("activity_type") or "start_lesson",
                "decision_source": updated.get("decision_source") or "deterministic_fallback",
                "policy_version": int(updated.get("policy_version") or 1),
                "validation_outcome": updated.get("validation_outcome") or "valid",
                "explanation": f"Student chose '{action}'" + (f": {note}" if note else ""),
                "student_action": status_map[action],
            },
        )

        if action == "alternative":
            # Generate a fresh alternative excluding the rejected topic
            return self.get_or_generate_recommendation(
                actor_user_id,
                force_new=True,
                exclude_topic_ids={str(updated.get("topic_id"))},
                use_ai=use_ai,
            )
        return updated

    # -------------------------------------------------------------------------
    # Stage F: Idempotent Activity Completion & Automatic Evaluation
    # -------------------------------------------------------------------------
    def complete_and_evaluate_activity(
        self,
        actor_user_id: str,
        event_id: str,
        subject_id: str,
        topic_id: str,
        activity_type: str,
        objective_earned: float | None = None,
        objective_possible: float | None = None,
        mistakes: list[str] | None = None,
        strengths: list[str] | None = None,
        recommendation_id: str | None = None,
        use_ai_next: bool = False,
        record_mastery: bool = True,
    ) -> dict[str, Any]:
        """Idempotently evaluate a completed activity, update mastery, and trigger the next recommendation."""
        policy = self.policy_service.get_policy()
        pct: float | None = None
        if objective_possible and objective_possible > 0 and objective_earned is not None:
            pct = round((float(objective_earned) / float(objective_possible)) * 100.0, 1)

        band = LearningPolicyService.classify_performance_band(pct, policy)
        topic = self.curriculum.get_topic(topic_id, include_unpublished=True)
        t_en = topic["title_en"] if topic else topic_id
        t_ur = topic["title_ur"] if topic else topic_id

        if pct is not None:
            eval_en = f"Completed {activity_type.replace('_', ' ')} for '{t_en}' with {pct}% ({band.replace('_', ' ')})."
            eval_ur = f"'{t_ur}' کی سرگرمی {pct}% اسکور کے ساتھ مکمل ہوئی۔"
        else:
            eval_en = f"Completed {activity_type.replace('_', ' ')} for '{t_en}'. Great consistency!"
            eval_ur = f"آپ نے '{t_ur}' کا سبق کامیابی سے مکمل کر لیا!"

        comp_record, is_dup = self.repo.record_activity_completion(
            actor_user_id,
            {
                "event_id": event_id,
                "user_id": actor_user_id,
                "recommendation_id": recommendation_id,
                "subject_id": subject_id,
                "topic_id": topic_id,
                "activity_type": activity_type,
                "objective_earned": objective_earned,
                "objective_possible": objective_possible,
                "percentage_score": pct,
                "performance_band": band,
                "strengths": strengths or ([f"Completed {t_en}"] if (pct is None or pct >= 60) else []),
                "mistakes": mistakes or [],
                "evaluation_summary_en": eval_en,
                "evaluation_summary_ur": eval_ur,
            },
        )
        if is_dup:
            # Strict idempotency: never duplicate mastery evidence, recommendations, or AI calls!
            existing_recs = self.repo.list_learning_recommendations(actor_user_id, status="pending_approval", limit=1)
            return {
                "completion": comp_record,
                "is_duplicate": True,
                "next_recommendation": existing_recs[0] if existing_recs else None,
            }

        # Mark linked recommendation completed if provided
        if recommendation_id:
            try:
                self.repo.update_learning_recommendation(actor_user_id, recommendation_id, {"status": "completed"})
            except Exception:
                pass

        # Update MasteryService using application-controlled rules (never overrides single-attempt guard)
        if record_mastery:
            comp_uuid = comp_record.get("id")
            if pct is not None:
                src = "quiz" if "quiz" in activity_type or "assessment" in activity_type or "mastery" in activity_type else "practice"
                self.mastery.record_evidence_and_recompute(
                    actor_user_id=actor_user_id,
                    topic_id=topic_id,
                    source_type=src,
                    source_id=comp_uuid,
                    score_ratio=pct / 100.0,
                    notes=f"AI-Led {activity_type} evaluation",
                )
            else:
                self.mastery.record_evidence_and_recompute(
                    actor_user_id=actor_user_id,
                    topic_id=topic_id,
                    source_type="lesson",
                    source_id=comp_uuid,
                    score_ratio=0.75,
                    notes=f"AI-Led {activity_type} completion",
                )

        # Trigger Next-Step Decision Engine for the next activity
        next_rec = self.get_or_generate_recommendation(
            actor_user_id,
            force_new=True,
            use_ai=use_ai_next,
            completion_event_id=event_id,
        )
        return {
            "completion": comp_record,
            "is_duplicate": False,
            "next_recommendation": next_rec,
        }
