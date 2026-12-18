"""Database-driven AI-Led Learning Policy Service."""

from __future__ import annotations

from typing import Any


DIFFICULTY_RANK = {"beginner": 0, "intermediate": 1, "advanced": 2}

VALID_ACTIVITY_TYPES = frozenset({
    "start_lesson",
    "continue_lesson",
    "simpler_explanation",
    "different_examples",
    "guided_worked_example",
    "interactive_simulation",
    "graphical_demonstration",
    "basic_practice",
    "targeted_practice",
    "short_quiz",
    "formal_assessment",
    "review_earlier_topic",
    "review_prerequisite",
    "remedial_learning",
    "challenge",
    "mastery_confirmation",
    "next_topic",
    "short_break",
    "diagnostic",
})

ACTIVITY_TYPE_TO_PAGE = {
    "start_lesson": "subjects",
    "continue_lesson": "subjects",
    "simpler_explanation": "subjects",
    "different_examples": "subjects",
    "guided_worked_example": "subjects",
    "interactive_simulation": "subjects",
    "graphical_demonstration": "subjects",
    "review_earlier_topic": "subjects",
    "review_prerequisite": "subjects",
    "remedial_learning": "subjects",
    "next_topic": "subjects",
    "basic_practice": "assessments",
    "targeted_practice": "assessments",
    "short_quiz": "assessments",
    "formal_assessment": "assessments",
    "challenge": "assessments",
    "mastery_confirmation": "assessments",
    "diagnostic": "diagnostic",
    "short_break": "dashboard",
}

ACTIVITY_TYPE_LABELS = {
    "start_lesson": ("Start New Lesson", "نیا سبق شروع کریں"),
    "continue_lesson": ("Continue Unfinished Lesson", "ادھورا سبق جاری رکھیں"),
    "simpler_explanation": ("Simpler Explanation", "آسان وضاحت پڑھیں"),
    "different_examples": ("Explore Different Examples", "نئی مثالوں سے سیکھیں"),
    "guided_worked_example": ("Guided Worked Example", "مرحلہ وار حل شدہ مثال"),
    "interactive_simulation": ("Interactive Simulation", "انٹرایکٹو سمولیشن دیکھیں"),
    "graphical_demonstration": ("Graphical Demonstration", "گرافیکل مظاہرہ دیکھیں"),
    "basic_practice": ("Basic Practice", "بنیادی مشق کریں"),
    "targeted_practice": ("Targeted Practice", "ہدف شدہ مشق کریں"),
    "short_quiz": ("Short Quiz", "مختصر کوئز دیں"),
    "formal_assessment": ("Formal Assessment", "باقاعدہ جائزہ دیں"),
    "review_earlier_topic": ("Review Earlier Topic", "پچھلے موضوع کا اعادہ کریں"),
    "review_prerequisite": ("Review Prerequisite Topic", "بنیادی پیشگی موضوع دہرائیں"),
    "remedial_learning": ("Foundational Review", "بنیادی تصورات کی دہرائی"),
    "challenge": ("Enrichment Challenge", "اضافی چیلنج حل کریں"),
    "mastery_confirmation": ("Mastery Confirmation Quiz", "مہارت کی تصدیق کا کوئز"),
    "next_topic": ("Progress to Next Topic", "اگلے موضوع پر آگے بڑھیں"),
    "short_break": ("Short Rest Break", "مختصر آرام کا وقفہ"),
    "diagnostic": ("Initial Diagnostic Assessment", "ابتدائی تشخیصی جائزہ"),
}


class LearningPolicyService:
    """Loads, validates, and interprets administrator-configured AI-Led learning policies."""

    def __init__(self, repo: Any):
        self.repo = repo

    def get_policy(self) -> dict[str, Any]:
        return self.repo.get_ai_learning_policy()

    def update_policy(
        self, actor_user_id: str, actor_role: str, updates: dict[str, Any], change_note: str = ""
    ) -> dict[str, Any]:
        if "min_study_duration_min" in updates and "max_study_duration_min" in updates:
            if int(updates["min_study_duration_min"]) > int(updates["max_study_duration_min"]):
                raise ValueError("min_study_duration_min cannot exceed max_study_duration_min.")
        return self.repo.update_ai_learning_policy(actor_user_id, actor_role, updates, change_note=change_note)

    @staticmethod
    def classify_performance_band(score_pct: float | None, policy: dict[str, Any]) -> str:
        """Map a percentage score to its configurable performance band."""
        if score_pct is None:
            return "insufficient_data"
        bands = policy.get("performance_bands") or {}
        gap_below = float(bands.get("gap_below", 40))
        dev_below = float(bands.get("developing_below", 60))
        prog_below = float(bands.get("progressing_below", 80))
        strong_below = float(bands.get("strong_below", 90))
        if score_pct < gap_below:
            return "significant_gap"
        if score_pct < dev_below:
            return "developing"
        if score_pct < prog_below:
            return "progressing"
        if score_pct < strong_below:
            return "strong"
        return "high_performance"
