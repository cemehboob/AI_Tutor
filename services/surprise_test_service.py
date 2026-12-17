"""Skill-, Age-, and Today's-Study-Adaptive AI Surprise Test Service.

Supports 3 test formats tailored to today's studied topics, subjects, and age:
- 'quiz': Objective MCQ / True-False quiz (deterministic scoring)
- 'written': Open-ended written test (advisory AI rubric feedback + model explanation)
- 'reading': Reading comprehension passage from today's studied lessons + questions
"""

from __future__ import annotations

import copy
import json
import random
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from ai_providers.base import AIProviderError, AIQuotaExhaustedError, AIRateLimitError, AIRequest
from services.curriculum_service import CurriculumService


class SurpriseTestService:
    """Builds personalized, non-repeating AI surprise tests grounded in covered topics & age."""

    def __init__(
        self,
        repo: Any,
        curriculum_service: CurriculumService,
        provider_manager: Any = None,
    ):
        self.repo = repo
        self.curriculum_service = curriculum_service
        self.provider_manager = provider_manager

    def _get_covered_topic_ids(self, actor_user_id: str) -> tuple[list[str], list[str]]:
        """Return (today_topic_ids, all_covered_topic_ids) from history, mastery, and plans."""
        today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        today_ids: list[str] = []
        covered_ids: list[str] = []

        for h in self.repo.list_history(actor_user_id, limit=120):
            tid = h.get("topic_id")
            if not tid:
                continue
            if tid not in covered_ids:
                covered_ids.append(tid)
            if str(h.get("created_at", "")).startswith(today_prefix) and tid not in today_ids:
                today_ids.append(tid)

        for m in self.repo.list_topic_mastery(actor_user_id):
            tid = m.get("topic_id")
            if tid and (m.get("status") not in (None, "not_started") or int(m.get("attempts_count") or 0) > 0):
                if tid not in covered_ids:
                    covered_ids.append(tid)

        try:
            for plan in self.repo.list_user_plans(actor_user_id):
                for act in plan.get("activities", []):
                    tid = act.get("topic_id")
                    if tid and act.get("status") in ("in_progress", "completed") and tid not in covered_ids:
                        covered_ids.append(tid)
        except Exception:
            pass

        return today_ids, covered_ids

    def _get_previous_surprise_signatures(self, actor_user_id: str) -> tuple[set[str], set[str]]:
        """Return (seen_question_ids, seen_prompt_norms) from past surprise tests to avoid repeats."""
        seen_ids: set[str] = set()
        seen_prompts: set[str] = set()
        try:
            attempts = self.repo.list_assessment_attempts(actor_user_id)
        except Exception:
            return seen_ids, seen_prompts
        for att in attempts:
            if att.get("assessment_type") != "test":
                continue
            summ = att.get("summary") or att.get("summary_json") or {}
            if isinstance(summ, str):
                try:
                    summ = json.loads(summ)
                except Exception:
                    summ = {}
            for qid in summ.get("question_ids", []):
                if qid:
                    seen_ids.add(str(qid))
            for pr in summ.get("prompts", []):
                if pr:
                    seen_prompts.add(re.sub(r"\s+", " ", str(pr).strip().lower()))
        return seen_ids, seen_prompts

    def _generate_ai_surprise_questions(
        self,
        actor_user_id: str,
        topics: list[dict[str, Any]],
        age_range: str,
        test_format: str,
        count: int,
        avoid_prompts: set[str],
        attempt_nonce: str,
    ) -> tuple[list[dict[str, Any]], dict[str, str] | None]:
        """Use free-tier AI to generate brand-new, age-appropriate questions from covered topics."""
        if self.provider_manager is None or not self.provider_manager.get_available_providers() or not topics:
            return [], None

        target_n = min(3, count) if test_format in ("written", "reading") else min(5, count)
        focus_topics = topics[: min(5, len(topics))]
        topic_briefs = "\n".join(
            f"- topic_id={t['id']} | subject_id={t['subject_id']} | title_en={t['title_en']} | "
            f"title_ur={t['title_ur']} | summary={str(t.get('explanation_en', ''))[:180]}"
            for t in focus_topics
        )
        avoid_list = list(avoid_prompts)[:12]
        avoid_note = f"NEVER repeat or paraphrase these previously asked questions: {avoid_list}\n" if avoid_list else ""

        if test_format == "mcq":
            fmt_spec = (
                f"Generate exactly {target_n} brand-new Multiple-Choice Questions (question_type='mcq'). "
                "Each item MUST have: topic_id, subject_id, difficulty, prompt_en, prompt_ur, "
                "options (list of 4 dicts with keys 'key' in A/B/C/D, 'en', 'ur'), correct_answer ('A'|'B'|'C'|'D'), "
                "explanation_en, explanation_ur."
            )
        elif test_format == "quiz":
            fmt_spec = (
                f"Generate exactly {target_n} brand-new True/False Quiz Questions (question_type='true_false'). "
                "Each item MUST have: topic_id, subject_id, difficulty, prompt_en, prompt_ur, "
                "options ([{'key':'TRUE','en':'True','ur':'درست'},{'key':'FALSE','en':'False','ur':'غلط'}]), "
                "correct_answer ('TRUE'|'FALSE'), explanation_en, explanation_ur."
            )
        elif test_format == "reading":
            fmt_spec = (
                f"Generate a short original reading passage about topic_id={focus_topics[0]['id']} "
                f"(subject_id={focus_topics[0]['subject_id']}) and exactly {target_n} comprehension MCQ questions. "
                "Return JSON object: {'reading_passage': {'subject_id', 'title_en', 'title_ur', 'body_en', 'body_ur'}, 'questions': [...]}. "
                "Each question MUST have: topic_id, subject_id, question_type='mcq', difficulty, prompt_en, prompt_ur, "
                "options (4 items A-D with en/ur), correct_answer ('A'|'B'|'C'|'D'), explanation_en, explanation_ur."
            )
        else:  # written
            fmt_spec = (
                f"Generate exactly {target_n} brand-new open-ended Written Test questions (question_type='short_answer'). "
                "Each item MUST have: topic_id, subject_id, difficulty, prompt_en, prompt_ur, "
                "explanation_en, explanation_ur."
            )

        system_prompt = (
            "You are an expert bilingual (English & Urdu) educational assessment author.\n"
            f"Target learner age group: {age_range}. Variation seed: {attempt_nonce[:12]}.\n"
            f"{avoid_note}"
            "Return STRICT valid JSON only (no markdown fences). "
            "For non-reading formats, return {'questions': [...]}."
        )
        user_prompt = f"Covered Topics:\n{topic_briefs}\n\nTask:\n{fmt_spec}"

        try:
            resp = self.provider_manager.generate(
                user_id=actor_user_id,
                request=AIRequest(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    max_tokens=1100,
                    temperature=0.75,
                    json_mode=True,
                    feature="surprise_test",
                ),
            )
            raw = resp.text.strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
            data = json.loads(raw)
            raw_qs = data.get("questions", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
            passage = data.get("reading_passage") if (isinstance(data, dict) and test_format == "reading") else None

            valid_tids = {t["id"]: t for t in focus_topics}
            cleaned: list[dict[str, Any]] = []
            for idx, item in enumerate(raw_qs):
                if not isinstance(item, dict):
                    continue
                p_en = str(item.get("prompt_en") or "").strip()
                p_ur = str(item.get("prompt_ur") or p_en).strip()
                if not p_en or re.sub(r"\s+", " ", p_en.lower()) in avoid_prompts:
                    continue
                tid = item.get("topic_id") if item.get("topic_id") in valid_tids else focus_topics[idx % len(focus_topics)]["id"]
                t_ref = valid_tids[tid]
                qtype = "short_answer" if test_format == "written" else ("true_false" if test_format == "quiz" else "mcq")
                opts = item.get("options") or []
                corr = item.get("correct_answer")
                if qtype == "true_false":
                    opts = [
                        {"key": "TRUE", "en": "True", "ur": "درست"},
                        {"key": "FALSE", "en": "False", "ur": "غلط"},
                    ]
                    corr = "TRUE" if str(corr).strip().upper() in ("TRUE", "T", "YES") else "FALSE"
                elif qtype == "mcq":
                    if len(opts) < 2 or str(corr).strip().upper() not in {str(o.get("key", "")).upper() for o in opts}:
                        continue
                    corr = str(corr).strip().upper()
                else:
                    opts = []
                    corr = None

                cleaned.append(
                    {
                        "id": f"ai_surp_{uuid.uuid4().hex[:8]}",
                        "subject_id": t_ref["subject_id"],
                        "topic_id": tid,
                        "question_type": qtype,
                        "difficulty": str(item.get("difficulty") or t_ref.get("difficulty") or "beginner"),
                        "prompt_en": p_en,
                        "prompt_ur": p_ur,
                        "options": opts,
                        "correct_answer": corr,
                        "explanation_en": str(item.get("explanation_en") or t_ref.get("explanation_en", "")),
                        "explanation_ur": str(item.get("explanation_ur") or t_ref.get("explanation_ur", "")),
                        "points": 2.0 if qtype == "short_answer" else 1.0,
                        "rubric": (
                            {"criteria": ["Accurately explains concept", "Age-appropriate example"], "max_score": 2.0}
                            if qtype == "short_answer"
                            else {}
                        ),
                    }
                )
            if cleaned:
                if test_format == "reading" and not (isinstance(passage, dict) and passage.get("body_en")):
                    ft = focus_topics[0]
                    passage = {
                        "subject_id": ft["subject_id"],
                        "title_en": ft["title_en"],
                        "title_ur": ft["title_ur"],
                        "body_en": ft.get("explanation_en", ""),
                        "body_ur": ft.get("explanation_ur", ""),
                    }
                return cleaned[:target_n], passage
        except (AIProviderError, AIQuotaExhaustedError, AIRateLimitError, ValueError, KeyError, TypeError):
            pass
        return [], None

    def count_consecutive_missed(self, actor_user_id: str) -> int:
        """Count how many AI Surprise Tests the learner missed consecutively since their last completed one."""
        history = self.repo.list_history(actor_user_id, limit=60)
        missed = 0
        for h in history:
            meta = h.get("metadata") or {}
            ev_type = str(meta.get("type") or "")
            if ev_type == "surprise_missed":
                missed += 1
            elif ev_type.startswith("surprise_"):
                break
        return missed

    def record_missed_surprise_test(self, actor_user_id: str) -> int:
        """Record a missed/skipped AI Surprise Test and return the updated consecutive missed count."""
        self.repo.record_history(
            actor_user_id,
            None,
            None,
            "quiz_completed",
            "ai_led",
            {"type": "surprise_missed"},
        )
        return self.count_consecutive_missed(actor_user_id)

    def build_surprise_test(
        self,
        actor_user_id: str,
        count: int = 5,
        attempt_nonce: str = "",
        test_format: str = "auto",
    ) -> dict[str, Any]:
        bundle = self.repo.get_profile_bundle(actor_user_id, actor_user_id)
        sp = bundle.get("student_profile", {})
        prefs = bundle.get("preferences", {})
        age_range = sp.get("age_range") or "10-13"
        selected_subjects = list(prefs.get("subjects_of_interest") or ["math", "english", "urdu"])

        today_list, covered_list = self._get_covered_topic_ids(actor_user_id)
        today_topic_ids = set(today_list)
        covered_topic_ids = set(covered_list)
        seen_q_ids, seen_prompts = self._get_previous_surprise_signatures(actor_user_id)

        mastery_rows = self.repo.list_topic_mastery(actor_user_id)
        mastery_map = {m["topic_id"]: m for m in mastery_rows}

        preferred_diffs = {
            "6-9": {"beginner"},
            "10-13": {"beginner", "intermediate"},
            "14-17": {"intermediate", "advanced"},
            "18+": {"intermediate", "advanced"},
            "prefer_not_to_say": {"beginner", "intermediate"},
        }.get(age_range, {"beginner", "intermediate"})

        rng = random.Random(f"surprise:{actor_user_id}:{attempt_nonce or uuid.uuid4().hex}")

        if test_format not in ("mcq", "quiz", "written", "reading"):
            test_format = rng.choice(["mcq", "quiz", "written", "reading"])

        # Collect candidate topics strictly prioritizing topics the user has ACTUALLY covered:
        # Tier 0: Covered today | Tier 1: Covered previously | Tier 2: Age-matched in selected subjects (fallback if few covered)
        t0_topics, t1_topics, t2_topics = [], [], []
        for sid in selected_subjects:
            for topic in self.curriculum_service.list_all_topics(subject_id=sid, include_unpublished=False):
                tid = topic["id"]
                if tid in today_topic_ids:
                    t0_topics.append(topic)
                elif tid in covered_topic_ids:
                    t1_topics.append(topic)
                elif topic.get("difficulty", "beginner") in preferred_diffs:
                    t2_topics.append(topic)

        for b in (t0_topics, t1_topics, t2_topics):
            rng.shuffle(b)

        ordered_topics = t0_topics + t1_topics + t2_topics
        if not ordered_topics:
            ordered_topics = self.curriculum_service.list_all_topics(include_unpublished=False)[:count]

        # Primary: Try free-tier AI fresh question generation from covered topics & age group
        ai_qs, ai_passage = self._generate_ai_surprise_questions(
            actor_user_id=actor_user_id,
            topics=ordered_topics,
            age_range=age_range,
            test_format=test_format,
            count=count,
            avoid_prompts=seen_prompts,
            attempt_nonce=attempt_nonce or uuid.uuid4().hex,
        )
        if ai_qs:
            return {
                "test_format": test_format,
                "age_range": age_range,
                "based_on_today_study": bool(today_topic_ids),
                "based_on_covered_topics": bool(covered_topic_ids),
                "generated_by_ai": True,
                "subjects_covered": sorted({q["subject_id"] for q in ai_qs}),
                "reading_passage": ai_passage,
                "questions": ai_qs,
            }

        # Fallback (zero-cost deterministic, strictly skipping previously seen questions first!)
        questions: list[dict[str, Any]] = []
        reading_passage: dict[str, str] | None = None

        def _is_fresh(q_item: dict[str, Any]) -> bool:
            p_norm = re.sub(r"\s+", " ", str(q_item.get("prompt_en", "")).strip().lower())
            return q_item.get("id") not in seen_q_ids and p_norm not in seen_prompts

        if test_format == "written":
            # Build open-ended written questions grounded in today's/selected topics
            for topic in ordered_topics[: min(3, count)]:
                short_qs = [q for q in topic.get("questions", []) if q["question_type"] == "short_answer"]
                if short_qs:
                    q_copy = copy.deepcopy(short_qs[0])
                    q_copy["subject_id"] = topic["subject_id"]
                    q_copy["topic_id"] = topic["id"]
                    questions.append(q_copy)
                else:
                    questions.append(
                        {
                            "id": f"surp_written_{topic['id']}",
                            "subject_id": topic["subject_id"],
                            "topic_id": topic["id"],
                            "question_type": "short_answer",
                            "difficulty": topic.get("difficulty", "beginner"),
                            "prompt_en": f"In your own words, explain the main idea of '{topic['title_en']}' and give one everyday example.",
                            "prompt_ur": f"اپنے الفاظ میں سبق '{topic['title_ur']}' کا مرکزی خیال بیان کریں اور ایک روزمرہ مثال دیں۔",
                            "options": [],
                            "correct_answer": None,
                            "explanation_en": topic.get("explanation_en", ""),
                            "explanation_ur": topic.get("explanation_ur", ""),
                            "rubric": {
                                "criteria": ["Accurately explains the core concept", "Provides a relevant example"],
                                "max_score": 2.0,
                            },
                            "points": 2.0,
                        }
                    )
        elif test_format == "reading":
            # Build a Reading Test using a studied topic's explanation as passage + comprehension questions
            focus_topic = ordered_topics[0]
            reading_passage = {
                "subject_id": focus_topic["subject_id"],
                "title_en": focus_topic["title_en"],
                "title_ur": focus_topic["title_ur"],
                "body_en": focus_topic.get("explanation_en", ""),
                "body_ur": focus_topic.get("explanation_ur", ""),
            }
            for topic in ordered_topics:
                for q in topic.get("questions", []):
                    if q["question_type"] in ("mcq", "true_false"):
                        q_copy = copy.deepcopy(q)
                        q_copy["subject_id"] = topic["subject_id"]
                        q_copy["topic_id"] = topic["id"]
                        questions.append(q_copy)
                        if len(questions) >= min(3, count):
                            break
                if len(questions) >= min(3, count):
                    break
        elif test_format == "mcq":
            # Pure MCQ format ONLY, prioritizing unseen questions first
            seen_ids: set[str] = set()
            seen_topics: set[str] = set()
            for fresh_only in (True, False):
                for topic in ordered_topics:
                    if topic["id"] in seen_topics:
                        continue
                    mcq_qs = [
                        q
                        for q in topic.get("questions", [])
                        if q["question_type"] == "mcq" and (not fresh_only or _is_fresh(q))
                    ]
                    rng.shuffle(mcq_qs)
                    for q in mcq_qs:
                        if q["id"] in seen_ids:
                            continue
                        q_copy = copy.deepcopy(q)
                        q_copy["subject_id"] = topic["subject_id"]
                        q_copy["topic_id"] = topic["id"]
                        questions.append(q_copy)
                        seen_ids.add(q["id"])
                        seen_topics.add(topic["id"])
                        break
                    if len(questions) >= count:
                        break
                if len(questions) >= count:
                    break
        else:
            # 'quiz' format: True/False & Fill-in-Blank (unseen first; MCQ fallback only if short)
            seen_ids = set()
            seen_topics = set()
            for fresh_only in (True, False):
                for q_types in (("true_false", "fill_blank"), ("mcq",)):
                    for topic in ordered_topics:
                        if topic["id"] in seen_topics:
                            continue
                        obj_qs = [
                            q
                            for q in topic.get("questions", [])
                            if q["question_type"] in q_types and (not fresh_only or _is_fresh(q))
                        ]
                        rng.shuffle(obj_qs)
                        for q in obj_qs:
                            if q["id"] in seen_ids:
                                continue
                            q_copy = copy.deepcopy(q)
                            q_copy["subject_id"] = topic["subject_id"]
                            q_copy["topic_id"] = topic["id"]
                            questions.append(q_copy)
                            seen_ids.add(q["id"])
                            seen_topics.add(topic["id"])
                            break
                        if len(questions) >= count:
                            break
                    if len(questions) >= count:
                        break
                if len(questions) >= count:
                    break

        return {
            "test_format": test_format,
            "age_range": age_range,
            "based_on_today_study": bool(today_topic_ids),
            "based_on_covered_topics": bool(covered_topic_ids),
            "generated_by_ai": False,
            "subjects_covered": sorted({q["subject_id"] for q in questions}),
            "reading_passage": reading_passage,
            "questions": questions,
        }

    @staticmethod
    def compute_improvement_stats(attempts: list[dict[str, Any]]) -> dict[str, Any]:
        """Compute genuine score improvement metrics across tests & quizzes."""
        scored = [a for a in reversed(attempts) if float(a.get("objective_possible", 0)) > 0]
        surprise_only = [a for a in scored if a.get("assessment_type") == "test"]
        if not scored:
            return {
                "total_assessments": 0,
                "surprise_tests_count": 0,
                "latest_pct": None,
                "first_pct": None,
                "improvement_delta": None,
                "average_pct": None,
            }

        pcts = [float(a["objective_percentage"]) for a in scored]
        first_pct = pcts[0]
        latest_pct = pcts[-1]
        delta = round(latest_pct - first_pct, 1) if len(pcts) >= 2 else 0.0
        avg_pct = round(sum(pcts) / len(pcts), 1)
        return {
            "total_assessments": len(scored),
            "surprise_tests_count": len(surprise_only),
            "latest_pct": latest_pct,
            "first_pct": first_pct,
            "improvement_delta": delta,
            "average_pct": avg_pct,
        }
