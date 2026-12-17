"""Tests for Effort Evaluation (Quick-Bounce vs Genuine Effort) and Login Auto-Resume."""

from __future__ import annotations

import json

from database.repository import LocalSQLiteRepository
from services.curriculum_service import CurriculumService
from services.effort_service import evaluate_lesson_effort, resolve_login_landing_target
from services.plan_service import LearningPlanService


def test_effort_evaluator_distinguishes_quick_bounce_partial_and_genuine_effort():
    # 1. Just opened & switched away in 5s with zero interaction -> skipped (quick_bounce)
    ev_bounce = evaluate_lesson_effort(elapsed_seconds=5, estimated_minutes=15)
    assert ev_bounce.recommended_status == "skipped"
    assert ev_bounce.verdict == "quick_bounce"
    assert ev_bounce.score < 25

    # 2. Partial reading (30s, no quiz/simulation yet) -> in_progress (partial_effort)
    ev_partial = evaluate_lesson_effort(elapsed_seconds=30, estimated_minutes=15)
    assert ev_partial.recommended_status == "in_progress"
    assert ev_partial.verdict == "partial_effort"

    # 3. Genuine effort (60s + simulation + tutor) -> completed
    ev_genuine = evaluate_lesson_effort(
        elapsed_seconds=60,
        estimated_minutes=15,
        used_simulation=True,
        asked_tutor=True,
    )
    assert ev_genuine.recommended_status == "completed"
    assert ev_genuine.verdict == "genuine_effort"
    assert ev_genuine.score >= 65

    # 4. Passed quiz automatically proves mastery/effort -> completed
    ev_quiz = evaluate_lesson_effort(elapsed_seconds=10, quiz_attempted=True, quiz_passed=True)
    assert ev_quiz.recommended_status == "completed"
    assert ev_quiz.verdict == "genuine_effort"

    # 5. Clicking Mark Completed after only 5s without engagement is NOT accepted as genuine effort
    ev_premature = evaluate_lesson_effort(elapsed_seconds=5, explicit_complete=True)
    assert ev_premature.verdict != "genuine_effort"

    # 6. Clicking Mark Completed after >= 30s IS accepted
    ev_valid_click = evaluate_lesson_effort(elapsed_seconds=35, explicit_complete=True)
    assert ev_valid_click.recommended_status == "completed"
    assert ev_valid_click.verdict == "genuine_effort"


def test_login_auto_resume_prioritizes_bookmark_then_top_pending_plan_then_dashboard(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "resume.db")
    curr = CurriculumService(repo=repo)
    plan_svc = LearningPlanService(repo, curr)

    user = repo.signup("resume@example.com", "StrongPass123", "Zara")
    repo.update_profile_and_onboarding(
        user.user_id,
        user.user_id,
        {
            "display_name": "Zara",
            "preferred_language": "en",
            "age_range": "10-13",
            "subjects_of_interest": ["math"],
            "daily_study_minutes": 30,
            "current_learning_mode": "student_led",
        },
    )

    # No bookmarks and no plan yet -> lands on dashboard
    t0 = resolve_login_landing_target(repo, curr, user.user_id)
    assert t0["reason"] == "dashboard"
    assert t0["page"] == "dashboard"

    # Create a learning plan -> login automatically opens top pending lesson & marks it in_progress!
    plan = plan_svc.propose_plan_from_diagnostic(user.user_id, "math")
    top_act = sorted(plan["activities"], key=lambda a: a["sequence_order"])[0]
    assert top_act["status"] == "pending"

    t1 = resolve_login_landing_target(repo, curr, user.user_id)
    assert t1["reason"] == "pending_plan"
    assert t1["topic_id"] == top_act["topic_id"]
    assert t1["page"] == ("assessments" if top_act["activity_type"] == "quiz" else "subjects")
    refreshed = repo.get_learning_plan(user.user_id, "math")
    assert refreshed["activities"][0]["status"] == "in_progress"

    # Add a paused quiz bookmark -> bookmark takes top priority on login!
    bm_note = json.dumps({"section": "quiz", "subject_id": "math", "topic_id": "math_frac", "question_number": 2})
    repo.upsert_bookmark(user.user_id, "math_frac", note=bm_note)
    t2 = resolve_login_landing_target(repo, curr, user.user_id)
    assert t2["reason"] == "bookmark"
    assert t2["page"] == "assessments"
    assert t2["topic_id"] == "math_frac"
    assert t2["bookmark_meta"]["question_number"] == 2


def test_per_user_daily_study_timer_isolation_and_local_date_reset(tmp_path):
    from datetime import datetime, timedelta, timezone

    repo = LocalSQLiteRepository(tmp_path / "timers.db")
    u1 = repo.signup("user1@example.com", "StrongPass123", "User One")
    u2 = repo.signup("user2@example.com", "StrongPass123", "User Two")

    repo.upsert_study_session(u1.user_id, "sess-u1-a", 600)
    repo.upsert_study_session(u1.user_id, "sess-u1-b", 300)
    repo.upsert_study_session(u2.user_id, "sess-u2-a", 120)

    # Each user sees ONLY their own accumulated study time
    today_start = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    assert repo.get_today_study_seconds(u1.user_id, since_utc_iso=today_start) == 900
    assert repo.get_today_study_seconds(u2.user_id, since_utc_iso=today_start) == 120

    # When User 1's local date rolls forward past current session timestamps, ONLY User 1 resets to 0
    tomorrow_start = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    assert repo.get_today_study_seconds(u1.user_id, since_utc_iso=tomorrow_start) == 0
    # User 2 in an earlier timezone still sees their 120s for their current local day
    assert repo.get_today_study_seconds(u2.user_id, since_utc_iso=today_start) == 120
