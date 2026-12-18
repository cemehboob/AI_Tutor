"""Comprehensive automated tests for AI Surprise Tests, Academic Performance & Engagement Intelligence."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from database.repository import AuthorizationError, DuplicateSubmissionError, LocalSQLiteRepository
from services.curriculum_service import CurriculumService
from services.mastery_service import MasteryService
from services.scoring_service import ScoringService
from services.surprise_test_service import SurpriseTestService


def _setup_env(tmp_path: Path):
    repo = LocalSQLiteRepository(str(tmp_path / "surp_intel.db"))
    curriculum = CurriculumService(repo=repo)
    mastery = MasteryService(repo=repo, curriculum_service=curriculum)
    scoring = ScoringService()
    svc = SurpriseTestService(repo=repo, curriculum_service=curriculum, provider_manager=None)
    student = repo.signup("student1@example.com", "StrongPass123", "Student One", "en")
    student2 = repo.signup("student2@example.com", "StrongPass123", "Student Two", "ur")
    admin = repo.signup("admin1@example.com", "StrongPass123", "Admin One", "en")
    # Promote admin directly in local SQLite for test fixture
    with repo._connect() as conn:
        conn.execute("UPDATE profiles SET role = 'admin' WHERE id = ?", (admin.user_id,))
    admin.role = "admin"
    return repo, curriculum, mastery, scoring, svc, student, student2, admin


def _cover_topic(repo: LocalSQLiteRepository, user_id: str, subject_id: str, topic_id: str) -> None:
    repo.record_history(user_id, subject_id, topic_id, "lesson_viewed", "student_led", {"source": "test"})


def test_only_covered_topics_and_student_only_assignment(tmp_path: Path):
    repo, curriculum, _, _, svc, student, _, admin = _setup_env(tmp_path)

    # 0 covered topics -> MUST NOT assign any surprise test (never assess unintroduced curriculum topics!)
    assert svc.evaluate_and_maybe_assign(student.user_id) is None
    assert repo.list_surprise_assignments(student.user_id) == []

    # Cover one Math topic
    math_topics = curriculum.list_all_topics(subject_id="math", include_unpublished=False)
    covered_tid = math_topics[0]["id"]
    _cover_topic(repo, student.user_id, "math", covered_tid)

    # Admin should never be auto-assigned student surprise tests
    _cover_topic(repo, admin.user_id, "math", covered_tid)
    assert svc.evaluate_and_maybe_assign(admin.user_id) is None

    # Student gets assigned a validated test grounded STRICTLY in covered_tid
    now = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
    assigned = svc.evaluate_and_maybe_assign(student.user_id, now_utc=now)
    assert assigned is not None
    assert assigned["status"] == "pending"
    assert assigned["subject_id"] == "math"
    assert set(assigned["topic_ids"]) == {covered_tid}
    assert all(q["topic_id"] == covered_tid for q in assigned["questions"])

    # Default availability window is exactly 48 hours
    exp_dt = SurpriseTestService._parse_utc(assigned["expires_at"])
    assert exp_dt == now + timedelta(hours=48)


def test_cross_student_isolation(tmp_path: Path):
    repo, curriculum, _, _, svc, student1, student2, _ = _setup_env(tmp_path)
    math_tid = curriculum.list_all_topics(subject_id="math", include_unpublished=False)[0]["id"]
    _cover_topic(repo, student1.user_id, "math", math_tid)
    assigned = svc.evaluate_and_maybe_assign(student1.user_id)
    assert assigned is not None

    with pytest.raises(AuthorizationError):
        repo.list_surprise_assignments(student2.user_id, target_user_id=student1.user_id)
    with pytest.raises(AuthorizationError):
        repo.get_surprise_assignment(student2.user_id, assigned["id"])
    with pytest.raises(AuthorizationError):
        repo.update_surprise_assignment(student2.user_id, assigned["id"], {"status": "cancelled"})


def test_question_validation_and_deduplication():
    raw_qs = [
        {
            "id": "q1", "subject_id": "math", "topic_id": "math_t1", "question_type": "mcq",
            "prompt_en": "What is 2 + 2?", "options": [{"key": "A", "en": "3"}, {"key": "B", "en": "4"}],
            "correct_answer": "B", "points": 1.0,
        },
        # Duplicate prompt
        {
            "id": "q2", "subject_id": "math", "topic_id": "math_t1", "question_type": "mcq",
            "prompt_en": "what is  2 + 2?", "options": [{"key": "A", "en": "3"}, {"key": "B", "en": "4"}],
            "correct_answer": "B", "points": 1.0,
        },
        # Invalid answer key
        {
            "id": "q3", "subject_id": "math", "topic_id": "math_t1", "question_type": "mcq",
            "prompt_en": "What is 3 + 3?", "options": [{"key": "A", "en": "5"}, {"key": "B", "en": "6"}],
            "correct_answer": "Z", "points": 1.0,
        },
        # Missing topic_id
        {
            "id": "q4", "subject_id": "math", "topic_id": "", "question_type": "true_false",
            "prompt_en": "5 > 2", "correct_answer": "TRUE", "points": 1.0,
        },
    ]
    valid, errors = SurpriseTestService.validate_generated_questions(raw_qs, "mcq")
    assert len(valid) == 1
    assert valid[0]["id"] == "q1"
    assert len(errors) == 3


def test_48h_expiry_custom_expiry_and_frequency_safeguards(tmp_path: Path):
    repo, curriculum, _, _, svc, student, _, admin = _setup_env(tmp_path)
    math_tid = curriculum.list_all_topics(subject_id="math", include_unpublished=False)[0]["id"]
    _cover_topic(repo, student.user_id, "math", math_tid)

    t0 = datetime(2026, 6, 1, 8, 0, tzinfo=timezone.utc)
    a1 = svc.evaluate_and_maybe_assign(student.user_id, now_utc=t0)
    assert a1 is not None

    # Within min_interval_hours (48h) -> MUST NOT assign a second test
    assert svc.evaluate_and_maybe_assign(student.user_id, now_utc=t0 + timedelta(hours=12)) is None

    # Reminders: 24h first reminder & 6h final reminder
    rem_24 = svc.get_active_reminders(student.user_id, now_utc=t0 + timedelta(hours=25))
    assert rem_24 and rem_24[0]["kind"] == "first_reminder"
    rem_44 = svc.get_active_reminders(student.user_id, now_utc=t0 + timedelta(hours=44))
    assert rem_44 and rem_44[0]["kind"] == "final_reminder"

    # At 48h+1m -> pending test expires and becomes 'skipped'
    reconciled = svc.reconcile_expiries(student.user_id, now_utc=t0 + timedelta(hours=48, minutes=1))
    assert reconciled[0]["status"] == "skipped"
    assert reconciled[0]["expiry_reason"] == "unattempted_before_expiry"

    # Cannot start a skipped/expired test
    with pytest.raises(ValueError):
        svc.start_assignment(student.user_id, a1["id"], now_utc=t0 + timedelta(hours=49))

    # Admin updates availability window to 72 hours & min_interval_hours to 24 hours
    repo.update_surprise_test_config(
        admin.user_id, admin.role, {"availability_hours": 72, "min_interval_hours": 24}
    )
    a2 = svc.evaluate_and_maybe_assign(student.user_id, now_utc=t0 + timedelta(hours=50))
    assert a2 is not None
    assert SurpriseTestService._parse_utc(a2["expires_at"]) == (t0 + timedelta(hours=50 + 72))


def test_in_progress_grace_window_and_technical_interruption(tmp_path: Path):
    repo, curriculum, mastery, scoring, svc, student, _, _ = _setup_env(tmp_path)
    math_tid = curriculum.list_all_topics(subject_id="math", include_unpublished=False)[0]["id"]
    _cover_topic(repo, student.user_id, "math", math_tid)

    t0 = datetime(2026, 6, 1, 8, 0, tzinfo=timezone.utc)
    a = svc.evaluate_and_maybe_assign(student.user_id, now_utc=t0)
    assert a is not None

    # Student starts 3 minutes before 48h expiry
    start_t = t0 + timedelta(hours=47, minutes=57)
    started = svc.start_assignment(student.user_id, a["id"], now_utc=start_t)
    assert started["status"] == "in_progress"

    # Save draft answers and simulate technical interruption -> NOT marked as skipped!
    draft = {a["questions"][0]["id"]: a["questions"][0].get("correct_answer") or "My explanation"}
    svc.save_draft_answers(student.user_id, a["id"], draft)
    interrupted = svc.mark_technical_interruption(student.user_id, a["id"], "network_drop", now_utc=start_t + timedelta(minutes=1))
    assert interrupted["status"] == "interrupted"
    assert interrupted["draft_answers"] == draft

    # Resume and submit 5 minutes after started (2 minutes AFTER expires_at, still inside 12-min duration grace window!)
    resumed = svc.start_assignment(student.user_id, a["id"], now_utc=start_t + timedelta(minutes=2))
    assert resumed["status"] == "in_progress"

    submit_t = t0 + timedelta(hours=48, minutes=2)
    completed = svc.submit_assignment(
        student.user_id, a["id"], draft, "tok-unique-1", scoring, mastery, now_utc=submit_t
    )
    assert completed["status"] == "attempted"
    assert completed["max_marks"] > 0

    # Duplicate submission with same or new token is strictly blocked
    with pytest.raises(DuplicateSubmissionError):
        svc.submit_assignment(student.user_id, a["id"], draft, "tok-unique-1", scoring, mastery, now_utc=submit_t)
    with pytest.raises(DuplicateSubmissionError):
        svc.submit_assignment(student.user_id, a["id"], draft, "tok-unique-2", scoring, mastery, now_utc=submit_t)

    # Single surprise test MUST NOT independently declare mastery (MasteryService requires attempts >= 2)
    m_rows = {m["topic_id"]: m for m in repo.list_topic_mastery(student.user_id)}
    assert math_tid in m_rows
    assert m_rows[math_tid]["status"] != "mastered"


def test_scoring_formulas_exclude_skipped_and_compute_participation(tmp_path: Path):
    # Verify exact Section 7 & Section 9 formulas on realistic mixed assignments
    assignments = [
        # Attempted Math: 8 / 10 (80%)
        {
            "id": "a1", "subject_id": "math", "status": "attempted",
            "marks_obtained": 8.0, "max_marks": 10.0, "percentage_score": 80.0,
            "submitted_at": "2026-06-01T10:00:00+00:00",
            "result_summary": {"topic_breakdown": {"math_t1": {"title": "Fractions", "earned": 8.0, "possible": 10.0}}},
        },
        # Attempted English: 9 / 10 (90%)
        {
            "id": "a2", "subject_id": "english", "status": "attempted",
            "marks_obtained": 9.0, "max_marks": 10.0, "percentage_score": 90.0,
            "submitted_at": "2026-06-03T10:00:00+00:00",
            "result_summary": {"topic_breakdown": {"eng_t1": {"title": "Grammar", "earned": 9.0, "possible": 10.0}}},
        },
        # Skipped Math -> MUST NOT count as 0% in Math or Overall!
        {"id": "a3", "subject_id": "math", "status": "skipped", "marks_obtained": None, "max_marks": None},
        # Pending Science -> MUST NOT affect academic score or participation denominator!
        {"id": "a4", "subject_id": "science", "status": "pending", "marks_obtained": None, "max_marks": None},
        # Cancelled -> excluded from both!
        {"id": "a5", "subject_id": "math", "status": "cancelled", "marks_obtained": None, "max_marks": None},
        # Interrupted -> excluded from skipped & participation denominator!
        {"id": "a6", "subject_id": "urdu", "status": "interrupted", "marks_obtained": None, "max_marks": None},
    ]

    analytics = SurpriseTestService.compute_performance_analytics(assignments)
    # Overall = (8 + 9) / (10 + 10) * 100 = 85.0% (NOT diluted by skipped/pending/cancelled/interrupted!)
    assert analytics["overall_score"] == 85.0
    assert analytics["average_score"] == 85.0
    subj_map = {s["subject_id"]: s["score_pct"] for s in analytics["subject_performance"]}
    assert subj_map["math"] == 80.0
    assert subj_map["english"] == 90.0
    assert "science" not in subj_map

    # Participation = 2 attempted / (2 attempted + 1 skipped + 0 expired) = 66.7%
    assert analytics["eligible_for_participation"] == 3
    assert analytics["participation_rate"] == 66.7
    assert analytics["trend"] == "improving"

    # Insights must be supportive and non-shaming
    insights = SurpriseTestService.generate_engagement_insights(analytics, language="en")
    joined = " ".join(
        insights["academic_understanding"] + insights["learning_participation"] + insights["recommendations"]
    ).lower()
    for banned in ("lazy", "careless", "uninterested", "punish", "fail"):
        assert banned not in joined

    # Empty data handling
    empty_a = SurpriseTestService.compute_performance_analytics([])
    assert empty_a["overall_score"] is None
    assert empty_a["participation_rate"] is None


def test_timezone_conversion_and_admin_override_auditing(tmp_path: Path):
    repo, curriculum, _, _, svc, student, _, admin = _setup_env(tmp_path)
    # UTC -> Asia/Karachi (+05:00)
    local_str = SurpriseTestService.format_local_timestamp("2026-06-01T10:00:00+00:00", "Asia/Karachi")
    assert local_str == "2026-06-01 15:00"

    math_tid = curriculum.list_all_topics(subject_id="math", include_unpublished=False)[0]["id"]
    _cover_topic(repo, student.user_id, "math", math_tid)
    a = svc.evaluate_and_maybe_assign(student.user_id)
    assert a is not None

    # Student cannot execute admin override
    with pytest.raises(AuthorizationError):
        svc.admin_override_assignment(student.user_id, "student", a["id"], "cancel", "hack")

    # Admin cancels and reassigns with audit trail
    cancelled = svc.admin_override_assignment(admin.user_id, "admin", a["id"], "cancel", "Duplicate schedule")
    assert cancelled["status"] == "cancelled"
    reassigned = svc.admin_override_assignment(admin.user_id, "admin", a["id"], "reassign", "Connectivity outage")
    assert reassigned["status"] == "pending"
    assert reassigned["reassigned_from_id"] == a["id"]

    # Aggregate-only admin analytics never exposes private student answers
    agg = repo.get_admin_surprise_test_analytics(admin.user_id, "admin")
    assert agg["total_assigned"] == 2
    assert agg["total_cancelled"] == 1
    assert agg["total_pending"] == 1
    assert "answers" not in agg

    # Audit log recorded both admin actions
    logs = repo.list_app_audit_logs(admin.user_id, "admin", limit=20)
    actions = [l["action"] for l in logs]
    assert "surprise_test_cancel" in actions
    assert "surprise_test_reassign" in actions
