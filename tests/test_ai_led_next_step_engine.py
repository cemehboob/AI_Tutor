"""End-to-end automated tests for the AI-Led Personalized Learning & Next-Step Decision Engine."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from ai_providers.base import AIQuotaExhaustedError
from database.repository import AuthorizationError, LocalSQLiteRepository
from services.curriculum_service import CurriculumService
from services.mastery_service import MasteryService
from services.next_step_decision_engine import NextStepDecisionEngine


@dataclass
class _MockAIResp:
    text: str
    provider: str = "groq"
    model: str = "openai/gpt-oss-20b"


class _MockProviderManager:
    def __init__(self, payload: dict | Exception):
        self.payload = payload
        self.calls = 0

    def get_available_providers(self):
        return ["groq"]

    def generate(self, user_id: str, request):
        self.calls += 1
        if isinstance(self.payload, Exception):
            raise self.payload
        return _MockAIResp(text=json.dumps(self.payload))


def _setup(tmp_path: Path, provider_manager=None):
    repo = LocalSQLiteRepository(str(tmp_path / "ai_led.db"))
    curriculum = CurriculumService(repo=repo)
    mastery = MasteryService(repo=repo, curriculum_service=curriculum)
    engine = NextStepDecisionEngine(
        repo=repo,
        curriculum_service=curriculum,
        mastery_service=mastery,
        provider_manager=provider_manager,
    )
    student1 = repo.signup("learner1@example.com", "StrongPass123", "Learner One", "en")
    student2 = repo.signup("learner2@example.com", "StrongPass123", "Learner Two", "ur")
    admin = repo.signup("admin_ai@example.com", "StrongPass123", "Admin", "en")
    with repo._connect() as conn:
        conn.execute("UPDATE profiles SET role = 'admin' WHERE id = ?", (admin.user_id,))
    admin.role = "admin"
    return repo, curriculum, mastery, engine, student1, student2, admin


def test_activation_reuses_pending_recommendation_on_refresh(tmp_path: Path):
    repo, _, _, engine, student1, _, _ = _setup(tmp_path)

    # First call for brand-new learner recommends initial diagnostic
    rec1 = engine.get_or_generate_recommendation(student1.user_id, force_new=False, use_ai=False)
    assert rec1["activity_type"] == "diagnostic"
    assert rec1["status"] == "pending_approval"
    assert rec1["decision_source"] == "deterministic_fallback"

    # Refreshing page MUST reuse the same pending recommendation (zero duplicate rows!)
    rec2 = engine.get_or_generate_recommendation(student1.user_id, force_new=False, use_ai=False)
    assert rec2["id"] == rec1["id"]
    assert len(repo.list_learning_recommendations(student1.user_id)) == 1


def test_validator_rejects_invalid_and_missing_prerequisite_ai_proposals(tmp_path: Path):
    # 1. Mock AI proposes a non-existent topic -> MUST be rejected & corrected by FallbackDecisionEngine
    bad_pm = _MockProviderManager({"topic_id": "nonexistent_topic_xyz", "activity_type": "start_lesson"})
    repo, curriculum, _, engine, student1, _, _ = _setup(tmp_path, provider_manager=bad_pm)

    rec = engine.get_or_generate_recommendation(student1.user_id, force_new=True, use_ai=True)
    assert rec["topic_id"] != "nonexistent_topic_xyz"
    assert rec["validation_outcome"] == "corrected_by_validator"
    assert rec["decision_source"] == "deterministic_fallback"
    assert "does not exist" in rec["validation_notes"]

    # 2. Mock AI proposes a topic with an incomplete prerequisite -> MUST be rejected
    math_topics = curriculum.list_all_topics(subject_id="math", include_unpublished=False)
    topic_with_prereq = next((t for t in math_topics if t.get("prerequisites")), None)
    if topic_with_prereq:
        prereq_pm = _MockProviderManager(
            {"topic_id": topic_with_prereq["id"], "activity_type": "start_lesson"}
        )
        engine.provider_manager = prereq_pm
        rec_p = engine.get_or_generate_recommendation(student1.user_id, force_new=True, use_ai=True)
        assert rec_p["validation_outcome"] == "corrected_by_validator"
        assert "Missing prerequisite" in rec_p["validation_notes"]


def test_valid_mocked_ai_decision_and_quota_exhaustion_fallback(tmp_path: Path):
    repo, curriculum, _, engine, student1, _, _ = _setup(tmp_path)
    math_topics = curriculum.list_all_topics(subject_id="math", include_unpublished=False)
    # Pick a beginner topic with no prerequisites
    entry_topic = next((t for t in math_topics if not t.get("prerequisites") and t.get("difficulty") == "beginner"), math_topics[0])

    valid_pm = _MockProviderManager({
        "topic_id": entry_topic["id"],
        "activity_type": "interactive_simulation",
        "reason_en": "An interactive simulation will make this foundational concept intuitive.",
        "reason_ur": "انٹرایکٹو سمولیشن سے یہ بنیادی تصور آسانی سے سمجھ آ جائے گا۔",
        "encouragement_en": "You are off to a great start!",
        "encouragement_ur": "آپ نے بہترین آغاز کیا ہے!",
    })
    engine.provider_manager = valid_pm

    rec = engine.get_or_generate_recommendation(student1.user_id, force_new=True, use_ai=True)
    assert rec["decision_source"] == "ai"
    assert rec["validation_outcome"] == "valid"
    assert rec["topic_id"] == entry_topic["id"]
    assert rec["activity_type"] == "interactive_simulation"
    assert rec["provider_used"] == "groq"

    # Decision audit log recorded transparency metadata
    logs = repo.list_learning_decision_logs(student1.user_id)
    assert logs and logs[0]["decision_source"] == "ai"

    # Simulate free-tier AI quota exhaustion -> MUST fall back cleanly without raising!
    engine.provider_manager = _MockProviderManager(AIQuotaExhaustedError("Free quota reached"))
    rec_fb = engine.get_or_generate_recommendation(student1.user_id, force_new=True, use_ai=True)
    assert rec_fb["decision_source"] == "deterministic_fallback"
    assert rec_fb["validation_outcome"] == "fallback_used"


def test_idempotent_completion_evaluation_and_break_suggestion(tmp_path: Path):
    repo, curriculum, _, engine, student1, _, admin = _setup(tmp_path)
    math_topics = curriculum.list_all_topics(subject_id="math", include_unpublished=False)
    t1 = math_topics[0]

    rec = engine.get_or_generate_recommendation(student1.user_id, force_new=True, use_ai=False)
    res1 = engine.complete_and_evaluate_activity(
        actor_user_id=student1.user_id,
        event_id="evt-unique-001",
        subject_id=t1["subject_id"],
        topic_id=t1["id"],
        activity_type="short_quiz",
        objective_earned=4.0,
        objective_possible=5.0,
        recommendation_id=rec["id"],
        use_ai_next=False,
    )
    assert res1["is_duplicate"] is False
    assert res1["completion"]["percentage_score"] == 80.0
    assert res1["completion"]["performance_band"] == "strong"
    assert res1["next_recommendation"] is not None

    # Exact same event_id replayed (e.g. Streamlit rerun) -> MUST be idempotent!
    res_dup = engine.complete_and_evaluate_activity(
        actor_user_id=student1.user_id,
        event_id="evt-unique-001",
        subject_id=t1["subject_id"],
        topic_id=t1["id"],
        activity_type="short_quiz",
        objective_earned=4.0,
        objective_possible=5.0,
        recommendation_id=rec["id"],
        use_ai_next=False,
    )
    assert res_dup["is_duplicate"] is True
    assert len(repo.list_activity_completions(student1.user_id)) == 1

    # Single attempt must NEVER independently award mastery
    m_map = {m["topic_id"]: m for m in repo.list_topic_mastery(student1.user_id)}
    assert m_map[t1["id"]]["status"] != "mastered"

    # Admin lowers max_consecutive_before_break to 1 -> next recommendation suggests short_break
    repo.update_ai_learning_policy(admin.user_id, "admin", {"max_consecutive_before_break": 1}, "Break test")
    rec_break = engine.get_or_generate_recommendation(student1.user_id, force_new=True, use_ai=False)
    assert rec_break["activity_type"] == "short_break"


def test_student_actions_admin_policies_and_cross_student_isolation(tmp_path: Path):
    repo, _, _, engine, student1, student2, admin = _setup(tmp_path)

    # Student requests alternative -> generates a new recommendation excluding previous topic
    rec = engine.get_or_generate_recommendation(student1.user_id, force_new=True, use_ai=False)
    alt = engine.handle_student_action(student1.user_id, rec["id"], "alternative", use_ai=False)
    assert alt["id"] != rec["id"]

    # Student postpones -> recorded non-punitively
    postponed = engine.handle_student_action(student1.user_id, alt["id"], "postpone", note="Busy right now")
    assert postponed["status"] == "postponed"

    # Cross-student isolation enforced
    with pytest.raises(AuthorizationError):
        repo.list_learning_recommendations(student2.user_id, target_user_id=student1.user_id)
    with pytest.raises(AuthorizationError):
        repo.list_learning_decision_logs(student2.user_id, target_user_id=student1.user_id)

    # Student cannot modify admin policies
    with pytest.raises(AuthorizationError):
        repo.update_ai_learning_policy(student1.user_id, "student", {"min_progression_score": 30.0})

    # Admin updates policies -> version increments & audited
    updated_pol = repo.update_ai_learning_policy(
        admin.user_id, "admin", {"min_progression_score": 75.0, "decision_authority": "ai_led_strict"}, "Raise bar"
    )
    assert updated_pol["version"] == 2
    assert updated_pol["min_progression_score"] == 75.0
    assert updated_pol["decision_authority"] == "ai_led_strict"

    # Aggregate-only admin monitoring
    agg = repo.get_admin_ai_led_analytics(admin.user_id, "admin")
    assert agg["total_recommendations"] >= 2
    assert agg["postponed_recommendations"] >= 1
