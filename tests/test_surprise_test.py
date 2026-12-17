"""Tests for 20-topic curriculum coverage and adaptive AI Surprise Tests + improvement metrics."""

from __future__ import annotations

from database.repository import LocalSQLiteRepository
from services.curriculum_service import CurriculumService
from services.surprise_test_service import SurpriseTestService


def test_every_subject_has_20_published_topics():
    curr = CurriculumService()
    subjects = curr.list_subjects()
    assert len(subjects) == 11
    for subj in subjects:
        topics = curr.list_all_topics(subject_id=subj["id"], include_unpublished=False)
        assert len(topics) == 20, f"Subject {subj['id']} has {len(topics)} topics, expected 20"


def test_surprise_test_adapts_to_age_subjects_and_computes_improvement(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "surp.db")
    curr = CurriculumService(repo=repo)
    surp = SurpriseTestService(repo=repo, curriculum_service=curr)

    user = repo.signup("surp@example.com", "StrongPass123", "Nadia")
    repo.update_profile_and_onboarding(
        user.user_id,
        user.user_id,
        {
            "display_name": "Nadia",
            "age_range": "14-17",
            "preferred_language": "en",
            "current_learning_mode": "ai_led",
            "subjects_of_interest": ["math", "physics", "computer_fundamentals"],
        },
    )

    pack = surp.build_surprise_test(user.user_id, count=5, attempt_nonce="run-1", test_format="quiz")
    assert pack["age_range"] == "14-17"
    assert pack["test_format"] == "quiz"
    assert len(pack["questions"]) == 5
    assert set(pack["subjects_covered"]).issubset({"math", "physics", "computer_fundamentals"})

    pack_written = surp.build_surprise_test(user.user_id, count=5, attempt_nonce="run-2", test_format="written")
    assert pack_written["test_format"] == "written"
    assert len(pack_written["questions"]) == 3
    assert all(q["question_type"] == "short_answer" for q in pack_written["questions"])

    pack_reading = surp.build_surprise_test(user.user_id, count=5, attempt_nonce="run-3", test_format="reading")
    assert pack_reading["test_format"] == "reading"
    assert pack_reading["reading_passage"] is not None
    assert len(pack_reading["questions"]) == 3

    # Save two tests showing genuine improvement (+30%)
    repo.save_assessment_attempt(
        user.user_id, "surprise_math", "math", None, "test", "t1", 1, 3.0, 5.0, 60.0, 0, [], {}
    )
    repo.save_assessment_attempt(
        user.user_id, "surprise_math", "math", None, "test", "t2", 1, 4.5, 5.0, 90.0, 0, [], {}
    )
    attempts = repo.list_assessment_attempts(user.user_id)
    stats = surp.compute_improvement_stats(attempts)
    assert stats["surprise_tests_count"] == 2
    assert stats["first_pct"] == 60.0
    assert stats["latest_pct"] == 90.0
    assert stats["improvement_delta"] == 30.0


def test_daily_study_time_accumulates_across_multiple_login_sessions(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "timer.db")
    user = repo.signup("timer@example.com", "StrongPass123", "Saad")

    # Session 1: student studies 10 minutes (600s) then logs out
    repo.upsert_study_session(user.user_id, "sess-morning", 600)
    assert repo.get_today_study_seconds(user.user_id) == 600

    # Session 2: student logs back in later the same day and studies 20 minutes (1200s)
    assert repo.get_today_study_seconds(user.user_id, exclude_session_id="sess-afternoon") == 600
    repo.upsert_study_session(user.user_id, "sess-afternoon", 1200)

    # Total accumulated time today = 30 minutes (1800s)
    assert repo.get_today_study_seconds(user.user_id) == 1800


def test_consecutive_missed_surprise_tests_escalation_and_reset(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "missed.db")
    curr = CurriculumService(repo=repo)
    surp = SurpriseTestService(repo=repo, curriculum_service=curr)

    user = repo.signup("miss@example.com", "StrongPass123", "Omer")
    assert surp.count_consecutive_missed(user.user_id) == 0

    # Miss 3 consecutive times -> triggers warning state (count == 3)
    assert surp.record_missed_surprise_test(user.user_id) == 1
    assert surp.record_missed_surprise_test(user.user_id) == 2
    assert surp.record_missed_surprise_test(user.user_id) == 3

    # Miss 4th time -> triggers mandatory auto-launch (count >= 4)
    assert surp.record_missed_surprise_test(user.user_id) == 4

    # Completing a surprise test resets consecutive missed count to 0
    repo.record_history(user.user_id, "math", None, "quiz_completed", "ai_led", {"type": "surprise_quiz", "percentage": 80.0})
    assert surp.count_consecutive_missed(user.user_id) == 0
