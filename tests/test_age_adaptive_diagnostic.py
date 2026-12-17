"""Tests for age-adaptive, randomized, multi-subject diagnostics and full learning plans."""

from __future__ import annotations

from database.repository import LocalSQLiteRepository
from services.curriculum_service import CurriculumService
from services.plan_service import LearningPlanService


def test_diagnostic_varies_by_age_group_and_covers_all_selected_subjects():
    curr = CurriculumService()
    subjects = ["math", "english", "urdu"]

    qs_young = curr.get_age_adaptive_diagnostic_questions(
        subject_ids=subjects, age_range="6-9", user_seed="user-young-1", questions_per_subject=3
    )
    qs_older = curr.get_age_adaptive_diagnostic_questions(
        subject_ids=subjects, age_range="14-17", user_seed="user-older-1", questions_per_subject=3
    )

    # Both cover all 3 selected subjects
    assert {q["subject_id"] for q in qs_young} == {"math", "english", "urdu"}
    assert {q["subject_id"] for q in qs_older} == {"math", "english", "urdu"}
    assert len(qs_young) == 9
    assert len(qs_older) == 9

    # Different age groups receive distinct age-tailored questions
    young_ids = {q["id"] for q in qs_young}
    older_ids = {q["id"] for q in qs_older}
    assert young_ids != older_ids


def test_different_users_get_different_randomized_question_order_or_selection():
    curr = CurriculumService()
    qs_a = curr.get_age_adaptive_diagnostic_questions(
        subject_ids=["math", "english", "urdu"], age_range="10-13", user_seed="user-A-attempt-1", questions_per_subject=3
    )
    qs_b = curr.get_age_adaptive_diagnostic_questions(
        subject_ids=["math", "english", "urdu"], age_range="10-13", user_seed="user-B-attempt-1", questions_per_subject=3
    )
    assert [q["id"] for q in qs_a] != [q["id"] for q in qs_b]


def test_multi_subject_plan_generation_covers_all_selected_subjects(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "multi_plan.db")
    curr = CurriculumService(repo=repo)
    plan_svc = LearningPlanService(repo=repo, curriculum_service=curr)

    user = repo.signup("multi@example.com", "Password123!", "Hamza")
    chosen_6 = ["math", "english", "urdu", "physics", "biology", "computer_fundamentals"]
    qs = curr.get_age_adaptive_diagnostic_questions(
        subject_ids=chosen_6, age_range="18+", user_seed="hamza-6-subj", questions_per_subject=2
    )
    assert {q["subject_id"] for q in qs} == set(chosen_6)

    plans = plan_svc.propose_multi_subject_plans(
        actor_user_id=user.user_id,
        subject_ids=chosen_6,
        per_topic_scores={
            "math_mult": {"earned": 0.0, "possible": 1.0},
            "eng_nouns_pronouns": {"earned": 1.0, "possible": 1.0},
            "urdu_ism_fail": {"earned": 0.0, "possible": 1.0},
            "phy_measurement": {"earned": 1.0, "possible": 1.0},
            "bio_cells": {"earned": 0.0, "possible": 1.0},
            "comp_hardware_software": {"earned": 1.0, "possible": 1.0},
        },
        study_days_per_week=5,
    )
    assert {p["subject_id"] for p in plans} == set(chosen_6)
    for p in plans:
        assert len(p["activities"]) >= 2
