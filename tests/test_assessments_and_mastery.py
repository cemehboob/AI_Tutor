"""Tests for deterministic scoring, duplicate prevention, advisory rubrics, and evidence-based mastery."""

from __future__ import annotations

import json
import pytest

from database.repository import DuplicateSubmissionError, LocalSQLiteRepository
from services.curriculum_service import CurriculumService
from services.mastery_service import MasteryService
from services.scoring_service import ScoringService


def test_deterministic_scoring_and_advisory_subjective_separation():
    svc = CurriculumService()
    topic = svc.get_topic("math_div")
    assert topic is not None
    questions = [{**q, "topic_id": topic["id"]} for q in topic["questions"]]

    # Mock advisory evaluator returning valid JSON
    def mock_eval(q, ans, lang):
        raw = json.dumps(
            {
                "understanding_level": "strong",
                "strengths": ["Correctly explains checking 9 x 4 = 36."],
                "improvements": [],
                "feedback_text": "Great explanation of inverse multiplication!",
                "confidence_note": "High confidence advisory review.",
            }
        )
        return ScoringService.validate_advisory_feedback(raw).model_dump()

    summary = ScoringService.score_assessment(
        questions,
        {"q_math_div_1": "C", "q_math_div_2": "Multiply 9 by 4 to get 36."},
        subjective_evaluator=mock_eval,
    )
    assert summary.objective_earned == 1.0
    assert summary.objective_possible == 1.0
    assert summary.objective_percentage == 100.0
    assert summary.subjective_count == 1

    subj_ans = [ga for ga in summary.graded_answers if ga.question_type == "short_answer"][0]
    assert subj_ans.is_advisory_only is True
    assert subj_ans.objective_score is None  # Never alters objective marks
    assert "advisory" in subj_ans.advisory_feedback["advisory_label"].lower()


def test_invalid_ai_rubric_output_is_rejected():
    with pytest.raises(ValueError):
        ScoringService.validate_advisory_feedback("not valid json")
    with pytest.raises(ValueError):
        ScoringService.validate_advisory_feedback(json.dumps({"understanding_level": "invalid_level"}))


def test_duplicate_submission_prevented_and_evidence_based_mastery(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "mastery.db")
    curr = CurriculumService(repo=repo)
    mastery = MasteryService(repo=repo, curriculum_service=curr)

    user = repo.signup("sana@example.com", "Password123!", "Sana")

    # Duplicate submission token rejected
    repo.save_assessment_attempt(
        actor_user_id=user.user_id,
        assessment_id="quiz_math_place_value",
        subject_id="math",
        topic_id="math_place_value",
        assessment_type="quiz",
        submission_token="tok-unique-1",
        curriculum_version=1,
        objective_earned=2.0,
        objective_possible=2.0,
        objective_percentage=100.0,
        subjective_count=0,
        answers=[],
        summary={},
    )
    with pytest.raises(DuplicateSubmissionError):
        repo.save_assessment_attempt(
            actor_user_id=user.user_id,
            assessment_id="quiz_math_place_value",
            subject_id="math",
            topic_id="math_place_value",
            assessment_type="quiz",
            submission_token="tok-unique-1",
            curriculum_version=1,
            objective_earned=2.0,
            objective_possible=2.0,
            objective_percentage=100.0,
            subjective_count=0,
            answers=[],
            summary={},
        )

    # Single 100% attempt should NOT immediately grant 'mastered' (evidence-based rule)
    m1 = mastery.record_evidence_and_recompute(user.user_id, "math_place_value", "quiz", None, 1.0, 2, 2)
    assert m1["status"] == "developing"
    assert m1["attempts_count"] == 1

    # Second consistent strong attempt grants 'mastered'
    m2 = mastery.record_evidence_and_recompute(user.user_id, "math_place_value", "practice", None, 0.95, 2, 2)
    assert m2["status"] == "mastered"
    assert m2["attempts_count"] == 2

    # Next recommended topic should advance to math_mult
    rec = mastery.recommend_next_topic(user.user_id, subject_id="math")
    assert rec is not None
    assert rec["topic"]["id"] == "math_mult"
