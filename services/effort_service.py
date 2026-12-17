"""Learner Effort Evaluation & Smart Login Auto-Resume Service.

Evaluates whether a learner put genuine effort into a lesson/task or simply opened
and bounced/switched away, using a multi-signal composite Effort Score (0-100):
  1. Active Dwell Time vs. minimum reading threshold (0-45 pts)
  2. Active Engagement Signals: Simulation Studio, Graphical Demo, AI Tutor, Bookmark (0-35 pts)
  3. Practice / Quiz Evidence: attempted or passed >= 60% (0-30 pts)

Maps the verdict directly to Learning Plan activity statuses & button colors:
  - Quick-Bounce (<20s, zero engagement) -> 'skipped'     (Red: '⚠️ Skipped — Re-Open')
  - Partial Effort (25..64 pts)          -> 'in_progress' (Amber: '⏳ In Progress')
  - Genuine Effort (>=65 pts or passed)  -> 'completed'   (Green: '✅ Completed')
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


@dataclass
class EffortEvaluation:
    score: int
    recommended_status: str  # skipped | in_progress | completed
    verdict: str  # quick_bounce | partial_effort | genuine_effort
    elapsed_seconds: int
    min_required_seconds: int
    reason: str


def evaluate_lesson_effort(
    elapsed_seconds: int,
    estimated_minutes: int = 15,
    used_simulation: bool = False,
    used_graph_demo: bool = False,
    asked_tutor: bool = False,
    bookmarked: bool = False,
    quiz_attempted: bool = False,
    quiz_passed: bool = False,
    explicit_complete: bool = False,
) -> EffortEvaluation:
    """Compute a 0-100 composite effort score and determine the fair plan activity status."""
    elapsed = max(0, int(elapsed_seconds))
    min_req = max(30, min(90, int(estimated_minutes or 15) * 3))

    # 1. Dwell time points (0-45)
    dwell_pts = int(min(45.0, (elapsed / float(min_req)) * 45.0))

    # 2. Active engagement points (0-35)
    engagement_pts = 0
    if used_simulation:
        engagement_pts += 15
    if used_graph_demo:
        engagement_pts += 10
    if asked_tutor:
        engagement_pts += 10
    if bookmarked:
        engagement_pts += 10
    engagement_pts = min(35, engagement_pts)

    # 3. Quiz/practice evidence (0-30)
    quiz_pts = 30 if quiz_passed else (15 if quiz_attempted else 0)

    total_score = min(100, dwell_pts + engagement_pts + quiz_pts)

    # Verdict & status mapping
    if quiz_passed or total_score >= 65 or (explicit_complete and (elapsed >= 30 or engagement_pts >= 15)):
        return EffortEvaluation(
            score=max(total_score, 65) if (quiz_passed or explicit_complete) else total_score,
            recommended_status="completed",
            verdict="genuine_effort",
            elapsed_seconds=elapsed,
            min_required_seconds=min_req,
            reason="Genuine learning effort verified (reading time / engagement / quiz mastery).",
        )

    if elapsed < 20 and engagement_pts == 0 and not quiz_attempted:
        return EffortEvaluation(
            score=total_score,
            recommended_status="skipped",
            verdict="quick_bounce",
            elapsed_seconds=elapsed,
            min_required_seconds=min_req,
            reason=f"Opened and switched away after only {elapsed}s without interaction (needs effort).",
        )

    return EffortEvaluation(
        score=total_score,
        recommended_status="in_progress",
        verdict="partial_effort",
        elapsed_seconds=elapsed,
        min_required_seconds=min_req,
        reason=f"Partial effort recorded ({elapsed}s studied, effort score {total_score}/100).",
    )


def resolve_login_landing_target(
    repo: Any,
    curriculum: Any,
    user_id: str,
) -> dict[str, Any]:
    """Choose the best post-login destination for an onboarded learner:

    1. Most recent valid Bookmark (lesson or paused quiz question).
    2. Top pending / in_progress activity from the learner's Personalized Learning Plan.
    3. Default Dashboard.
    """
    # Priority 1: Bookmarked lesson or paused quiz
    try:
        bookmarks = repo.list_bookmarks(user_id) or []
    except Exception:
        bookmarks = []

    for bm in bookmarks:
        tid = bm.get("topic_id")
        topic = curriculum.get_topic(tid, include_unpublished=False) if tid else None
        if not topic:
            continue
        try:
            meta = json.loads(bm.get("note") or "{}") if isinstance(bm.get("note"), str) else {}
        except Exception:
            meta = {}
        sec = meta.get("section", "lesson")
        return {
            "reason": "bookmark",
            "page": "assessments" if sec == "quiz" else "subjects",
            "subject_id": topic["subject_id"],
            "topic_id": topic["id"],
            "bookmark_meta": meta,
        }

    # Priority 2: Top pending / in_progress plan activity across user's selected subjects
    user_subjects = curriculum.list_subjects_for_user(user_id)
    for subj in user_subjects:
        sid = subj["id"]
        try:
            plan = repo.get_learning_plan(user_id, sid)
        except Exception:
            plan = None
        if not plan or plan.get("status") in ("archived", "rejected"):
            continue
        activities = sorted(
            plan.get("activities", []),
            key=lambda a: int(a.get("sequence_order", 999)),
        )
        for act in activities:
            if act.get("status") in ("in_progress", "pending"):
                if act.get("status") == "pending":
                    try:
                        repo.update_plan_activity_status(user_id, act["id"], "in_progress")
                    except Exception:
                        pass
                return {
                    "reason": "pending_plan",
                    "page": "assessments" if act.get("activity_type") == "quiz" else "subjects",
                    "subject_id": sid,
                    "topic_id": act["topic_id"],
                    "activity_id": act["id"],
                    "activity_type": act.get("activity_type", "lesson"),
                }

    return {"reason": "dashboard", "page": "dashboard"}
