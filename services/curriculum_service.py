"""Curriculum service: loads validated bilingual JSON seed files + admin overrides."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from curriculum.validator import SEED_DIR, load_subjects_catalog
from database.repository import LocalSQLiteRepository


class CurriculumService:
    """Provides published curriculum to learners and full workflow access to admins."""

    def __init__(self, repo: LocalSQLiteRepository | None = None, seed_dir: Path = SEED_DIR):
        self.repo = repo
        self.seed_dir = seed_dir
        self._catalog = load_subjects_catalog(seed_dir)
        self._base_subject_data: dict[str, dict[str, Any]] = {}
        self._load_seed_files()

    def _load_seed_files(self) -> None:
        for subj in self._catalog.get("subjects", []):
            seed_file = subj.get("seed_file")
            if seed_file and (self.seed_dir / seed_file).exists():
                with (self.seed_dir / seed_file).open("r", encoding="utf-8") as fh:
                    self._base_subject_data[subj["id"]] = json.load(fh)

    def _get_overrides(self) -> dict[str, dict[str, Any]]:
        if self.repo is None:
            return {}
        return self.repo.list_curriculum_overrides()

    def list_subjects(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._catalog.get("subjects", []))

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
                        q_copy["topic_id"] = topic["id"]
                        q_copy["topic_title_en"] = topic["title_en"]
                        q_copy["topic_title_ur"] = topic["title_ur"]
                        questions.append(q_copy)
                        break
        return questions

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
        return self.repo.save_curriculum_topic_override(
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            subject_id=existing["subject_id"],
            chapter_id=existing["chapter_id"],
            topic_data=merged,
            status=new_status,
            change_summary=change_summary,
        )
