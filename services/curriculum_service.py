"""Curriculum service: loads validated bilingual JSON seed files + admin overrides."""

from __future__ import annotations

import copy
import json
import random
from pathlib import Path
from typing import Any

from curriculum.validator import SEED_DIR, load_subjects_catalog
from database.repository import LocalSQLiteRepository


_SEED_CACHE: dict[str, tuple[dict[str, Any], dict[str, dict[str, Any]], list[dict[str, Any]]]] = {}


class CurriculumService:
    """Provides published curriculum to learners and full workflow access to admins."""

    def __init__(self, repo: LocalSQLiteRepository | None = None, seed_dir: Path = SEED_DIR):
        self.repo = repo
        self.seed_dir = seed_dir
        cache_key = str(seed_dir.resolve())
        cached = _SEED_CACHE.get(cache_key)
        if cached is not None:
            self._catalog, self._base_subject_data, self._diagnostic_bank = cached
        else:
            self._catalog = load_subjects_catalog(seed_dir)
            self._base_subject_data: dict[str, dict[str, Any]] = {}
            self._diagnostic_bank: list[dict[str, Any]] = []
            self._load_seed_files()
            _SEED_CACHE[cache_key] = (self._catalog, self._base_subject_data, self._diagnostic_bank)

    def _load_seed_files(self) -> None:
        for subj in self._catalog.get("subjects", []):
            seed_file = subj.get("seed_file")
            if seed_file and (self.seed_dir / seed_file).exists():
                with (self.seed_dir / seed_file).open("r", encoding="utf-8") as fh:
                    self._base_subject_data[subj["id"]] = json.load(fh)
        bank_path = self.seed_dir / "diagnostic_bank.json"
        if bank_path.exists():
            with bank_path.open("r", encoding="utf-8") as fh:
                self._diagnostic_bank = json.load(fh).get("questions", [])

    def _get_overrides(self) -> dict[str, dict[str, Any]]:
        if self.repo is None:
            return {}
        return self.repo.list_curriculum_overrides()

    def list_subjects(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._catalog.get("subjects", []))

    def list_subjects_for_user(self, user_id: str | None = None) -> list[dict[str, Any]]:
        """Return only the subjects selected by the user during onboarding/preferences.

        Falls back to all published subjects for guests or users who have not yet selected subjects.
        """
        all_subjects = self.list_subjects()
        if not user_id or self.repo is None:
            return all_subjects
        try:
            bundle = self.repo.get_profile_bundle(user_id, user_id)
            prefs = bundle.get("preferences") or {}
            selected_ids = list(prefs.get("subjects_of_interest") or [])
            if not selected_ids:
                selected_ids = [
                    e["subject_id"]
                    for e in (bundle.get("enrollments") or [])
                    if isinstance(e, dict) and e.get("subject_id")
                ]
            if not selected_ids:
                return all_subjects
            selected_set = set(selected_ids)
            filtered = [s for s in all_subjects if s["id"] in selected_set]
            return filtered if filtered else all_subjects
        except Exception:
            return all_subjects

    def get_subject(self, subject_id: str) -> dict[str, Any] | None:
        for subj in self._catalog.get("subjects", []):
            if subj["id"] == subject_id:
                return copy.deepcopy(subj)
        return None

    def get_chapters_for_subject(self, subject_id: str, include_unpublished: bool = False) -> list[dict[str, Any]]:
        data = self._base_subject_data.get(subject_id)
        if not data:
            return []
        overrides = self._get_overrides()
        chapters: list[dict[str, Any]] = []
        for ch in copy.deepcopy(data.get("chapters", [])):
            if not include_unpublished and ch.get("status") != "published":
                continue
            filtered_topics = []
            for topic in ch.get("topics", []):
                merged = copy.deepcopy(overrides.get(topic["id"], topic))
                merged["subject_id"] = subject_id
                merged["chapter_id"] = ch["id"]
                if include_unpublished or merged.get("status") == "published":
                    filtered_topics.append(merged)
            ch["topics"] = filtered_topics
            chapters.append(ch)
        return chapters

    def list_all_topics(self, subject_id: str | None = None, include_unpublished: bool = False) -> list[dict[str, Any]]:
        topics: list[dict[str, Any]] = []
        target_subjects = [subject_id] if subject_id else list(self._base_subject_data.keys())
        for sid in target_subjects:
            for ch in self.get_chapters_for_subject(sid, include_unpublished=include_unpublished):
                for topic in ch.get("topics", []):
                    topic["chapter_title_en"] = ch["title_en"]
                    topic["chapter_title_ur"] = ch["title_ur"]
                    topics.append(topic)
        return topics

    def get_topic(self, topic_id: str, include_unpublished: bool = False) -> dict[str, Any] | None:
        for topic in self.list_all_topics(include_unpublished=include_unpublished):
            if topic["id"] == topic_id:
                return topic
        return None

    def get_diagnostic_questions(self, subject_id: str) -> list[dict[str, Any]]:
        """Collect published diagnostic questions across a subject's topics."""
        questions: list[dict[str, Any]] = []
        for topic in self.list_all_topics(subject_id=subject_id, include_unpublished=False):
            for q in topic.get("questions", []):
                if q.get("is_diagnostic", False):
                    q_copy = copy.deepcopy(q)
                    q_copy["subject_id"] = subject_id
                    q_copy["topic_id"] = topic["id"]
                    q_copy["topic_title_en"] = topic["title_en"]
                    q_copy["topic_title_ur"] = topic["title_ur"]
                    questions.append(q_copy)
        # Fallback: if a subject has no explicitly tagged diagnostic questions, pick first MCQ per topic
        if not questions:
            for topic in self.list_all_topics(subject_id=subject_id, include_unpublished=False):
                for q in topic.get("questions", []):
                    if q["question_type"] in ("mcq", "true_false"):
                        q_copy = copy.deepcopy(q)
                        q_copy["subject_id"] = subject_id
                        q_copy["topic_id"] = topic["id"]
                        q_copy["topic_title_en"] = topic["title_en"]
                        q_copy["topic_title_ur"] = topic["title_ur"]
                        questions.append(q_copy)
                        break
        return questions

    def get_age_adaptive_diagnostic_questions(
        self,
        subject_ids: list[str],
        age_range: str = "10-13",
        user_seed: str = "",
        questions_per_subject: int = 3,
    ) -> list[dict[str, Any]]:
        """Build a unique, age-appropriate, multi-subject diagnostic for a learner.

        Combines the age-tagged diagnostic bank and published topic diagnostic items,
        prioritizing questions matched to the learner's age_range and shuffling with a
        user/attempt-specific seed so different learners receive different questions.
        """
        rng = random.Random(user_seed or None)
        age = age_range if age_range in ("6-9", "10-13", "14-17", "18+", "prefer_not_to_say") else "10-13"
        selected_all: list[dict[str, Any]] = []

        for sid in subject_ids:
            subj = self.get_subject(sid)
            if not subj or subj.get("content_readiness") != "populated":
                continue

            # Gather age-matched pool from diagnostic_bank.json
            bank_exact = [
                copy.deepcopy(q)
                for q in self._diagnostic_bank
                if q.get("subject_id") == sid and age in q.get("age_groups", [])
            ]
            bank_other = [
                copy.deepcopy(q)
                for q in self._diagnostic_bank
                if q.get("subject_id") == sid and age not in q.get("age_groups", [])
            ]
            # Also include published topic diagnostic questions as supplementary pool
            topic_qs = self.get_diagnostic_questions(sid)
            # Filter topic_qs by rough age-appropriate difficulty
            preferred_diffs = {
                "6-9": {"beginner"},
                "10-13": {"beginner", "intermediate"},
                "14-17": {"intermediate", "advanced"},
                "18+": {"intermediate", "advanced"},
                "prefer_not_to_say": {"beginner", "intermediate"},
            }[age]
            topic_exact = [q for q in topic_qs if q.get("difficulty", "beginner") in preferred_diffs]
            topic_other = [q for q in topic_qs if q.get("difficulty", "beginner") not in preferred_diffs]

            rng.shuffle(bank_exact)
            rng.shuffle(topic_exact)
            rng.shuffle(bank_other)
            rng.shuffle(topic_other)

            combined = bank_exact + topic_exact + bank_other + topic_other
            chosen: list[dict[str, Any]] = []
            seen_ids: set[str] = set()
            seen_topics: set[str] = set()

            # First pass: maximize topic diversity within the subject
            for q in combined:
                if q["id"] in seen_ids:
                    continue
                if q["topic_id"] not in seen_topics:
                    q["subject_id"] = sid
                    q["subject_name_en"] = subj["name_en"]
                    q["subject_name_ur"] = subj["name_ur"]
                    chosen.append(q)
                    seen_ids.add(q["id"])
                    seen_topics.add(q["topic_id"])
                if len(chosen) >= questions_per_subject:
                    break

            # Second pass: fill remaining slots if needed
            if len(chosen) < questions_per_subject:
                for q in combined:
                    if q["id"] in seen_ids:
                        continue
                    q["subject_id"] = sid
                    q["subject_name_en"] = subj["name_en"]
                    q["subject_name_ur"] = subj["name_ur"]
                    chosen.append(q)
                    seen_ids.add(q["id"])
                    if len(chosen) >= questions_per_subject:
                        break

            selected_all.extend(chosen)

        return selected_all

    def admin_update_topic(
        self,
        actor_user_id: str,
        actor_role: str,
        topic_id: str,
        updates: dict[str, Any],
        new_status: str,
        change_summary: str = "",
    ) -> dict[str, Any]:
        if self.repo is None:
            raise RuntimeError("Repository is required for admin curriculum edits.")
        existing = self.get_topic(topic_id, include_unpublished=True)
        if not existing:
            raise ValueError(f"Topic '{topic_id}' not found.")
        merged = {**existing, **updates}
        saved = self.repo.save_curriculum_topic_override(
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            subject_id=existing["subject_id"],
            chapter_id=existing["chapter_id"],
            topic_data=merged,
            status=new_status,
            change_summary=change_summary,
        )
        # Automatically generate/refresh simulation blueprint for the updated/new topic
        try:
            from services.simulation_generator import SimulationGeneratorProcess

            subj = self.get_subject(existing["subject_id"]) or {"id": existing["subject_id"]}
            chapters = self.get_chapters_for_subject(existing["subject_id"], include_unpublished=True)
            ch = next((c for c in chapters if c["id"] == existing["chapter_id"]), {"id": existing["chapter_id"]})
            SimulationGeneratorProcess().ensure_topic_simulation(subj, ch, merged, persist=True)
        except Exception:
            pass
        return saved
