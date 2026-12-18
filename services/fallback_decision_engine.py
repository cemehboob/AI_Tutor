"""Deterministic Fallback Decision Engine — Zero AI Dependency.

Guarantees that AI-Led Personalized Learning always continues smoothly when AI
providers are unavailable, slow, or have exhausted free-tier quotas.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from services.curriculum_service import CurriculumService
from services.learning_policy_service import ACTIVITY_TYPE_TO_PAGE, DIFFICULTY_RANK, LearningPolicyService


class FallbackDecisionEngine:
    """100% deterministic next-step recommender grounded in curriculum, prerequisites, mastery & policies."""

    def __init__(self, curriculum_service: CurriculumService):
        self.curriculum = curriculum_service

    def decide(
        self,
        evidence: dict[str, Any],
        policy: dict[str, Any],
        exclude_topic_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        """Select the highest-priority valid next educational action without calling any AI provider."""
        excluded = set(exclude_topic_ids or set())
        mastery_map: dict[str, dict[str, Any]] = evidence.get("mastery_map") or {}
        plans: list[dict[str, Any]] = evidence.get("plans") or []
        subjects: list[str] = evidence.get("selected_subjects") or ["math"]
        bookmarks: list[dict[str, Any]] = evidence.get("bookmarks") or []
        recent_completions: list[dict[str, Any]] = evidence.get("recent_completions") or []
        recent_recs: list[dict[str, Any]] = evidence.get("recent_recommendations") or []
        consecutive_done = int(evidence.get("consecutive_completed_today") or 0)
        has_diagnostic = bool(evidence.get("has_diagnostic"))

        max_before_break = int(policy.get("max_consecutive_before_break", 3))
        min_prog_score = float(policy.get("min_progression_score", 70.0))
        min_prog_ev = int(policy.get("min_progression_evidence", 2))
        rev_trigger = float(policy.get("revision_trigger_score", 55.0))
        require_prereqs = bool(policy.get("require_prerequisites", True))
        rev_enabled = bool(policy.get("revision_enabled", True))
        rev_days = int(policy.get("revision_interval_days", 7))
        max_rep = int(policy.get("max_repeated_recommendations", 2))

        # Track how many times each (topic_id, activity_type) was recently recommended without completion
        repeat_counts: dict[tuple[str, str], int] = {}
        postponed_topics: set[str] = set()
        for r in recent_recs[:12]:
            key = (str(r.get("topic_id")), str(r.get("activity_type")))
            if r.get("status") in ("pending_approval", "postponed", "rejected", "alternative_requested"):
                repeat_counts[key] = repeat_counts.get(key, 0) + 1
            if r.get("status") == "postponed" and not policy.get("allow_postponed_re_recommendation", True):
                postponed_topics.add(str(r.get("topic_id")))

        # Gather all published topics for student's selected subjects
        candidate_topics: list[dict[str, Any]] = []
        for sid in subjects:
            candidate_topics.extend(self.curriculum.list_all_topics(subject_id=sid, include_unpublished=False))
        if not candidate_topics:
            candidate_topics = self.curriculum.list_all_topics(include_unpublished=False)
        topic_by_id = {t["id"]: t for t in candidate_topics}

        # Helper to build structured recommendation dict
        def _make_rec(
            topic: dict[str, Any],
            activity_type: str,
            reason_en: str,
            reason_ur: str,
            plan_id: str | None = None,
            plan_version: int = 1,
            validation_notes: str = "",
        ) -> dict[str, Any]:
            objs = topic.get("objectives") or []
            obj_en = objs[0]["en"] if objs else f"Build strong understanding of {topic['title_en']}."
            obj_ur = objs[0]["ur"] if objs else f"سبق {topic['title_ur']} میں مضبوط فہم حاصل کریں۔"
            est = int(topic.get("estimated_minutes") or 15)
            est = max(int(policy.get("min_study_duration_min", 10)), min(int(policy.get("max_study_duration_min", 30)), est))
            return {
                "plan_id": plan_id,
                "plan_version": plan_version,
                "subject_id": topic["subject_id"],
                "chapter_id": topic.get("chapter_id"),
                "topic_id": topic["id"],
                "activity_type": activity_type,
                "target_page": ACTIVITY_TYPE_TO_PAGE.get(activity_type, "subjects"),
                "difficulty": topic.get("difficulty", "beginner"),
                "estimated_minutes": est,
                "learning_objective_en": obj_en,
                "learning_objective_ur": obj_ur,
                "reason_en": reason_en,
                "reason_ur": reason_ur,
                "decision_source": "deterministic_fallback",
                "provider_used": "deterministic",
                "model_used": "rule_engine",
                "validation_outcome": "valid",
                "validation_notes": validation_notes,
            }

        # Rule 0: Suggest a healthy short break if student completed max_consecutive_before_break activities in a row
        if consecutive_done >= max_before_break and candidate_topics and "short_break" not in excluded:
            first_t = candidate_topics[0]
            return _make_rec(
                first_t,
                "short_break",
                f"You have completed {consecutive_done} activities in a row! Take a short 5–10 minute rest to refresh your focus.",
                f"آپ نے مسلسل {consecutive_done} سرگرمیاں مکمل کی ہیں! ذہن تازہ کرنے کے لیے 5 تا 10 منٹ کا مختصر وقفہ لیں۔",
            )

        # Rule 1: If no diagnostic and no mastery evidence yet, recommend initial diagnostic
        if not has_diagnostic and not mastery_map and not recent_completions and candidate_topics:
            first_t = candidate_topics[0]
            return _make_rec(
                first_t,
                "diagnostic",
                "Take a quick initial diagnostic assessment so AI Tutor can identify your strengths, gaps, and build a personalized plan.",
                "اپنی مضبوطی اور ضروریات جاننے اور ذاتی تعلیمی منصوبہ بنانے کے لیے ابتدائی تشخیصی جائزہ مکمل کریں۔",
            )

        # Rule 2: Resume an unfinished/in-progress plan activity or bookmarked lesson
        for plan in plans:
            if plan.get("status") not in ("approved", "proposed"):
                continue
            for act in plan.get("activities") or []:
                tid = act.get("topic_id")
                if act.get("status") == "in_progress" and tid in topic_by_id and tid not in excluded and tid not in postponed_topics:
                    t = topic_by_id[tid]
                    act_type = "continue_lesson" if act.get("activity_type") == "lesson" else "targeted_practice"
                    if repeat_counts.get((tid, act_type), 0) < max_rep:
                        return _make_rec(
                            t,
                            act_type,
                            f"Continue your in-progress activity on '{t['title_en']}' to complete this step in your approved plan.",
                            f"اپنے منظور شدہ منصوبے کا یہ مرحلہ مکمل کرنے کے لیے '{t['title_ur']}' جاری رکھیں۔",
                            plan_id=plan.get("id"),
                            plan_version=int(plan.get("active_version") or 1),
                        )

        for bm in bookmarks:
            tid = bm.get("topic_id")
            if tid in topic_by_id and tid not in excluded and tid not in postponed_topics:
                t = topic_by_id[tid]
                if repeat_counts.get((tid, "continue_lesson"), 0) < max_rep:
                    return _make_rec(
                        t,
                        "continue_lesson",
                        f"Resume your bookmarked lesson '{t['title_en']}' right where you left off.",
                        f"اپنے محفوظ شدہ سبق '{t['title_ur']}' کو وہیں سے جاری رکھیں جہاں آپ رکے تھے۔",
                    )

        # Rule 3: Missing or weak prerequisite priority
        if require_prereqs and policy.get("prioritize_weak_prerequisites", True):
            for t in candidate_topics:
                if t["id"] in excluded:
                    continue
                for pid in t.get("prerequisites") or []:
                    if pid in topic_by_id and pid not in excluded and pid not in postponed_topics:
                        pm = mastery_map.get(pid)
                        if not pm or pm.get("status") in ("not_started", "needs_revision") or float(pm.get("mastery_score") or 0) < rev_trigger:
                            pt = topic_by_id[pid]
                            if repeat_counts.get((pid, "review_prerequisite"), 0) < max_rep:
                                return _make_rec(
                                    pt,
                                    "review_prerequisite",
                                    f"Strengthen the prerequisite '{pt['title_en']}' first so '{t['title_en']}' feels clear and achievable.",
                                    f"'{t['title_ur']}' کو آسانی سے سمجھنے کے لیے پہلے اس کا بنیادی سبق '{pt['title_ur']}' مضبوط کریں۔",
                                )

        # Rule 4: Topics with performance below revision threshold or recurring mistakes -> remedial / targeted practice
        for t in candidate_topics:
            tid = t["id"]
            if tid in excluded or tid in postponed_topics:
                continue
            m = mastery_map.get(tid)
            if not m:
                continue
            score = float(m.get("mastery_score") or 0)
            band = LearningPolicyService.classify_performance_band(score, policy)
            if m.get("status") == "needs_revision" or score < rev_trigger:
                act_type = "remedial_learning" if band == "significant_gap" else "targeted_practice"
                if repeat_counts.get((tid, act_type), 0) < max_rep:
                    return _make_rec(
                        t,
                        act_type,
                        f"Your current evidence on '{t['title_en']}' ({round(score)}%) suggests revisiting the core concept with guided practice.",
                        f"'{t['title_ur']}' ({round(score)}%) میں مزید پختگی کے لیے بنیادی تصور کی دہرائی اور مشق مفید رہے گی۔",
                    )

        # Rule 5: Developing topics that need additional practice or mastery confirmation
        for t in candidate_topics:
            tid = t["id"]
            if tid in excluded or tid in postponed_topics:
                continue
            m = mastery_map.get(tid)
            if not m:
                continue
            score = float(m.get("mastery_score") or 0)
            attempts = int(m.get("attempts_count") or 0)
            if m.get("status") == "developing":
                if score >= min_prog_score and attempts < min_prog_ev and policy.get("require_mastery_confirmation", True):
                    act_type = "mastery_confirmation"
                    reason_en = f"Great progress on '{t['title_en']}' ({round(score)}%)! Complete one more confirmation quiz to confirm solid mastery."
                    reason_ur = f"'{t['title_ur']}' ({round(score)}%) میں بہترین پیشرفت! مضبوط مہارت کی تصدیق کے لیے ایک اور مختصر کوئز مکمل کریں۔"
                else:
                    act_type = "targeted_practice"
                    reason_en = f"You are developing well in '{t['title_en']}' ({round(score)}%). Targeted practice will help solidify your skills."
                    reason_ur = f"آپ '{t['title_ur']}' ({round(score)}%) میں اچھی پیشرفت کر رہے ہیں۔ مزید مشق سے آپ کی سمجھ اور مضبوط ہوگی۔"
                if repeat_counts.get((tid, act_type), 0) < max_rep:
                    return _make_rec(t, act_type, reason_en, reason_ur)

        # Rule 6: Spaced revision for older completed topics if revision is enabled
        if rev_enabled:
            cutoff = datetime.now(timezone.utc) - timedelta(days=rev_days)
            for t in candidate_topics:
                tid = t["id"]
                if tid in excluded or tid in postponed_topics:
                    continue
                m = mastery_map.get(tid)
                if m and m.get("status") == "mastered" and m.get("last_studied_at"):
                    try:
                        last_dt = datetime.fromisoformat(str(m["last_studied_at"]).replace("Z", "+00:00"))
                        if last_dt.tzinfo is None:
                            last_dt = last_dt.replace(tzinfo=timezone.utc)
                        if last_dt < cutoff and repeat_counts.get((tid, "review_earlier_topic"), 0) < max_rep:
                            return _make_rec(
                                t,
                                "review_earlier_topic",
                                f"It has been over {rev_days} days since you mastered '{t['title_en']}'. A quick review helps long-term retention.",
                                f"'{t['title_ur']}' میں مہارت حاصل کیے {rev_days} دن سے زیادہ ہو گئے ہیں۔ مختصر دہرائی یادداشت کو مضبوط رکھتی ہے۔",
                            )
                    except Exception:
                        pass

        # Rule 7: Next pending activity from the student's approved learning plan (respecting prerequisites)
        for plan in plans:
            if plan.get("status") != "approved":
                continue
            for act in plan.get("activities") or []:
                tid = act.get("topic_id")
                if act.get("status") == "pending" and tid in topic_by_id and tid not in excluded and tid not in postponed_topics:
                    t = topic_by_id[tid]
                    prereqs = t.get("prerequisites") or []
                    prereqs_ok = (not require_prereqs) or all(
                        mastery_map.get(p, {}).get("status") in ("developing", "mastered") for p in prereqs
                    )
                    if prereqs_ok:
                        act_type = "short_quiz" if act.get("activity_type") == "quiz" else ("basic_practice" if act.get("activity_type") == "practice" else "start_lesson")
                        return _make_rec(
                            t,
                            act_type,
                            f"Next planned step in your approved learning plan: '{t['title_en']}'.",
                            f"آپ کے منظور شدہ تعلیمی منصوبے کا اگلا مرحلہ: '{t['title_ur']}'۔",
                            plan_id=plan.get("id"),
                            plan_version=int(plan.get("active_version") or 1),
                        )

        # Rule 8: Next unmastered curriculum topic with satisfied prerequisites
        for t in candidate_topics:
            tid = t["id"]
            if tid in excluded or tid in postponed_topics:
                continue
            m = mastery_map.get(tid)
            if m and m.get("status") == "mastered":
                continue
            prereqs = t.get("prerequisites") or []
            prereqs_ok = (not require_prereqs) or all(
                mastery_map.get(p, {}).get("status") in ("developing", "mastered") for p in prereqs
            )
            if prereqs_ok:
                return _make_rec(
                    t,
                    "start_lesson" if not m else "next_topic",
                    f"Ready to explore '{t['title_en']}' based on your current progress and prerequisites.",
                    f"آپ کی موجودہ پیشرفت کی بنیاد پر اب '{t['title_ur']}' سیکھنے کا بہترین وقت ہے۔",
                )

        # Final guaranteed fallback: first available published topic (even if excluded was broad)
        fallback_t = next((t for t in candidate_topics if t["id"] not in excluded), candidate_topics[0])
        return _make_rec(
            fallback_t,
            "challenge" if mastery_map.get(fallback_t["id"], {}).get("status") == "mastered" else "start_lesson",
            f"Continue building your skills with '{fallback_t['title_en']}'.",
            f"'{fallback_t['title_ur']}' کے ساتھ اپنی تعلیمی مہارتیں مزید بہتر بنائیں۔",
        )
