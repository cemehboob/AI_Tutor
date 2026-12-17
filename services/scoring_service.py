"""Deterministic objective scoring and schema-validated advisory subjective feedback."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field, ValidationError


class SubjectiveRubricEvaluation(BaseModel):
    """Strict schema for AI-assisted advisory subjective evaluation."""

    advisory_label: str = Field(
        default="Advisory AI feedback only (not an official grade; may be imperfect)."
    )
    understanding_level: str = Field(..., pattern="^(strong|developing|needs_support)$")
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    feedback_text: str = Field(..., min_length=5)
    confidence_note: str = Field(
        default="AI-generated advisory review; please compare with the model explanation."
    )


@dataclass
class GradedAnswer:
    question_id: str
    topic_id: str
    question_type: str
    submitted_answer: str
    is_correct: bool | None
    objective_score: float | None
    max_score: float
    explanation_en: str
    explanation_ur: str
    is_advisory_only: bool = False
    advisory_feedback: dict[str, Any] | None = None


@dataclass
class AssessmentScoreSummary:
    objective_earned: float
    objective_possible: float
    objective_percentage: float
    subjective_count: int
    graded_answers: list[GradedAnswer] = field(default_factory=list)
    per_topic_scores: dict[str, dict[str, float]] = field(default_factory=dict)


class ScoringService:
    """Scores objective questions deterministically in Python and validates AI rubrics."""

    @staticmethod
    def score_objective_question(question: dict[str, Any], submitted_answer: str) -> GradedAnswer:
        qtype = question["question_type"]
        if qtype not in ("mcq", "true_false"):
            raise ValueError(f"Question type '{qtype}' is not an objective question.")

        expected = str(question.get("correct_answer") or "").strip().upper()
        actual = str(submitted_answer or "").strip().upper()
        max_score = float(question.get("points", 1.0))
        is_correct = bool(expected and actual == expected)
        earned = max_score if is_correct else 0.0

        return GradedAnswer(
            question_id=question["id"],
            topic_id=question["topic_id"],
            question_type=qtype,
            submitted_answer=actual,
            is_correct=is_correct,
            objective_score=earned,
            max_score=max_score,
            explanation_en=question.get("explanation_en", ""),
            explanation_ur=question.get("explanation_ur", ""),
            is_advisory_only=False,
            advisory_feedback=None,
        )

    @staticmethod
    def validate_advisory_feedback(raw_json_text: str) -> SubjectiveRubricEvaluation:
        """Validate AI rubric JSON against the strict schema and enforce advisory labeling."""
        cleaned = raw_json_text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise ValueError("AI subjective evaluation did not return valid JSON.") from exc

        try:
            parsed = SubjectiveRubricEvaluation.model_validate(payload)
        except ValidationError as exc:
            raise ValueError(f"AI subjective evaluation failed schema validation: {exc}") from exc

        # Enforce mandatory advisory caveat regardless of model output
        parsed.advisory_label = "Advisory AI feedback only (not an official grade; may be imperfect)."
        return parsed

    @staticmethod
    def fallback_subjective_feedback(question: dict[str, Any], submitted_answer: str, language: str = "en") -> dict[str, Any]:
        """Deterministic non-AI advisory feedback when free AI quota is unavailable."""
        word_count = len((submitted_answer or "").strip().split())
        if language == "ur":
            text = (
                "آپ کا جواب محفوظ کر لیا گیا ہے۔ چونکہ مفت اے آئی کوٹہ اس وقت دستیاب نہیں ہے، "
                "براہِ کرم نیچے دی گئی مثالی وضاحت سے اپنے جواب کا موازنہ کریں۔"
            )
            strengths = ["آپ نے اپنے الفاظ میں جواب لکھنے کی کوشش کی۔"] if word_count >= 3 else []
            improvements = ["مثالی جواب سے اہم نکات ملا کر دیکھیں۔"]
        else:
            text = (
                "Your open-ended answer has been saved. Free AI review is currently unavailable, "
                "so please compare your response with the model explanation below."
            )
            strengths = ["You provided a written response in your own words."] if word_count >= 3 else []
            improvements = ["Compare your explanation against the key rubric points and model explanation."]

        return SubjectiveRubricEvaluation(
            understanding_level="developing" if word_count >= 4 else "needs_support",
            strengths=strengths,
            improvements=improvements,
            feedback_text=text,
            confidence_note="Deterministic checklist fallback (AI offline/quota exhausted). Advisory only.",
        ).model_dump()

    @classmethod
    def score_assessment(
        cls,
        questions: list[dict[str, Any]],
        submitted_answers: dict[str, str],
        subjective_evaluator: Any | None = None,
        language: str = "en",
    ) -> AssessmentScoreSummary:
        objective_earned = 0.0
        objective_possible = 0.0
        subjective_count = 0
        graded: list[GradedAnswer] = []
        per_topic: dict[str, dict[str, float]] = {}

        for q in questions:
            qid = q["id"]
            tid = q["topic_id"]
            ans = str(submitted_answers.get(qid, "")).strip()
            qtype = q["question_type"]

            if qtype in ("mcq", "true_false"):
                ga = cls.score_objective_question(q, ans)
                objective_earned += ga.objective_score or 0.0
                objective_possible += ga.max_score
                graded.append(ga)

                bucket = per_topic.setdefault(tid, {"earned": 0.0, "possible": 0.0, "correct": 0, "total": 0})
                bucket["earned"] += ga.objective_score or 0.0
                bucket["possible"] += ga.max_score
                bucket["correct"] += 1 if ga.is_correct else 0
                bucket["total"] += 1
            else:
                subjective_count += 1
                advisory: dict[str, Any]
                if subjective_evaluator is not None and ans:
                    try:
                        advisory = subjective_evaluator(q, ans, language)
                    except Exception:
                        advisory = cls.fallback_subjective_feedback(q, ans, language)
                else:
                    advisory = cls.fallback_subjective_feedback(q, ans, language)

                # Never set objective_score on subjective questions; advisory only!
                graded.append(
                    GradedAnswer(
                        question_id=qid,
                        topic_id=tid,
                        question_type=qtype,
                        submitted_answer=ans,
                        is_correct=None,
                        objective_score=None,
                        max_score=float(q.get("points", 2.0)),
                        explanation_en=q.get("explanation_en", ""),
                        explanation_ur=q.get("explanation_ur", ""),
                        is_advisory_only=True,
                        advisory_feedback=advisory,
                    )
                )

        pct = round((objective_earned / objective_possible) * 100.0, 2) if objective_possible > 0 else 0.0
        return AssessmentScoreSummary(
            objective_earned=round(objective_earned, 2),
            objective_possible=round(objective_possible, 2),
            objective_percentage=pct,
            subjective_count=subjective_count,
            graded_answers=graded,
            per_topic_scores=per_topic,
        )
