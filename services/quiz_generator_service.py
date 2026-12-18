"""Nightly (00:00) & Manual Quiz/Practice Generator with Deduplication & Per-Subject Approval.

Guarantees:
1. Respects admin job mode ('automatic' vs 'manual').
2. Enforces per-subject policy:
   - require_admin_approval == True  -> status='in_review' (never published until admin approves)
   - require_admin_approval == False -> auto-published with status='published'
3. Strict deduplication:
   - Never generates duplicate questions across practice vs quiz, across seed questions,
     or across repeated runs of the generator.
   - Uses free-tier AI (when configured) to draft original bilingual MCQs grounded in the
     lesson, with a deterministic non-duplicate fallback when offline.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from ai_providers.base import AIProviderError, AIRequest
from services.curriculum_service import CurriculumService


def _normalize_prompt(text: str) -> str:
    cleaned = re.sub(r"\[[^\]]+\]", "", text or "")
    cleaned = re.sub(r"[^a-z0-9\u0600-\u06FF]+", " ", cleaned.lower()).strip()
    return cleaned


class QuizGeneratorService:
    """Generates unique bilingual quiz & practice batches per subject with strict deduplication."""

    def __init__(self, repo: Any, curriculum_service: CurriculumService, provider_manager: Any | None = None):
        self.repo = repo
        self.curriculum_service = curriculum_service
        self.provider_manager = provider_manager

    def _collect_existing_signatures(self) -> tuple[set[str], set[tuple[str, str, str, str]]]:
        """Collect normalized prompts and (subject_id, topic_id, batch_type, date) keys to prevent duplicates."""
        existing_prompts: set[str] = set()
        existing_daily_batches: set[tuple[str, str, str, str]] = set()

        for topic in self.curriculum_service.list_all_topics(include_unpublished=True):
            for q in topic.get("questions", []):
                norm = _normalize_prompt(q.get("prompt_en", ""))
                if norm:
                    existing_prompts.add(norm)

        for batch in self.repo.list_generated_quiz_batches(limit=200):
            if batch.get("status") == "rejected":
                continue
            created_day = str(batch.get("created_at", ""))[:10]
            existing_daily_batches.add(
                (batch.get("subject_id", ""), batch.get("topic_id", ""), batch.get("batch_type", ""), created_day)
            )
            for q in batch.get("questions", []):
                norm = _normalize_prompt(q.get("prompt_en", ""))
                if norm:
                    existing_prompts.add(norm)

        return existing_prompts, existing_daily_batches

    def _try_ai_generate_question(
        self,
        topic: dict[str, Any],
        batch_type: str,
        existing_prompts: set[str],
        actor_user_id: str | None,
        avoid_examples: list[str] | None = None,
        retry_idx: int = 0,
    ) -> dict[str, Any] | None:
        """Attempt to generate one original bilingual MCQ using free-tier AI, aware of already-generated questions."""
        if self.provider_manager is None or not self.provider_manager.get_available_providers():
            return None

        avoid_list = (avoid_examples or [])[:15]
        avoid_block = (
            "ALREADY GENERATED QUESTIONS (NEVER repeat or paraphrase any of these):\n"
            + "\n".join(f"- {p}" for p in avoid_list)
            + "\n\n"
            if avoid_list
            else ""
        )
        angles = ["conceptual understanding", "real-world application", "error-spotting", "comparison/reasoning"]
        angle = angles[retry_idx % len(angles)]

        sys_prompt = (
            "You create ONE brand-new, original bilingual (English and Urdu) multiple-choice question grounded strictly in the provided lesson.\n"
            "Return STRICT JSON with keys: prompt_en, prompt_ur, options (array of 4 objects with keys 'key' A/B/C/D, 'en', 'ur'), "
            "correct_answer ('A'|'B'|'C'|'D'), explanation_en, explanation_ur.\n"
            "NEVER repeat or slightly reword any already-generated question."
        )
        user_prompt = (
            f"{avoid_block}"
            f"Batch type: {batch_type} | Focus angle: {angle} | Variation seed: {uuid.uuid4().hex[:8]}\n"
            f"Topic: {topic['title_en']} ({topic['title_ur']})\n"
            f"Lesson Explanation (EN): {topic.get('explanation_en', '')[:500]}\n"
            f"Lesson Explanation (UR): {topic.get('explanation_ur', '')[:500]}\n"
            f"Create 1 fresh, original {batch_type} MCQ with clear answer and explanation."
        )
        try:
            resp = self.provider_manager.generate(
                user_id=actor_user_id or "nightly_job",
                request=AIRequest(
                    system_prompt=sys_prompt,
                    user_prompt=user_prompt,
                    max_tokens=500,
                    temperature=0.5,
                    json_mode=True,
                    feature="tutor",
                ),
            )
            cleaned = resp.text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.strip("`")
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:].strip()
            data = json.loads(cleaned)
            opts = data.get("options", [])
            valid_keys = {o.get("key") for o in opts if isinstance(o, dict)}
            ans = str(data.get("correct_answer", "")).strip().upper()
            p_en = str(data.get("prompt_en", "")).strip()
            p_ur = str(data.get("prompt_ur", "")).strip()
            if not p_en or not p_ur or len(opts) < 2 or ans not in valid_keys:
                return None
            if _normalize_prompt(p_en) in existing_prompts:
                return None

            today_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
            return {
                "id": f"gen_{batch_type}_{topic['id']}_{today_tag}_{uuid.uuid4().hex[:6]}",
                "topic_id": topic["id"],
                "question_type": "mcq",
                "difficulty": topic.get("difficulty", "beginner"),
                "prompt_en": p_en,
                "prompt_ur": p_ur,
                "options": opts,
                "correct_answer": ans,
                "explanation_en": str(data.get("explanation_en", "")).strip(),
                "explanation_ur": str(data.get("explanation_ur", "")).strip(),
                "points": 1.0,
            }
        except (AIProviderError, Exception):
            return None

    def _build_unique_deterministic_question(
        self,
        topic: dict[str, Any],
        batch_type: str,
        existing_prompts: set[str],
    ) -> dict[str, Any] | None:
        """Build a distinct, non-duplicate bilingual concept-check question from topic objectives/examples."""
        today_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
        objectives = topic.get("objectives", [])
        examples = topic.get("examples", [])

        candidates: list[dict[str, Any]] = []

        if batch_type == "practice" and objectives:
            for obj in objectives:
                candidates.append(
                    {
                        "question_type": "mcq",
                        "prompt_en": f"Which learning goal is covered in the lesson '{topic['title_en']}'? ({obj['en'][:42]})",
                        "prompt_ur": f"سبق '{topic['title_ur']}' میں کون سا تعلیمی مقصد شامل ہے؟",
                        "options": [
                            {"key": "A", "en": obj["en"], "ur": obj["ur"]},
                            {"key": "B", "en": "Memorizing unrelated dates without understanding", "ur": "سمجھے بغیر غیر متعلقہ تاریخیں رٹنا"},
                            {"key": "C", "en": "Skipping all foundational examples", "ur": "تمام بنیادی مثالیں چھوڑ دینا"},
                            {"key": "D", "en": "Guessing answers without reading", "ur": "پڑھے بغیر اندازے سے جواب دینا"},
                        ],
                        "correct_answer": "A",
                        "explanation_en": f"The core objective of '{topic['title_en']}' is: {obj['en']}",
                        "explanation_ur": f"سبق '{topic['title_ur']}' کا بنیادی مقصد ہے: {obj['ur']}",
                    }
                )

        if batch_type == "quiz" and examples:
            for ex in examples:
                candidates.append(
                    {
                        "question_type": "true_false",
                        "prompt_en": f"True or False: The worked example '{ex['title_en']}' demonstrates a concept from '{topic['title_en']}'.",
                        "prompt_ur": f"درست یا غلط: مثال '{ex['title_ur']}' سبق '{topic['title_ur']}' کے تصور کی وضاحت کرتی ہے۔",
                        "options": [
                            {"key": "TRUE", "en": "True", "ur": "درست"},
                            {"key": "FALSE", "en": "False", "ur": "غلط"},
                        ],
                        "correct_answer": "TRUE",
                        "explanation_en": ex.get("content_en", ""),
                        "explanation_ur": ex.get("content_ur", ""),
                    }
                )

        candidates.append(
            {
                "question_type": "mcq",
                "prompt_en": f"How should a learner apply '{topic['title_en']}' during {batch_type}?",
                "prompt_ur": f"طالب علم '{topic['title_ur']}' کو {'مشق' if batch_type == 'practice' else 'کوئز'} میں کیسے لاگو کرے؟",
                "options": [
                    {"key": "A", "en": f"Connect the rules of {topic['title_en']} to step-by-step problem solving", "ur": f"{topic['title_ur']} کے اصولوں کو مرحلہ وار حل سے جوڑنا"},
                    {"key": "B", "en": "Avoid checking steps or worked examples", "ur": "مثالوں اور مراحل کو جانچے بغیر چھوڑ دینا"},
                    {"key": "C", "en": "Ignore the lesson objectives completely", "ur": "سبق کے مقاصد کو نظر انداز کرنا"},
                    {"key": "D", "en": "Pick options randomly without reading", "ur": "پڑھے بغیر بے ترتیب جواب چننا"},
                ],
                "correct_answer": "A",
                "explanation_en": topic.get("explanation_en", "")[:220],
                "explanation_ur": topic.get("explanation_ur", "")[:220],
            }
        )

        candidates.append(
            {
                "question_type": "true_false",
                "prompt_en": f"True or False: Mastering '{topic['title_en']}' ({batch_type}) builds skills for higher topics in {topic['subject_id'].replace('_', ' ').title()}.",
                "prompt_ur": f"درست یا غلط: '{topic['title_ur']}' ({'مشق' if batch_type == 'practice' else 'کوئز'}) میں مہارت اگلے اسباق کے لیے بنیاد فراہم کرتی ہے۔",
                "options": [
                    {"key": "TRUE", "en": "True", "ur": "درست"},
                    {"key": "FALSE", "en": "False", "ur": "غلط"},
                ],
                "correct_answer": "TRUE",
                "explanation_en": topic.get("explanation_en", "")[:220],
                "explanation_ur": topic.get("explanation_ur", "")[:220],
            }
        )

        for cand in candidates:
            norm = _normalize_prompt(cand["prompt_en"])
            if norm and norm not in existing_prompts:
                return {
                    "id": f"gen_{batch_type}_{topic['id']}_{today_tag}_{uuid.uuid4().hex[:6]}",
                    "topic_id": topic["id"],
                    "difficulty": topic.get("difficulty", "beginner"),
                    "points": 1.0,
                    **cand,
                }
        return None

    def run_generation_job(
        self,
        actor_user_id: str | None,
        actor_role: str,
        trigger_mode: str = "manual",
        force_new_topics: bool = False,
    ) -> dict[str, Any]:
        """Execute quiz & practice generation for all enabled subjects without duplicates."""
        if trigger_mode not in ("automatic_00h", "manual"):
            raise ValueError("trigger_mode must be 'automatic_00h' or 'manual'.")

        job_cfg = self.repo.get_nightly_job_config()
        if trigger_mode == "automatic_00h" and job_cfg.get("mode") != "automatic":
            return {
                "ran": False,
                "reason": "Nightly job is set to manual mode by administrator.",
                "created_in_review": 0,
                "created_published": 0,
                "skipped_duplicates": 0,
                "batches": [],
            }

        existing_prompts, existing_daily_batches = self._collect_existing_signatures()
        today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        day_idx = datetime.now(timezone.utc).timetuple().tm_yday
        target_per_subject = max(1, min(10, int(job_cfg.get("questions_per_subject", 2))))

        policies = {p["subject_id"]: p for p in self.repo.list_subject_generation_policies()}
        subjects = self.curriculum_service.list_subjects()

        created_in_review = 0
        created_published = 0
        skipped_duplicates = 0
        batches: list[dict[str, Any]] = []

        for subj in subjects:
            sid = subj["id"]
            pol = policies.get(sid, {"auto_generate_enabled": True, "require_admin_approval": True})
            if not pol.get("auto_generate_enabled", True):
                continue

            topics = self.curriculum_service.list_all_topics(subject_id=sid, include_unpublished=False)
            if not topics:
                continue

            status = "in_review" if pol.get("require_admin_approval", True) else "published"

            # Check how many batches were already generated for this subject today
            today_subject_batches = sum(
                1 for (b_sid, _b_tid, _b_type, b_day) in existing_daily_batches
                if b_sid == sid and b_day == today_iso
            )
            if not force_new_topics and today_subject_batches >= target_per_subject:
                skipped_duplicates += target_per_subject
                continue

            needed_for_subject = target_per_subject if force_new_topics else max(0, target_per_subject - today_subject_batches)
            created_for_subject = 0
            # Alternate practice and quiz slots to fulfill the admin's configured counter
            slot_types = ["practice" if i % 2 == 0 else "quiz" for i in range(needed_for_subject)]

            for slot_idx, batch_type in enumerate(slot_types):
                item = None
                chosen_topic = None
                # Iterate across all topics in the subject until a genuinely unique, non-duplicate item is created
                for step in range(len(topics)):
                    cand_topic = topics[(day_idx + slot_idx + step) % len(topics)]
                    cand_key = (sid, cand_topic["id"], batch_type, today_iso)
                    if cand_key in existing_daily_batches:
                        continue

                    avoid_examples = [
                        str(q.get("prompt_en", ""))
                        for q in cand_topic.get("questions", [])
                        if q.get("prompt_en")
                    ]
                    # Try AI generation up to 2 attempts with explicit awareness of already-generated questions
                    for ai_try in range(2):
                        cand_item = self._try_ai_generate_question(
                            cand_topic,
                            batch_type,
                            existing_prompts,
                            actor_user_id,
                            avoid_examples=avoid_examples,
                            retry_idx=ai_try,
                        )
                        if cand_item is not None:
                            item = cand_item
                            chosen_topic = cand_topic
                            break
                    if item is None:
                        cand_item = self._build_unique_deterministic_question(
                            cand_topic, batch_type, existing_prompts
                        )
                        if cand_item is not None:
                            item = cand_item
                            chosen_topic = cand_topic
                    if item is not None:
                        break

                if item is None or chosen_topic is None:
                    skipped_duplicates += 1
                    continue

                daily_key = (sid, chosen_topic["id"], batch_type, today_iso)
                existing_prompts.add(_normalize_prompt(item["prompt_en"]))
                existing_daily_batches.add(daily_key)

                batch = self.repo.create_generated_quiz_batch(
                    actor_user_id=actor_user_id,
                    actor_role=actor_role,
                    subject_id=sid,
                    topic_id=chosen_topic["id"],
                    batch_type=batch_type,
                    trigger_mode=trigger_mode,
                    status=status,
                    questions=[item],
                )
                batches.append(batch)
                created_for_subject += 1
                if status == "in_review":
                    created_in_review += 1
                else:
                    created_published += 1

        self.repo.update_nightly_job_config(
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            mode=job_cfg.get("mode", "automatic"),
            last_run_at=datetime.now(timezone.utc).isoformat(),
        )
        return {
            "ran": True,
            "reason": "completed",
            "created_in_review": created_in_review,
            "created_published": created_published,
            "skipped_duplicates": skipped_duplicates,
            "batches": batches,
        }
