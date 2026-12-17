"""Tests for Admin user token control, nightly 00:00 quiz generator, and per-subject approval rules."""

from __future__ import annotations

import pytest

from database.repository import AuthorizationError, LocalSQLiteRepository
from services.curriculum_service import CurriculumService
from services.quiz_generator_service import QuizGeneratorService


def test_admin_user_token_quota_control_and_overview(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "admin_ctrl.db")
    student = repo.signup("learner@example.com", "StrongPass123", "Ali")
    repo.signup("admin@example.com", "AdminPass123", "Principal")
    repo.provision_admin_trusted("admin@example.com")
    admin = repo.login("admin@example.com", "AdminPass123")

    # Student cannot update AI quotas or list all users
    with pytest.raises(AuthorizationError):
        repo.upsert_user_ai_quota(student.user_id, student.role, student.user_id, True, 999, 99999)
    with pytest.raises(AuthorizationError):
        repo.list_users_overview(student.user_id, student.role)

    # Admin can inspect users and set custom AI token/request limits
    repo.upsert_user_ai_quota(admin.user_id, admin.role, student.user_id, True, 15, 5000)
    q = repo.get_user_ai_quota(student.user_id)
    assert q["daily_request_limit"] == 15
    assert q["daily_token_limit"] == 5000

    users = repo.list_users_overview(admin.user_id, admin.role)
    assert len(users) == 2
    logs = repo.list_app_audit_logs(admin.user_id, admin.role)
    assert any(l["action"] == "update_user_ai_quota" for l in logs)


def test_nightly_quiz_generator_respects_manual_mode_and_subject_approval_rules(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "nightly.db")
    curr = CurriculumService(repo=repo)
    gen = QuizGeneratorService(repo=repo, curriculum_service=curr)

    repo.signup("admin@example.com", "AdminPass123", "Admin")
    repo.provision_admin_trusted("admin@example.com")
    admin = repo.login("admin@example.com", "AdminPass123")

    # Set mode to 'manual' -> automatic_00h trigger must NOT run
    repo.update_nightly_job_config(admin.user_id, admin.role, mode="manual")
    skipped = gen.run_generation_job(None, "admin", trigger_mode="automatic_00h")
    assert skipped["ran"] is False
    assert skipped["created_in_review"] == 0
    assert skipped["created_published"] == 0

    # Configure per-subject policies:
    # - math: require_admin_approval = False (auto-publish)
    # - english: require_admin_approval = True (hold in review)
    # - disable other subjects for clean assertion
    for subj in curr.list_subjects():
        sid = subj["id"]
        if sid == "math":
            repo.upsert_subject_generation_policy(admin.user_id, admin.role, sid, True, False)
        elif sid == "english":
            repo.upsert_subject_generation_policy(admin.user_id, admin.role, sid, True, True)
        else:
            repo.upsert_subject_generation_policy(admin.user_id, admin.role, sid, False, True)

    # Switch back to 'automatic' and simulate 00:00 UTC run
    repo.update_nightly_job_config(admin.user_id, admin.role, mode="automatic")
    res = gen.run_generation_job(None, "admin", trigger_mode="automatic_00h")
    assert res["ran"] is True
    assert res["created_published"] == 2  # math practice + math quiz auto-published
    assert res["created_in_review"] == 2  # english practice + english quiz held for admin approval

    # Verify english batches are in_review and can be published by admin
    pending = repo.list_generated_quiz_batches(status="in_review")
    assert len(pending) == 2
    assert all(b["subject_id"] == "english" for b in pending)

    repo.review_generated_quiz_batch(admin.user_id, admin.role, pending[0]["id"], "published")
    assert len(repo.list_generated_quiz_batches(status="in_review")) == 1
    assert len(repo.list_generated_quiz_batches(status="published")) == 3

    # Running generator a second time on the same day must NOT create duplicate batches/questions
    res_dup = gen.run_generation_job(admin.user_id, admin.role, trigger_mode="manual")
    assert res_dup["created_published"] == 0
    assert res_dup["created_in_review"] == 0
    assert res_dup["skipped_duplicates"] >= 4

    # Verify all generated question prompts are unique (no duplicate quiz vs practice prompts)
    all_batches = repo.list_generated_quiz_batches(limit=50)
    prompts = [q["prompt_en"] for b in all_batches for q in b["questions"]]
    assert len(prompts) == len(set(prompts))
