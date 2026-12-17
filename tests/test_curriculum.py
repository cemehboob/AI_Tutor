"""Tests for curriculum schema validation, bilingual consistency, prerequisites, and admin publishing."""

from __future__ import annotations

import pytest

from curriculum.validator import REQUIRED_SUBJECT_IDS, validate_all_curriculum
from database.repository import AuthorizationError, LocalSQLiteRepository
from services.curriculum_service import CurriculumService


def test_curriculum_seed_validation_passes():
    report = validate_all_curriculum()
    assert report.valid, f"Curriculum errors: {report.errors}"
    assert report.subjects_checked == len(REQUIRED_SUBJECT_IDS)
    assert report.topics_checked >= 10
    assert report.questions_checked >= 15


def test_all_11_subjects_present_with_honest_readiness():
    svc = CurriculumService()
    subjects = svc.list_subjects()
    ids = {s["id"] for s in subjects}
    assert ids == REQUIRED_SUBJECT_IDS

    populated = {s["id"] for s in subjects if s["content_readiness"] == "populated"}
    assert populated == {"math", "english", "urdu"}

    structure_only = {s["id"] for s in subjects if s["content_readiness"] == "structure_only"}
    assert len(structure_only) == 8


def test_prerequisite_chain_integrity():
    svc = CurriculumService()
    pct = svc.get_topic("math_pct")
    assert pct is not None
    assert "math_frac" in pct["prerequisites"]
    frac = svc.get_topic("math_frac")
    assert frac is not None
    assert "math_div" in frac["prerequisites"]
    div = svc.get_topic("math_div")
    assert div is not None
    assert "math_mult" in div["prerequisites"]


def test_admin_curriculum_workflow_and_unauthorized_denial(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "curr.db")
    svc = CurriculumService(repo=repo)

    student = repo.signup("student@example.com", "StrongPass123", "Amina")
    admin = repo.signup("admin@example.com", "AdminPass123", "Teacher")
    assert repo.provision_admin_trusted("admin@example.com") is True
    admin_logged = repo.login("admin@example.com", "AdminPass123")
    assert admin_logged.role == "admin"

    # Student cannot publish or edit curriculum
    with pytest.raises(AuthorizationError):
        svc.admin_update_topic(
            actor_user_id=student.user_id,
            actor_role=student.role,
            topic_id="math_mult",
            updates={"title_en": "Hacked Title"},
            new_status="published",
        )

    # Admin can move a topic to draft (hiding it from learners) and then publish v2
    draft = svc.admin_update_topic(
        actor_user_id=admin_logged.user_id,
        actor_role=admin_logged.role,
        topic_id="math_mult",
        updates={"title_en": "Multiplication Basics (v2 Draft)"},
        new_status="draft",
        change_summary="Draft revision",
    )
    assert draft["status"] == "draft"
    assert draft["curriculum_version"] == 2
    assert svc.get_topic("math_mult", include_unpublished=False) is None
    assert svc.get_topic("math_mult", include_unpublished=True) is not None

    published = svc.admin_update_topic(
        actor_user_id=admin_logged.user_id,
        actor_role=admin_logged.role,
        topic_id="math_mult",
        updates={"title_en": "Multiplication Basics (Published v3)"},
        new_status="published",
        change_summary="Approved and published",
    )
    assert published["status"] == "published"
    assert published["curriculum_version"] == 3
    assert svc.get_topic("math_mult", include_unpublished=False)["title_en"] == "Multiplication Basics (Published v3)"

    logs = repo.list_curriculum_audit_logs(admin_logged.user_id, admin_logged.role)
    assert len(logs) >= 2
