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
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from ai_providers.base import AIProviderError, AIQuotaExhaustedError, AIRateLimitError, AIRequest
from database.repository import AuthorizationError, DuplicateSubmissionError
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

    # =========================================================================
    # SURPRISE TEST INTELLIGENCE ENGINE (Phases 2-6)
    # =========================================================================

    @staticmethod
    def _parse_utc(ts: str | datetime | None) -> datetime | None:
        if ts is None:
            return None
        if isinstance(ts, datetime):
            return ts if ts.tzinfo is not None else ts.replace(tzinfo=timezone.utc)
        try:
            raw = str(ts).strip().replace("Z", "+00:00")
            dt = datetime.fromisoformat(raw)
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
        except Exception:
            return None

    @classmethod
    def format_local_timestamp(cls, ts_iso: str | None, tz_name: str = "UTC") -> str:
        dt = cls._parse_utc(ts_iso)
        if not dt:
            return "—"
        try:
            tz = ZoneInfo(tz_name or "UTC")
        except Exception:
            tz = timezone.utc
        local_dt = dt.astimezone(tz)
        return local_dt.strftime("%Y-%m-%d %H:%M")

    @classmethod
    def format_remaining_time(cls, expires_at: str | None, now_utc: datetime | None = None) -> str:
        exp = cls._parse_utc(expires_at)
        now = now_utc or datetime.now(timezone.utc)
        if not exp:
            return "—"
        delta = exp - now
        total_sec = int(delta.total_seconds())
        if total_sec <= 0:
            return "Expired"
        hours, rem = divmod(total_sec, 3600)
        minutes = rem // 60
        if hours >= 24:
            days, rem_h = divmod(hours, 24)
            return f"{days}d {rem_h}h {minutes}m"
        return f"{hours}h {minutes}m"

    @staticmethod
    def validate_generated_questions(
        questions: list[dict[str, Any]], test_format: str
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """Validate every question, answer key, subject/topic mapping, and deduplicate prompts."""
        valid: list[dict[str, Any]] = []
        errors: list[str] = []
        seen_prompts: set[str] = set()

        for idx, q in enumerate(questions or []):
            if not isinstance(q, dict):
                errors.append(f"Question {idx + 1}: not a dict")
                continue
            prompt_en = str(q.get("prompt_en") or "").strip()
            subject_id = str(q.get("subject_id") or "").strip()
            topic_id = str(q.get("topic_id") or "").strip()
            qtype = str(q.get("question_type") or "").strip()
            points = float(q.get("points") or 1.0)

            if not prompt_en:
                errors.append(f"Question {idx + 1}: empty prompt_en")
                continue
            if not subject_id or not topic_id:
                errors.append(f"Question {idx + 1}: missing subject_id or topic_id")
                continue
            if points <= 0:
                errors.append(f"Question {idx + 1}: non-positive points")
                continue

            norm_p = re.sub(r"\s+", " ", prompt_en.lower())
            if norm_p in seen_prompts:
                errors.append(f"Question {idx + 1}: duplicate prompt")
                continue

            if qtype == "mcq":
                opts = q.get("options") or []
                opt_keys = {str(o.get("key", "")).strip().upper() for o in opts if isinstance(o, dict)}
                corr = str(q.get("correct_answer") or "").strip().upper()
                if len(opts) < 2 or corr not in opt_keys:
                    errors.append(f"Question {idx + 1}: invalid MCQ options or answer key")
                    continue
                q["correct_answer"] = corr
            elif qtype == "true_false":
                corr = str(q.get("correct_answer") or "").strip().upper()
                if corr not in ("TRUE", "FALSE"):
                    errors.append(f"Question {idx + 1}: invalid True/False answer key")
                    continue
                q["correct_answer"] = corr
            elif qtype == "fill_blank":
                if not str(q.get("correct_answer") or "").strip():
                    errors.append(f"Question {idx + 1}: missing fill_blank answer key")
                    continue
            elif qtype == "short_answer":
                rubric = q.get("rubric") or {}
                if not isinstance(rubric, dict):
                    q["rubric"] = {"criteria": ["Explains core concept clearly"], "max_score": points}
                elif "max_score" not in rubric:
                    rubric["max_score"] = points
            else:
                errors.append(f"Question {idx + 1}: unsupported question_type '{qtype}'")
                continue

            seen_prompts.add(norm_p)
            valid.append(q)

        return valid, errors

    def _get_all_seen_surprise_prompts(self, actor_user_id: str) -> tuple[set[str], set[str]]:
        seen_ids, seen_prompts = self._get_previous_surprise_signatures(actor_user_id)
        try:
            for a in self.repo.list_surprise_assignments(actor_user_id):
                for q in a.get("questions") or []:
                    if q.get("id"):
                        seen_ids.add(str(q["id"]))
                    p = str(q.get("prompt_en") or "").strip()
                    if p:
                        seen_prompts.add(re.sub(r"\s+", " ", p.lower()))
        except Exception:
            pass
        return seen_ids, seen_prompts

    def reconcile_expiries(
        self, actor_user_id: str, now_utc: datetime | None = None
    ) -> list[dict[str, Any]]:
        """Server-side expiry enforcement — works without a persistent background worker."""
        now = now_utc or datetime.now(timezone.utc)
        now_iso = now.isoformat()
        assignments = self.repo.list_surprise_assignments(actor_user_id)
        updated: list[dict[str, Any]] = []

        for a in assignments:
            status = a.get("status")
            exp_dt = self._parse_utc(a.get("expires_at"))
            if status == "pending" and exp_dt and now >= exp_dt:
                hist = list(a.get("status_history") or [])
                hist.append({
                    "from": "pending",
                    "to": "skipped",
                    "at": now_iso,
                    "reason": "unattempted_before_expiry",
                })
                a = self.repo.update_surprise_assignment(
                    actor_user_id,
                    a["id"],
                    {
                        "status": "skipped",
                        "expiry_reason": "unattempted_before_expiry",
                        "status_history": hist,
                    },
                )
            elif status == "in_progress" and exp_dt:
                # Section 5 Rule 6: Legitimate in-progress attempts started before expiry
                # are allowed to finish within configured duration_minutes (+2 min network buffer).
                started_dt = self._parse_utc(a.get("started_at")) or exp_dt
                duration_min = int(a.get("duration_minutes") or 12)
                grace_deadline = started_dt + timedelta(minutes=duration_min + 2)
                effective_deadline = max(exp_dt, grace_deadline)
                if now > effective_deadline:
                    hist = list(a.get("status_history") or [])
                    hist.append({
                        "from": "in_progress",
                        "to": "expired",
                        "at": now_iso,
                        "reason": "in_progress_duration_exceeded",
                    })
                    a = self.repo.update_surprise_assignment(
                        actor_user_id,
                        a["id"],
                        {
                            "status": "expired",
                            "expiry_reason": "in_progress_duration_exceeded",
                            "status_history": hist,
                        },
                    )
            updated.append(a)
        return updated

    def evaluate_and_maybe_assign(
        self, actor_user_id: str, now_utc: datetime | None = None, use_ai: bool = True
    ) -> dict[str, Any] | None:
        """Automatically assign a validated surprise test if student has sufficient covered learning."""
        now = now_utc or datetime.now(timezone.utc)
        assignments = self.reconcile_expiries(actor_user_id, now_utc=now)
        config = self.repo.get_surprise_test_config()
        if not config.get("enabled", True):
            return None

        bundle = self.repo.get_profile_bundle(actor_user_id, actor_user_id)
        profile = bundle.get("profile", {})
        if profile.get("role") != "student":
            return None

        sp = bundle.get("student_profile", {})
        prefs = bundle.get("preferences", {})
        age_range = sp.get("age_range") or "10-13"
        eligible_ages = config.get("eligible_age_ranges") or []
        if eligible_ages and age_range not in ("", "prefer_not_to_say") and age_range not in eligible_ages:
            return None

        # Safeguard 1: Max pending/in-progress assignments
        active_pending = [a for a in assignments if a.get("status") in ("pending", "in_progress")]
        if len(active_pending) >= int(config.get("max_pending_tests", 2)):
            return None

        # Safeguard 2: Minimum interval between assignments (also prevents regenerating just because one expired)
        min_interval_h = int(config.get("min_interval_hours", 48))
        if assignments:
            latest_assigned_dt = self._parse_utc(assignments[0].get("assigned_at"))
            if latest_assigned_dt and (now - latest_assigned_dt) < timedelta(hours=min_interval_h):
                return None

        # Safeguard 3: STRICTLY covered topics only (never assess unintroduced curriculum topics)
        today_ids, covered_ids = self._get_covered_topic_ids(actor_user_id)
        selected_subjects = set(prefs.get("subjects_of_interest") or [])
        eligible_subjects = set(config.get("eligible_subject_ids") or [])

        covered_topics: list[dict[str, Any]] = []
        for tid in covered_ids:
            topic = self.curriculum_service.get_topic(tid)
            if not topic or not topic.get("is_published", True):
                continue
            sid = topic["subject_id"]
            if selected_subjects and sid not in selected_subjects:
                continue
            if eligible_subjects and sid not in eligible_subjects:
                continue
            covered_topics.append(topic)

        min_activities = max(1, int(config.get("min_learning_activities", 1)))
        if len(covered_topics) < min_activities:
            return None

        # Rotate away from most recently assessed subject when multiple covered subjects exist
        last_subject = assignments[0].get("subject_id") if assignments else None
        subjects_with_covered = sorted({t["subject_id"] for t in covered_topics})
        if len(subjects_with_covered) > 1 and last_subject in subjects_with_covered:
            candidate_subjects = [s for s in subjects_with_covered if s != last_subject]
        else:
            candidate_subjects = subjects_with_covered

        rng = random.Random(f"auto_assign:{actor_user_id}:{now.strftime('%Y-%m-%d-%H')}:{len(assignments)}")
        chosen_subject = rng.choice(candidate_subjects)
        subject_topics = [t for t in covered_topics if t["subject_id"] == chosen_subject]
        # Prioritize recently studied / today's topics first, then earlier covered topics for retention
        today_set = set(today_ids)
        subject_topics.sort(key=lambda t: (0 if t["id"] in today_set else 1, t["id"]))

        q_count = max(1, min(10, int(config.get("questions_per_test", 5))))
        test_format = rng.choice(["mcq", "quiz", "reading", "written"])
        seen_ids, seen_prompts = self._get_all_seen_surprise_prompts(actor_user_id)

        questions: list[dict[str, Any]] = []
        passage: dict[str, Any] | None = None
        ai_tokens = 0

        # Try AI generation within configured retry limit (skipped on synchronous page loads when use_ai=False)
        max_retries = max(0, int(config.get("max_generation_retries", 2)))
        if use_ai and self.provider_manager is not None and self.provider_manager.get_available_providers():
            for attempt_idx in range(max_retries + 1):
                ai_qs, ai_passage = self._generate_ai_surprise_questions(
                    actor_user_id=actor_user_id,
                    topics=subject_topics,
                    age_range=age_range,
                    test_format=test_format,
                    count=q_count,
                    avoid_prompts=seen_prompts,
                    attempt_nonce=f"{now.isoformat()}:{attempt_idx}",
                )
                valid_qs, _ = self.validate_generated_questions(ai_qs, test_format)
                if valid_qs:
                    questions = valid_qs[:q_count]
                    passage = ai_passage
                    ai_tokens = min(int(config.get("max_generation_tokens", 1200)), len(questions) * 180)
                    break

        # Zero-cost deterministic fallback strictly from covered topics of chosen_subject
        if not questions:
            questions, passage = self._build_deterministic_covered_questions(
                subject_topics, test_format, q_count, seen_ids, seen_prompts, rng
            )

        valid_qs, _ = self.validate_generated_questions(questions, test_format)
        if not valid_qs:
            return None

        avail_hours = max(1, int(config.get("availability_hours", 48)))
        expires_at = (now + timedelta(hours=avail_hours)).isoformat()
        pref_lang = profile.get("preferred_language") or "en"

        assignment_payload = {
            "user_id": actor_user_id,
            "subject_id": chosen_subject,
            "topic_ids": sorted({q["topic_id"] for q in valid_qs}),
            "test_format": test_format,
            "difficulty": "adaptive",
            "language": pref_lang,
            "curriculum_version": "v1",
            "questions": valid_qs,
            "passage": passage,
            "question_count": len(valid_qs),
            "duration_minutes": int(config.get("duration_minutes", 12)),
            "status": "pending",
            "assigned_at": now.isoformat(),
            "available_from": now.isoformat(),
            "expires_at": expires_at,
            "ai_tokens_used": ai_tokens,
        }
        return self.repo.create_surprise_assignment(actor_user_id, assignment_payload)

    def _build_deterministic_covered_questions(
        self,
        covered_topics: list[dict[str, Any]],
        test_format: str,
        count: int,
        seen_ids: set[str],
        seen_prompts: set[str],
        rng: random.Random,
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        questions: list[dict[str, Any]] = []
        passage: dict[str, Any] | None = None

        def _is_fresh(q_item: dict[str, Any]) -> bool:
            p_norm = re.sub(r"\s+", " ", str(q_item.get("prompt_en", "")).strip().lower())
            return q_item.get("id") not in seen_ids and p_norm not in seen_prompts

        if test_format == "written":
            for topic in covered_topics[: min(3, count)]:
                short_qs = [q for q in topic.get("questions", []) if q["question_type"] == "short_answer"]
                if short_qs:
                    qc = copy.deepcopy(short_qs[0])
                    qc["subject_id"] = topic["subject_id"]
                    qc["topic_id"] = topic["id"]
                    questions.append(qc)
                else:
                    questions.append({
                        "id": f"surp_w_{topic['id']}_{uuid.uuid4().hex[:6]}",
                        "subject_id": topic["subject_id"],
                        "topic_id": topic["id"],
                        "question_type": "short_answer",
                        "difficulty": topic.get("difficulty", "beginner"),
                        "prompt_en": f"In your own words, explain the main concept of '{topic['title_en']}' and give an example.",
                        "prompt_ur": f"اپنے الفاظ میں سبق '{topic['title_ur']}' کا بنیادی تصور بیان کریں اور ایک مثال دیں۔",
                        "options": [],
                        "correct_answer": None,
                        "explanation_en": topic.get("explanation_en", ""),
                        "explanation_ur": topic.get("explanation_ur", ""),
                        "rubric": {"criteria": ["Explains core concept", "Provides relevant example"], "max_score": 2.0},
                        "points": 2.0,
                    })
            return questions, None

        if test_format == "reading" and covered_topics:
            ft = covered_topics[0]
            passage = {
                "subject_id": ft["subject_id"],
                "title_en": ft["title_en"],
                "title_ur": ft["title_ur"],
                "body_en": ft.get("explanation_en", ""),
                "body_ur": ft.get("explanation_ur", ""),
            }

        target_types = ("mcq",) if test_format in ("mcq", "reading") else ("true_false", "fill_blank", "mcq")
        used_ids: set[str] = set()
        for fresh_only in (True, False):
            for topic in covered_topics:
                cand = [
                    q for q in topic.get("questions", [])
                    if q["question_type"] in target_types and (not fresh_only or _is_fresh(q))
                ]
                rng.shuffle(cand)
                for q in cand:
                    if q["id"] in used_ids:
                        continue
                    qc = copy.deepcopy(q)
                    qc["subject_id"] = topic["subject_id"]
                    qc["topic_id"] = topic["id"]
                    questions.append(qc)
                    used_ids.add(q["id"])
                    if len(questions) >= count:
                        return questions, passage
        return questions, passage

    def start_assignment(
        self, actor_user_id: str, assignment_id: str, now_utc: datetime | None = None
    ) -> dict[str, Any]:
        now = now_utc or datetime.now(timezone.utc)
        self.reconcile_expiries(actor_user_id, now_utc=now)
        a = self.repo.get_surprise_assignment(actor_user_id, assignment_id)
        if not a:
            raise ValueError("Surprise test assignment not found.")
        status = a["status"]
        if status == "attempted":
            raise ValueError("This surprise test has already been completed.")
        if status in ("skipped", "expired", "cancelled"):
            raise ValueError(f"This surprise test is {status} and cannot be started.")
        if status == "in_progress":
            return a
        if status == "interrupted":
            hist = list(a.get("status_history") or [])
            hist.append({"from": "interrupted", "to": "in_progress", "at": now.isoformat(), "reason": "resumed_by_student"})
            return self.repo.update_surprise_assignment(
                actor_user_id,
                assignment_id,
                {"status": "in_progress", "expiry_reason": None, "status_history": hist},
            )
        exp_dt = self._parse_utc(a.get("expires_at"))
        if exp_dt and now >= exp_dt:
            raise ValueError("This surprise test has expired.")
        hist = list(a.get("status_history") or [])
        hist.append({"from": "pending", "to": "in_progress", "at": now.isoformat(), "reason": "started_by_student"})
        return self.repo.update_surprise_assignment(
            actor_user_id,
            assignment_id,
            {"status": "in_progress", "started_at": now.isoformat(), "status_history": hist},
        )

    def save_draft_answers(
        self, actor_user_id: str, assignment_id: str, draft_answers: dict[str, Any]
    ) -> dict[str, Any]:
        a = self.repo.get_surprise_assignment(actor_user_id, assignment_id)
        if not a:
            raise ValueError("Surprise test assignment not found.")
        if a["status"] not in ("in_progress", "interrupted"):
            raise ValueError("Draft answers can only be saved for an active attempt.")
        return self.repo.update_surprise_assignment(
            actor_user_id, assignment_id, {"draft_answers": draft_answers}
        )

    def mark_technical_interruption(
        self,
        actor_user_id: str,
        assignment_id: str,
        reason: str = "connectivity_or_session_interrupted",
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        """Record a verified technical interruption so it is NOT misclassified as student skipping."""
        now = now_utc or datetime.now(timezone.utc)
        a = self.repo.get_surprise_assignment(actor_user_id, assignment_id)
        if not a:
            raise ValueError("Surprise test assignment not found.")
        if a["status"] not in ("in_progress", "pending"):
            return a
        hist = list(a.get("status_history") or [])
        hist.append({"from": a["status"], "to": "interrupted", "at": now.isoformat(), "reason": reason})
        return self.repo.update_surprise_assignment(
            actor_user_id,
            assignment_id,
            {"status": "interrupted", "expiry_reason": reason, "status_history": hist},
        )

    def submit_assignment(
        self,
        actor_user_id: str,
        assignment_id: str,
        answers: dict[str, Any],
        submission_token: str,
        scoring_service: Any,
        mastery_service: Any,
        orchestrator: Any = None,
        language: str = "en",
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        """Grade, persist, and integrate a surprise test submission with duplicate & expiry guards."""
        now = now_utc or datetime.now(timezone.utc)
        a = self.repo.get_surprise_assignment(actor_user_id, assignment_id)
        if not a:
            raise ValueError("Surprise test assignment not found.")
        if a["status"] == "attempted" or (a.get("submission_token") and a.get("submission_token") == submission_token):
            raise DuplicateSubmissionError("This surprise test has already been submitted.")
        if a["status"] in ("skipped", "expired", "cancelled"):
            raise ValueError(f"Cannot submit a {a['status']} surprise test.")

        exp_dt = self._parse_utc(a.get("expires_at"))
        started_dt = self._parse_utc(a.get("started_at"))
        duration_min = int(a.get("duration_minutes") or 12)
        if a["status"] == "pending":
            if exp_dt and now >= exp_dt:
                self.reconcile_expiries(actor_user_id, now_utc=now)
                raise ValueError("This surprise test expired before it was started.")
        elif a["status"] == "in_progress" and exp_dt and started_dt:
            grace_deadline = max(exp_dt, started_dt + timedelta(minutes=duration_min + 2))
            if now > grace_deadline:
                self.reconcile_expiries(actor_user_id, now_utc=now)
                raise ValueError("The allowed completion time for this surprise test has elapsed.")

        questions = a.get("questions") or []
        graded = scoring_service.score_assessment(questions, answers)

        marks_obtained = float(graded.objective_earned)
        max_marks = float(graded.objective_possible)
        correct_count = 0
        incorrect_count = 0
        unanswered_count = 0
        scoring_method = "deterministic"
        topic_scores: dict[str, dict[str, float]] = {}
        item_feedback: list[dict[str, Any]] = []

        by_qid = {r.question_id: r for r in graded.graded_answers}
        for q in questions:
            qid = q["id"]
            tid = q["topic_id"]
            pts = float(q.get("points") or 1.0)
            ans = answers.get(qid)
            is_blank = ans is None or str(ans).strip() == ""
            if tid not in topic_scores:
                topic_scores[tid] = {"earned": 0.0, "possible": 0.0}

            if q["question_type"] == "short_answer":
                rubric = q.get("rubric") or {}
                q_max = float(rubric.get("max_score") or pts)
                max_marks += q_max
                topic_scores[tid]["possible"] += q_max
                if is_blank:
                    unanswered_count += 1
                    earned = 0.0
                    fb = "No response provided."
                else:
                    scoring_method = "hybrid_rubric"
                    earned, fb = self._evaluate_subjective_answer(
                        actor_user_id, q, str(ans), q_max, orchestrator, language
                    )
                    if earned >= q_max * 0.6:
                        correct_count += 1
                    else:
                        incorrect_count += 1
                marks_obtained += earned
                topic_scores[tid]["earned"] += earned
                item_feedback.append({
                    "question_id": qid,
                    "topic_id": tid,
                    "earned": earned,
                    "possible": q_max,
                    "is_correct": earned >= q_max * 0.6,
                    "feedback": fb,
                })
            else:
                res = by_qid.get(qid)
                q_possible = float(res.max_score if res else pts)
                q_earned = float((res.objective_score or 0.0) if res else 0.0)
                is_corr = bool(res.is_correct) if res else False
                topic_scores[tid]["possible"] += q_possible
                topic_scores[tid]["earned"] += q_earned
                if is_blank:
                    unanswered_count += 1
                elif is_corr:
                    correct_count += 1
                else:
                    incorrect_count += 1
                item_feedback.append({
                    "question_id": qid,
                    "topic_id": tid,
                    "earned": q_earned,
                    "possible": q_possible,
                    "is_correct": is_corr,
                    "correct_answer": q.get("correct_answer"),
                    "explanation": q.get("explanation_ur") if language == "ur" else q.get("explanation_en"),
                })

        pct = round((marks_obtained / max_marks) * 100.0, 1) if max_marks > 0 else 0.0
        topic_breakdown: dict[str, dict[str, Any]] = {}
        strengths: list[str] = []
        areas_to_improve: list[str] = []

        for tid, ts in topic_scores.items():
            t_pct = round((ts["earned"] / ts["possible"]) * 100.0, 1) if ts["possible"] > 0 else 0.0
            t_obj = self.curriculum_service.get_topic(tid)
            t_title = (t_obj.get("title_ur") if language == "ur" else t_obj.get("title_en")) if t_obj else tid
            topic_breakdown[tid] = {
                "topic_id": tid,
                "title": t_title,
                "earned": round(ts["earned"], 2),
                "possible": round(ts["possible"], 2),
                "percentage": t_pct,
            }
            if t_pct >= 75.0:
                strengths.append(t_title)
            else:
                areas_to_improve.append(t_title)

        recommended_next = areas_to_improve[0] if areas_to_improve else (strengths[0] if strengths else "")
        result_summary = {
            "topic_breakdown": topic_breakdown,
            "strengths": strengths,
            "areas_to_improve": areas_to_improve,
            "recommended_next_activity": recommended_next,
            "item_feedback": item_feedback,
        }

        hist = list(a.get("status_history") or [])
        hist.append({"from": a["status"], "to": "attempted", "at": now.isoformat(), "reason": "submitted_by_student"})

        updated = self.repo.update_surprise_assignment(
            actor_user_id,
            assignment_id,
            {
                "status": "attempted",
                "submitted_at": now.isoformat(),
                "answers": answers,
                "submission_token": submission_token,
                "marks_obtained": round(marks_obtained, 2),
                "max_marks": round(max_marks, 2),
                "percentage_score": pct,
                "correct_count": correct_count,
                "incorrect_count": incorrect_count,
                "unanswered_count": unanswered_count,
                "scoring_method": scoring_method,
                "rubric_version": "v1",
                "result_summary": result_summary,
                "status_history": hist,
            },
        )

        # Integrate with Knowledge & Skills Map (source_type="test"; MasteryService requires >=2 attempts for mastery)
        for tid, ts in topic_scores.items():
            if ts["possible"] > 0:
                ratio = ts["earned"] / ts["possible"]
                mastery_service.record_evidence_and_recompute(
                    actor_user_id=actor_user_id,
                    topic_id=tid,
                    source_type="test",
                    source_id=assignment_id,
                    score_ratio=ratio,
                    notes="AI Surprise Test evidence",
                )

        self.repo.record_history(
            actor_user_id,
            a["subject_id"],
            (a.get("topic_ids") or [None])[0],
            "quiz_completed",
            "ai_led",
            {"type": "surprise_test_completed", "assignment_id": assignment_id, "percentage": pct},
        )
        return updated

    def _evaluate_subjective_answer(
        self,
        actor_user_id: str,
        question: dict[str, Any],
        answer_text: str,
        max_score: float,
        orchestrator: Any,
        language: str,
    ) -> tuple[float, str]:
        """Schema-validated rubric evaluation with strict score clamping & zero-cost fallback."""
        words = [w for w in re.split(r"\s+", answer_text.strip()) if w]
        # Deterministic baseline heuristic (used when AI is unavailable or quota exhausted)
        expected_text = str(question.get("explanation_en") or "") + " " + str(question.get("explanation_ur") or "")
        key_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9\u0600-\u06FF]{4,}", expected_text)}
        ans_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9\u0600-\u06FF]{4,}", answer_text)}
        overlap = len(key_tokens & ans_tokens)
        if len(words) >= 6 and overlap >= 2:
            det_score = round(max_score * 0.85, 2)
        elif len(words) >= 3 and overlap >= 1:
            det_score = round(max_score * 0.6, 2)
        elif len(words) >= 2:
            det_score = round(max_score * 0.4, 2)
        else:
            det_score = 0.0
        det_score = max(0.0, min(max_score, det_score))
        det_fb = (
            "Good effort! Review the model explanation to strengthen key details."
            if det_score >= max_score * 0.6
            else "Review the topic explanation and try including the key idea with an example."
        )

        if orchestrator is not None:
            try:
                adv = orchestrator.evaluate_short_answer(
                    user_id=actor_user_id,
                    question_prompt=question.get("prompt_en", ""),
                    rubric=question.get("rubric") or {"max_score": max_score},
                    student_answer=answer_text,
                    language=language,
                )
                if isinstance(adv, dict) and "score" in adv:
                    ai_score = float(adv["score"])
                    # Strict bounds check — AI may NEVER exceed max_score or go negative
                    clamped = round(max(0.0, min(max_score, ai_score)), 2)
                    fb_text = str(adv.get("feedback") or det_fb).strip()
                    return clamped, fb_text
            except Exception:
                pass
        return det_score, det_fb

    def admin_override_assignment(
        self,
        admin_user_id: str,
        admin_role: str,
        assignment_id: str,
        action: str,
        reason: str,
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        """Audited admin override to cancel or reassign a surprise test."""
        if admin_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        if not reason or not reason.strip():
            raise ValueError("An audit reason is required for administrative overrides.")
        now = now_utc or datetime.now(timezone.utc)
        existing = self.repo.get_surprise_assignment(admin_user_id, assignment_id, actor_role="admin")
        if not existing:
            raise ValueError("Surprise test assignment not found.")

        if action == "cancel":
            hist = list(existing.get("status_history") or [])
            hist.append({"from": existing["status"], "to": "cancelled", "at": now.isoformat(), "reason": f"admin_cancelled: {reason.strip()}"})
            res = self.repo.update_surprise_assignment(
                admin_user_id,
                assignment_id,
                {"status": "cancelled", "expiry_reason": reason.strip(), "status_history": hist},
                actor_role="admin",
            )
            self.repo.log_app_audit(
                admin_user_id, "surprise_test_cancel", assignment_id, "allowed", {"reason": reason.strip()}
            )
            return res

        if action == "reassign":
            config = self.repo.get_surprise_test_config()
            if not config.get("allow_reassignment", True):
                raise ValueError("Reassignment is currently disabled in Surprise Test Configuration.")
            avail_hours = max(1, int(config.get("availability_hours", 48)))
            new_payload = {
                "user_id": existing["user_id"],
                "subject_id": existing["subject_id"],
                "topic_ids": existing.get("topic_ids") or [],
                "test_format": existing.get("test_format") or "mcq",
                "difficulty": existing.get("difficulty") or "adaptive",
                "language": existing.get("language") or "en",
                "curriculum_version": existing.get("curriculum_version") or "v1",
                "questions": existing.get("questions") or [],
                "passage": existing.get("passage"),
                "question_count": existing.get("question_count") or len(existing.get("questions") or []),
                "duration_minutes": existing.get("duration_minutes") or int(config.get("duration_minutes", 12)),
                "status": "pending",
                "assigned_at": now.isoformat(),
                "available_from": now.isoformat(),
                "expires_at": (now + timedelta(hours=avail_hours)).isoformat(),
                "reassigned_from_id": assignment_id,
                "status_history": [{"from": None, "to": "pending", "at": now.isoformat(), "reason": f"admin_reassigned: {reason.strip()}"}],
            }
            created = self.repo.create_surprise_assignment(existing["user_id"], new_payload)
            self.repo.log_app_audit(
                admin_user_id,
                "surprise_test_reassign",
                assignment_id,
                "allowed",
                {"new_assignment_id": created["id"], "reason": reason.strip()},
            )
            return created

        raise ValueError("Unsupported admin override action. Use 'cancel' or 'reassign'.")

    def get_active_reminders(
        self, actor_user_id: str, now_utc: datetime | None = None
    ) -> list[dict[str, Any]]:
        """Return supportive reminders (new assignment, 24h reminder, 6h final reminder)."""
        now = now_utc or datetime.now(timezone.utc)
        config = self.repo.get_surprise_test_config()
        first_rem_h = int(config.get("first_reminder_hours", 24))
        final_rem_h = int(config.get("final_reminder_hours", 6))
        assignments = self.reconcile_expiries(actor_user_id, now_utc=now)
        reminders: list[dict[str, Any]] = []

        for a in assignments:
            if a.get("status") != "pending":
                continue
            assigned_dt = self._parse_utc(a.get("assigned_at"))
            exp_dt = self._parse_utc(a.get("expires_at"))
            if not assigned_dt or not exp_dt:
                continue
            hours_left = (exp_dt - now).total_seconds() / 3600.0
            hours_since = (now - assigned_dt).total_seconds() / 3600.0
            if hours_left <= final_rem_h:
                reminders.append({
                    "assignment_id": a["id"],
                    "subject_id": a["subject_id"],
                    "kind": "final_reminder",
                    "remaining_text": self.format_remaining_time(a["expires_at"], now),
                })
            elif hours_since >= first_rem_h:
                reminders.append({
                    "assignment_id": a["id"],
                    "subject_id": a["subject_id"],
                    "kind": "first_reminder",
                    "remaining_text": self.format_remaining_time(a["expires_at"], now),
                })
            else:
                reminders.append({
                    "assignment_id": a["id"],
                    "subject_id": a["subject_id"],
                    "kind": "new_assignment",
                    "remaining_text": self.format_remaining_time(a["expires_at"], now),
                })
        return reminders

    @staticmethod
    def compute_performance_analytics(assignments: list[dict[str, Any]]) -> dict[str, Any]:
        """Compute separated Academic Performance & Participation analytics from persisted assignments.

        Rules (Sections 7 & 9):
        - Pending, Skipped, Expired, Cancelled, and Interrupted tests NEVER count as 0% academic scores.
        - Subject Score = Total Marks Obtained / Total Available Marks × 100.
        - Overall Score = Total Marks Obtained / Total Available Marks × 100.
        - Participation Rate = Attempted / Eligible Assignments × 100
          (excluding cancelled, pending, in_progress, and unresolved interrupted).
        """
        counts = {
            "total_assigned": len(assignments),
            "attempted": 0,
            "skipped": 0,
            "pending": 0,
            "in_progress": 0,
            "expired": 0,
            "cancelled": 0,
            "interrupted": 0,
        }
        total_obtained = 0.0
        total_max = 0.0
        pct_list: list[float] = []
        by_subject: dict[str, dict[str, Any]] = {}
        by_topic: dict[str, dict[str, Any]] = {}
        timeline: list[dict[str, Any]] = []

        for a in assignments:
            st = a.get("status", "pending")
            if st in counts:
                counts[st] += 1
            if st != "attempted":
                continue

            m_obt = float(a.get("marks_obtained") or 0.0)
            m_max = float(a.get("max_marks") or 0.0)
            pct = float(a.get("percentage_score") or 0.0)
            if m_max > 0:
                total_obtained += m_obt
                total_max += m_max
                pct_list.append(pct)

                sid = a["subject_id"]
                if sid not in by_subject:
                    by_subject[sid] = {"subject_id": sid, "marks_obtained": 0.0, "max_marks": 0.0, "tests_count": 0}
                by_subject[sid]["marks_obtained"] += m_obt
                by_subject[sid]["max_marks"] += m_max
                by_subject[sid]["tests_count"] += 1

                timeline.append({
                    "assignment_id": a["id"],
                    "date": a.get("submitted_at") or a.get("assigned_at") or "",
                    "subject_id": sid,
                    "percentage_score": pct,
                    "marks_obtained": m_obt,
                    "max_marks": m_max,
                })

            summary = a.get("result_summary") or {}
            for tid, tb in (summary.get("topic_breakdown") or {}).items():
                if tid not in by_topic:
                    by_topic[tid] = {
                        "topic_id": tid,
                        "title": tb.get("title") or tid,
                        "subject_id": a["subject_id"],
                        "earned": 0.0,
                        "possible": 0.0,
                        "attempts": 0,
                    }
                by_topic[tid]["earned"] += float(tb.get("earned") or 0.0)
                by_topic[tid]["possible"] += float(tb.get("possible") or 0.0)
                by_topic[tid]["attempts"] += 1

        timeline.sort(key=lambda x: x["date"])

        overall_score = round((total_obtained / total_max) * 100.0, 1) if total_max > 0 else None
        avg_score = round(sum(pct_list) / len(pct_list), 1) if pct_list else None

        subject_performance: list[dict[str, Any]] = []
        for sid, sd in sorted(by_subject.items()):
            spct = round((sd["marks_obtained"] / sd["max_marks"]) * 100.0, 1) if sd["max_marks"] > 0 else None
            subject_performance.append({
                "subject_id": sid,
                "tests_count": sd["tests_count"],
                "marks_obtained": round(sd["marks_obtained"], 2),
                "max_marks": round(sd["max_marks"], 2),
                "score_pct": spct,
            })

        topic_performance: list[dict[str, Any]] = []
        for tid, td in sorted(by_topic.items()):
            tpct = round((td["earned"] / td["possible"]) * 100.0, 1) if td["possible"] > 0 else None
            topic_performance.append({
                "topic_id": tid,
                "title": td["title"],
                "subject_id": td["subject_id"],
                "attempts": td["attempts"],
                "score_pct": tpct,
            })

        # Participation Rate = Attempted / Eligible Assignments × 100
        # Exclude cancelled, pending, in_progress, and unresolved interrupted
        eligible_for_participation = counts["attempted"] + counts["skipped"] + counts["expired"]
        participation_rate = (
            round((counts["attempted"] / eligible_for_participation) * 100.0, 1)
            if eligible_for_participation > 0
            else None
        )

        # Trend direction
        if len(timeline) < 2:
            trend = "insufficient_data"
            trend_delta = None
        else:
            trend_delta = round(timeline[-1]["percentage_score"] - timeline[0]["percentage_score"], 1)
            if trend_delta >= 5.0:
                trend = "improving"
            elif trend_delta <= -5.0:
                trend = "needs_attention"
            else:
                trend = "steady"

        return {
            "counts": counts,
            "overall_score": overall_score,
            "average_score": avg_score,
            "participation_rate": participation_rate,
            "eligible_for_participation": eligible_for_participation,
            "subject_performance": subject_performance,
            "topic_performance": topic_performance,
            "timeline": timeline,
            "trend": trend,
            "trend_delta": trend_delta,
        }

    @staticmethod
    def generate_engagement_insights(
        analytics: dict[str, Any], language: str = "en"
    ) -> dict[str, list[str]]:
        """Generate fair, constructive, evidence-based observations (never shaming or diagnostic)."""
        counts = analytics["counts"]
        overall = analytics["overall_score"]
        part_rate = analytics["participation_rate"]
        subj_perf = analytics["subject_performance"]
        topic_perf = analytics["topic_performance"]
        trend = analytics["trend"]

        understanding: list[str] = []
        participation: list[str] = []
        retention: list[str] = []
        recommendations: list[str] = []

        # 1. Academic Understanding
        if overall is None or counts["attempted"] == 0:
            understanding.append(
                "Not enough assessment data yet to summarize academic understanding."
                if language != "ur"
                else "تعلیمی فہم کا خلاصہ پیش کرنے کے لیے ابھی کافی ٹیسٹ ڈیٹا موجود نہیں ہے۔"
            )
        else:
            understanding.append(
                f"Overall academic performance across {counts['attempted']} completed surprise test(s) is {overall}%."
                if language != "ur"
                else f"مکمل کیے گئے {counts['attempted']} سرپرائز ٹیسٹوں میں مجموعی کارکردگی {overall}% ہے۔"
            )
            if trend == "improving":
                understanding.append(
                    f"Recent test scores show steady improvement (+{analytics['trend_delta']}%)."
                    if language != "ur"
                    else f"حالیہ ٹیسٹوں کے نتائج میں واضح بہتری (+{analytics['trend_delta']}%) دیکھی گئی ہے۔"
                )
            elif trend == "needs_attention":
                understanding.append(
                    "Recent scores dipped slightly; reviewing earlier lessons can help rebuild confidence."
                    if language != "ur"
                    else "حالیہ نتائج میں معمولی کمی آئی ہے؛ پچھلے اسباق کا اعادہ اعتماد بحال کرنے میں مدد دے گا۔"
                )
            strong_subjs = [s["subject_id"].upper() for s in subj_perf if (s["score_pct"] or 0) >= 80]
            if strong_subjs:
                understanding.append(
                    f"Strongest subject performance so far: {', '.join(strong_subjs)}."
                    if language != "ur"
                    else f"اب تک سب سے مضبوط مضامین: {', '.join(strong_subjs)}۔"
                )

        # 2. Learning Participation (strictly observable, never shaming)
        if part_rate is None:
            participation.append(
                "Not enough completed or closed assignments yet to measure participation trends."
                if language != "ur"
                else "شرکت کے رجحان کا اندازہ لگانے کے لیے ابھی کافی ریکارڈ موجود نہیں ہے۔"
            )
        else:
            participation.append(
                f"You completed {counts['attempted']} of {analytics['eligible_for_participation']} eligible surprise test(s) ({part_rate}% participation)."
                if language != "ur"
                else f"آپ نے {analytics['eligible_for_participation']} میں سے {counts['attempted']} سرپرائز ٹیسٹ مکمل کیے ({part_rate}% شرکت)۔"
            )
            if counts["skipped"] > 0:
                participation.append(
                    f"{counts['skipped']} assigned test(s) closed before being attempted. Whenever your schedule allows, completing pending tests helps tailor your study plan."
                    if language != "ur"
                    else f"{counts['skipped']} تفویض کردہ ٹیسٹ مقررہ وقت سے پہلے مکمل نہ ہو سکے۔ جب وقت ملے، زیر التواء ٹیسٹ مکمل کرنے سے آپ کا مطالعہ بہتر ہوتا ہے۔"
                )
            if counts["interrupted"] > 0:
                participation.append(
                    f"{counts['interrupted']} attempt(s) were interrupted due to a technical issue and are excluded from skipped counts."
                    if language != "ur"
                    else f"{counts['interrupted']} ٹیسٹ تکنیکی رکاوٹ کی وجہ سے ادھورے رہے اور انہیں چھوڑے گئے ٹیسٹوں میں شمار نہیں کیا گیا۔"
                )

        # 3. Knowledge Retention
        retained = [t["title"] for t in topic_perf if (t["score_pct"] or 0) >= 75]
        needs_rev = [t["title"] for t in topic_perf if (t["score_pct"] or 0) < 70]
        if retained:
            retention.append(
                f"Solid retention demonstrated in: {', '.join(retained[:3])}."
                if language != "ur"
                else f"ان موضوعات پر اچھی یادداشت اور فہم نظر آتا ہے: {', '.join(retained[:3])}۔"
            )
        else:
            retention.append(
                "Complete more surprise tests over time to track long-term knowledge retention."
                if language != "ur"
                else "طویل مدتی یادداشت جانچنے کے لیے وقت کے ساتھ مزید سرپرائز ٹیسٹ مکمل کریں۔"
            )

        # 4. Constructive Recommendations
        if needs_rev:
            recommendations.append(
                f"Recommended revision: revisit {', '.join(needs_rev[:2])} in Subjects & Lessons before your next test."
                if language != "ur"
                else f"تجویز کردہ دہرائی: اگلے ٹیسٹ سے پہلے {', '.join(needs_rev[:2])} کا اعادہ کریں۔"
            )
        if counts["pending"] > 0:
            recommendations.append(
                f"You have {counts['pending']} pending surprise test(s) available — try completing one when you have 10–15 quiet minutes."
                if language != "ur"
                else f"آپ کے {counts['pending']} سرپرائز ٹیسٹ زیر التواء ہیں — جب 10 تا 15 منٹ میسر ہوں تو ایک ٹیسٹ مکمل کریں۔"
            )
        if not recommendations:
            recommendations.append(
                "Keep studying new lessons at your own pace; the AI Tutor will periodically assign fresh check-ins."
                if language != "ur"
                else "اپنی رفتار سے نئے اسباق جاری رکھیں؛ AI ٹیوٹر وقتاً فوقتاً نئے ٹیسٹ تفویض کرتا رہے گا۔"
            )

        return {
            "academic_understanding": understanding,
            "learning_participation": participation,
            "knowledge_retention": retention,
            "recommendations": recommendations,
        }
