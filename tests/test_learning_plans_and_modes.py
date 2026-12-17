"""Tests for learning plans, versioning, mode switching, Knowledge Map, and AI Learning Mentor."""

from __future__ import annotations

from database.repository import LocalSQLiteRepository
from services.curriculum_service import CurriculumService
from services.mastery_service import MasteryService
from services.mentor_service import MentorService
from services.plan_service import LearningPlanService
from services.progress_service import ProgressService


def test_plan_lifecycle_versioning_and_mode_switch_preserves_history(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "plan.db")
    curr = CurriculumService(repo=repo)
    plan_svc = LearningPlanService(repo=repo, curriculum_service=curr)
    mastery_svc = MasteryService(repo=repo, curriculum_service=curr)
    progress_svc = ProgressService(repo=repo, curriculum_service=curr)
    mentor_svc = MentorService(repo=repo, curriculum_service=curr, provider_manager=None)

    user = repo.signup("zara@example.com", "Password123!", "Zara")
    repo.update_profile_and_onboarding(
        user.user_id,
        user.user_id,
        {
            "display_name": "Zara",
            "age_range": "10-13",
            "preferred_language": "en",
            "current_learning_mode": "ai_led",
            "subjects_of_interest": ["math"],
            "daily_study_minutes": 30,
            "study_days_per_week": 5,
        },
    )

    # Propose plan from diagnostic scores (gap in math_mult, strength in math_place_value)
    plan_v1 = plan_svc.propose_plan_from_diagnostic(
        user.user_id,
        "math",
        per_topic_scores={
            "math_place_value": {"earned": 1.0, "possible": 1.0},
            "math_mult": {"earned": 0.0, "possible": 1.0},
        },
    )
    assert plan_v1["status"] == "proposed"
    assert plan_v1["active_version"] == 1
    assert len(plan_v1["activities"]) >= 4

    # Approve plan -> creates v2
    plan_v2 = plan_svc.decide_plan(user.user_id, "math", "approved", learner_note="Looks good")
    assert plan_v2["status"] == "approved"
    assert plan_v2["active_version"] == 2
    assert len(plan_v2["versions"]) == 2

    # Record mastery evidence & switch mode to student_led -> history and mastery preserved
    mastery_svc.record_evidence_and_recompute(user.user_id, "math_mult", "quiz", None, 0.4, 1, 2)
    repo.update_learning_mode(user.user_id, "student_led")

    summary = progress_svc.get_dashboard_summary(user.user_id)
    assert summary["topics_studied"] == 1
    assert summary["needs_revision_count"] == 1

    # Knowledge map reflects real status and prerequisite edges
    kmap = progress_svc.build_knowledge_map(user.user_id, "math")
    assert len(kmap["nodes"]) >= 5
    assert ("math_mult", "math_div") in kmap["edges"]
    mult_node = [n for n in kmap["nodes"] if n["id"] == "math_mult"][0]
    assert mult_node["status"] == "needs_revision"

    # Mentor check-in uses ONLY persisted evidence
    checkin = mentor_svc.generate_checkin(user.user_id, language="en", use_ai=False)
    assert "math_mult" in checkin["evidence_snapshot"]["needs_revision_topics"]
    assert checkin["provider_used"] == "deterministic"


def test_bookmark_upsert_and_resume_metadata(tmp_path):
    import json

    repo = LocalSQLiteRepository(tmp_path / "bm.db")
    user = repo.signup("bm@example.com", "StrongPass123", "Areeba")

    lesson_note = json.dumps({"section": "lesson", "subject_id": "math", "topic_id": "math_mult"})
    repo.upsert_bookmark(user.user_id, "math_mult", note=lesson_note)
    bms = repo.list_bookmarks(user.user_id)
    assert len(bms) == 1
    assert json.loads(bms[0]["note"])["section"] == "lesson"

    # Update same topic bookmark to paused quiz question #2 with draft answers
    quiz_note = json.dumps(
        {
            "section": "quiz",
            "subject_id": "math",
            "topic_id": "math_mult",
            "question_id": "q_math_mult_2",
            "question_number": 2,
            "draft_answers": {"q_math_mult_1": "C"},
        }
    )
    repo.upsert_bookmark(user.user_id, "math_mult", note=quiz_note)
    bms2 = repo.list_bookmarks(user.user_id)
    assert len(bms2) == 1
    parsed = json.loads(bms2[0]["note"])
    assert parsed["section"] == "quiz"
    assert parsed["question_number"] == 2
    assert parsed["draft_answers"]["q_math_mult_1"] == "C"

    repo.remove_bookmark(user.user_id, "math_mult")
    assert repo.list_bookmarks(user.user_id) == []


def test_plan_activity_open_to_in_progress_and_auto_complete(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "plan_prog.db")
    curr = CurriculumService(repo=repo)
    plan_svc = LearningPlanService(repo, curr)

    user = repo.signup("planflow@example.com", "StrongPass123", "Hina")
    plan = plan_svc.propose_plan_from_diagnostic(user.user_id, "math")
    lesson_act = next(a for a in plan["activities"] if a["activity_type"] == "lesson")
    quiz_act = next(a for a in plan["activities"] if a["activity_type"] == "quiz" and a["topic_id"] == lesson_act["topic_id"])
    assert lesson_act["status"] == "pending"

    # Clicking Open transitions pending -> in_progress
    repo.update_plan_activity_status(user.user_id, lesson_act["id"], "in_progress")
    open_act = plan_svc.get_open_activity_for_topic(user.user_id, "math", lesson_act["topic_id"], ("lesson", "revision"))
    assert open_act is not None
    assert open_act["status"] == "in_progress"

    # Completing the lesson marks it completed
    done_lesson = plan_svc.mark_matching_activity_completed(user.user_id, "math", lesson_act["topic_id"], ("lesson", "revision"))
    assert lesson_act["id"] in done_lesson

    # Submitting the quiz marks the quiz activity completed automatically
    done_quiz = plan_svc.mark_matching_activity_completed(user.user_id, "math", quiz_act["topic_id"], ("quiz", "practice"))
    assert quiz_act["id"] in done_quiz

    refreshed = repo.get_learning_plan(user.user_id, "math")
    status_by_id = {a["id"]: a["status"] for a in refreshed["activities"]}
    assert status_by_id[lesson_act["id"]] == "completed"
    assert status_by_id[quiz_act["id"]] == "completed"


def test_removing_subject_from_preferences_closes_open_plans_and_tasks(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "subj_change.db")
    curr = CurriculumService(repo=repo)
    plan_svc = LearningPlanService(repo, curr)

    user = repo.signup("change@example.com", "StrongPass123", "Saad")
    plan_svc.propose_multi_subject_plans(user.user_id, ["math", "physics"], supersede_existing=False)
    plan_svc.decide_plan(user.user_id, "math", "approved")
    plan_svc.decide_plan(user.user_id, "physics", "approved")

    phys_plan = repo.get_learning_plan(user.user_id, "physics")
    acts = phys_plan["activities"]
    # Mark first task completed, second task in_progress, rest remain pending
    repo.update_plan_activity_status(user.user_id, acts[0]["id"], "completed")
    repo.update_plan_activity_status(user.user_id, acts[1]["id"], "in_progress")

    # User removes 'physics' from Subjects of Interest (keeps only 'math')
    res = plan_svc.close_plans_for_removed_subjects(user.user_id, ["math"])
    assert "physics" in res["closed_subjects"]
    assert "math" not in res["closed_subjects"]
    assert res["closed_tasks_count"] == len(acts) - 1

    # Verify physics plan is archived and NO task remains pending or in_progress (completed preserved)
    phys_after = repo.get_learning_plan(user.user_id, "physics")
    assert phys_after["status"] == "archived"
    after_statuses = {a["id"]: a["status"] for a in phys_after["activities"]}
    assert after_statuses[acts[0]["id"]] == "completed"
    assert after_statuses[acts[1]["id"]] == "skipped"
    assert all(s not in ("pending", "in_progress") for s in after_statuses.values())

    # Verify kept subject ('math') remains approved and untouched
    math_after = repo.get_learning_plan(user.user_id, "math")
    assert math_after["status"] == "approved"
