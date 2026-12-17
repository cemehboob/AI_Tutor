"""Tests for diagnostic retake frequency limits and automatic stopping of prior plans."""

from __future__ import annotations

import pytest

from database.repository import AuthorizationError, LocalSQLiteRepository
from services.curriculum_service import CurriculumService
from services.plan_service import LearningPlanService


def test_retaking_diagnostic_stops_all_old_approved_plans_with_note(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "supersede.db")
    curr = CurriculumService(repo=repo)
    plan_svc = LearningPlanService(repo=repo, curriculum_service=curr)

    user = repo.signup("retest@example.com", "StrongPass123", "Usman")

    # Initial diagnostic -> approve Math & English plans
    plan_svc.propose_multi_subject_plans(user.user_id, ["math", "english"], supersede_existing=False)
    plan_svc.decide_plan(user.user_id, "math", "approved")
    plan_svc.decide_plan(user.user_id, "english", "approved")

    assert repo.get_learning_plan(user.user_id, "math")["status"] == "approved"
    assert repo.get_learning_plan(user.user_id, "english")["status"] == "approved"

    # Retake diagnostic -> stops ALL prior active/approved plans with explicit re-evaluation note
    stop_note = "Stopped automatically because the user ran the diagnostic assessment again to re-evaluate themselves."
    stopped = repo.archive_all_active_plans(user.user_id, stop_note)
    assert stopped == 2

    archived_math = repo.get_learning_plan(user.user_id, "math")
    assert archived_math["status"] == "archived"
    assert "re-evaluate" in archived_math["learner_note"]
    assert all(a["status"] == "skipped" for a in archived_math["activities"])

    # New diagnostic generates a fresh proposed plan
    new_plans = plan_svc.propose_multi_subject_plans(user.user_id, ["math"], supersede_existing=False)
    assert len(new_plans) == 1
    assert new_plans[0]["status"] == "proposed"
    assert new_plans[0]["id"] != archived_math["id"]


def test_admin_diagnostic_retake_limit_blocks_excess_attempts(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "diag_limit.db")
    curr = CurriculumService(repo=repo)
    plan_svc = LearningPlanService(repo=repo, curriculum_service=curr)

    student = repo.signup("student@example.com", "StrongPass123", "Hina")
    repo.signup("admin@example.com", "AdminPass123", "Admin")
    repo.provision_admin_trusted("admin@example.com")
    admin = repo.login("admin@example.com", "AdminPass123")

    # Student cannot change diagnostic policy
    with pytest.raises(AuthorizationError):
        repo.update_diagnostic_policy(student.user_id, student.role, 10, 1)

    # Admin configures 1 diagnostic attempt per 15 days
    repo.update_diagnostic_policy(admin.user_id, admin.role, max_attempts=1, window_days=15)

    # Before first attempt -> allowed
    e0 = plan_svc.check_diagnostic_eligibility(student.user_id)
    assert e0["allowed"] is True
    assert e0["used"] == 0
    assert e0["max_attempts"] == 1
    assert e0["window_days"] == 15

    # Simulate 1 multi-subject diagnostic session (3 subjects sharing one diagnostic_session_id)
    for sid in ("math", "english", "urdu"):
        repo.record_history(
            student.user_id, sid, None, "diagnostic_completed", "ai_led", {"diagnostic_session_id": "sess-1"}
        )

    # Now blocked with next_allowed_at populated (counted as 1 session, not 3)
    e1 = plan_svc.check_diagnostic_eligibility(student.user_id)
    assert e1["allowed"] is False
    assert e1["used"] == 1
    assert e1["next_allowed_at"] is not None


def test_plan_regeneration_stops_started_plan_and_enforces_separate_admin_limit(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "regen_limit.db")
    curr = CurriculumService(repo=repo)
    plan_svc = LearningPlanService(repo=repo, curriculum_service=curr)

    student = repo.signup("regen@example.com", "StrongPass123", "Kiran")
    repo.signup("admin@example.com", "AdminPass123", "Admin")
    repo.provision_admin_trusted("admin@example.com")
    admin = repo.login("admin@example.com", "AdminPass123")

    # Admin sets separate plan regeneration limit: 1 per 7 days (while diagnostic limit remains 2 per 7 days)
    repo.update_plan_regeneration_policy(admin.user_id, admin.role, max_attempts=1, window_days=7)
    assert repo.get_plan_regeneration_policy()["max_attempts"] == 1
    assert repo.get_diagnostic_policy()["max_attempts"] == 2

    # Create & approve an initial plan
    p1 = plan_svc.propose_plan_from_diagnostic(student.user_id, "math")
    plan_svc.decide_plan(student.user_id, "math", "approved")

    # Regenerate once -> stamps stop date on original approved plan and creates fresh proposed plan
    res = plan_svc.regenerate_subject_plan(student.user_id, "math")
    assert res["stopped_original"] is True
    assert res["plan"]["id"] != p1["id"]
    assert res["plan"]["status"] == "proposed"

    # Second regeneration attempt is blocked by the separate admin limit
    elig = plan_svc.check_plan_regeneration_eligibility(student.user_id)
    assert elig["allowed"] is False
    assert elig["used"] == 1
    assert elig["next_allowed_at"] is not None

    with pytest.raises(ValueError):
        plan_svc.regenerate_subject_plan(student.user_id, "math")
