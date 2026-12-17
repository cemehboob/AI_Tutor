"""Automatic Simulation Generator Process (Subject + Chapter + Topic aware).

This dedicated process is responsible for resolving, generating, and caching
topic-accurate educational simulation blueprints using all three curriculum parameters:
  1. Subject
  2. Chapter
  3. Topic

Whenever a new topic is added or updated in the curriculum, this process automatically
generates the appropriate simulation blueprint (both English and Urdu) without manual work.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

REGISTRY_PATH = Path(__file__).resolve().parent.parent / "curriculum" / "seed" / "simulations_registry.json"


def _has_word(text: str, keywords: tuple[str, ...]) -> bool:
    """Whole-word (or exact phrase) case-insensitive check so 'stem' never matches 'system'."""
    t = (text or "").lower()
    for kw in keywords:
        if re.search(rf"\b{re.escape(kw.lower())}\b", t):
            return True
    return False


class SimulationGeneratorProcess:
    """Generates and caches topic-tailored simulation blueprints from (subject, chapter, topic)."""

    def __init__(self, registry_path: Path = REGISTRY_PATH):
        self.registry_path = registry_path
        self._registry: dict[str, dict[str, Any]] = {}
        self._load_registry()

    def _load_registry(self) -> None:
        if self.registry_path.exists():
            try:
                data = json.loads(self.registry_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._registry = data
            except Exception:
                self._registry = {}

    def _persist_registry(self) -> None:
        """Persist generated blueprints to disk if writable (gracefully skipped on read-only mounts)."""
        try:
            self.registry_path.parent.mkdir(parents=True, exist_ok=True)
            self.registry_path.write_text(
                json.dumps(self._registry, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    @staticmethod
    def _fingerprint(subject: dict[str, Any], chapter: dict[str, Any] | None, topic: dict[str, Any]) -> str:
        raw = "|".join(
            [
                str(subject.get("id", "")),
                str((chapter or {}).get("id", topic.get("chapter_id", ""))),
                str((chapter or {}).get("title_en", "")),
                str(topic.get("id", "")),
                str(topic.get("title_en", "")),
                str(topic.get("curriculum_version", 1)),
            ]
        )
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]

    @staticmethod
    def resolve_visual_archetype(
        subject: dict[str, Any],
        chapter: dict[str, Any] | None,
        topic: dict[str, Any],
    ) -> str:
        """Determine the exact visual diagram archetype using Subject, Chapter, and Topic."""
        sid = (subject.get("id") or topic.get("subject_id") or "").lower()
        ch_title = ((chapter or {}).get("title_en") or "").lower()
        t_title = (topic.get("title_en") or "").lower()
        t_exp = (topic.get("explanation_en") or "").lower()
        combined_tc = f"{t_title} {ch_title}"

        # --- 1. Human Body & Biology (whole-word matching!) ---
        if _has_word(t_title, ("digestive", "digestion", "stomach", "intestine", "nutrition")):
            if _has_word(t_title, ("photosynthesis",)):
                return "photosynthesis"
            return "human_digestive"
        if _has_word(t_title, ("respiratory", "breathing", "lungs", "inhale", "exhale")):
            return "human_respiratory"
        if _has_word(t_title, ("circulatory", "heart", "blood", "circulation", "arteries")):
            return "human_circulatory"
        if _has_word(t_title, ("nervous", "brain", "senses", "five senses", "neurons")):
            return "human_nervous"
        if _has_word(t_title, ("skeleton", "bones", "joints", "muscles")):
            return "human_skeleton"
        if _has_word(t_title, ("food chain", "food chains", "food web", "food webs", "ecosystem", "ecosystems", "habitat", "habitats", "biodiversity")):
            return "food_chain"
        if _has_word(t_title, ("photosynthesis", "plant", "plants", "root", "roots", "stem", "stems", "leaf", "leaves", "flower", "flowers", "pollination", "seed", "seeds", "transpiration")):
            return "photosynthesis"
        if _has_word(t_title, ("cell", "cells", "microscope", "tissue", "tissues", "organ", "organs", "mitosis", "dna", "microbes", "immunity", "vaccines")):
            return "cell"

        # --- 2. General Science & Earth/Space ---
        if _has_word(t_title, ("water cycle", "cloud", "clouds", "rain", "weather", "clean water", "evaporation", "atmosphere", "seasons")):
            return "water_cycle"
        if _has_word(t_title, ("states of matter", "solid", "liquid", "gas", "matter")):
            return "states_of_matter"
        if _has_word(t_title, ("solar", "planet", "planets", "moon", "sun", "space", "day, night", "earth")):
            return "solar_system"

        # --- 3. Physics ---
        if sid == "physics" or _has_word(t_title, ("force", "forces", "motion", "speed", "gravity", "friction", "energy", "work", "mass", "circuit", "magnet", "si units", "measurement")):
            return "physics_motion"

        # --- 4. Chemistry ---
        if _has_word(t_title, ("acid", "acids", "base", "bases", "neutralization", "ph")):
            return "chemistry_ph"
        if sid == "chemistry" or _has_word(t_title, ("atom", "molecule", "element", "elements", "periodic", "compound", "compounds", "mixture", "mixtures", "metal", "metals", "solution", "solutions")):
            return "chemistry"

        # --- 5. Mathematics ---
        if sid == "math":
            if _has_word(t_title, ("place value", "addition", "subtraction", "rounding", "even", "odd")):
                return "math_place_value"
            if _has_word(t_title, ("fraction", "fractions", "percent", "percentages", "ratio", "ratios", "decimal", "decimals")):
                return "math_bars"
            if _has_word(t_title, ("angle", "angles", "triangle", "triangles", "perimeter", "area", "shape", "shapes", "geometry")):
                return "math_geo"
            return "math_flow"

        # --- 6. Computer Fundamentals ---
        if sid == "computer_fundamentals":
            if _has_word(t_title, ("spreadsheet", "spreadsheets", "table", "tables", "excel", "chart", "data")):
                return "spreadsheet_table"
            if _has_word(t_title, ("password", "passwords", "safe", "safety", "scam", "scams", "phishing", "privacy", "citizen", "security", "personal data")):
                return "computer_safety"
            return "computer"

        # --- 7. Languages (English & Urdu) ---
        if sid in ("english", "urdu"):
            return "language"

        # --- 8. Geography, Pakistan Studies, Social Studies & Islamiat ---
        if _has_word(combined_tc, ("map", "maps", "compass", "province", "provinces", "river", "rivers", "punjab", "sindh", "khyber", "balochistan", "mountain", "geography")):
            return "map_compass"
        if sid == "islamiat" or _has_word(combined_tc, ("pillar", "pillars", "tawheed", "prophethood", "quran", "truthfulness", "respect", "islam")):
            return "islamic_pillars"
        if sid in ("pakistan_studies", "social_studies"):
            return "timeline"

        # --- 9. Chapter-level fallback for Biology or novel topics ---
        if sid == "biology":
            if _has_word(ch_title, ("human", "body", "organ")):
                return "human_digestive"
            if _has_word(t_exp, ("food chain", "ecosystem", "habitat")):
                return "food_chain"
            return "bio_cycle"

        return "bio_cycle"

    @staticmethod
    def recommend_style(
        subject: dict[str, Any],
        chapter: dict[str, Any] | None,
        topic: dict[str, Any],
    ) -> str:
        sid = (subject.get("id") or topic.get("subject_id") or "").lower()
        t_title = (topic.get("title_en") or "").lower()
        if sid == "math":
            return "worked_example"
        if sid in ("biology", "chemistry", "physics", "general_science", "computer_fundamentals"):
            if _has_word(t_title, ("spreadsheet", "table", "algorithm", "programming")):
                return "process_flow"
            return "process_flow"
        if sid in ("english", "urdu", "islamiat", "pakistan_studies", "social_studies"):
            return "concept_cards"
        return "process_flow"

    def ensure_topic_simulation(
        self,
        subject: dict[str, Any],
        chapter: dict[str, Any] | None,
        topic: dict[str, Any],
        persist: bool = True,
    ) -> dict[str, Any]:
        """Return existing up-to-date simulation blueprint or auto-generate one for (subject, chapter, topic)."""
        tid = topic.get("id", "topic")
        fp = self._fingerprint(subject, chapter, topic)
        existing = self._registry.get(tid)
        if existing and existing.get("fingerprint") == fp:
            return existing

        archetype = self.resolve_visual_archetype(subject, chapter, topic)
        rec_style = self.recommend_style(subject, chapter, topic)
        blueprint = {
            "topic_id": tid,
            "subject_id": subject.get("id", topic.get("subject_id", "")),
            "chapter_id": (chapter or {}).get("id", topic.get("chapter_id", "")),
            "chapter_title_en": (chapter or {}).get("title_en", ""),
            "chapter_title_ur": (chapter or {}).get("title_ur", ""),
            "topic_title_en": topic.get("title_en", ""),
            "topic_title_ur": topic.get("title_ur", ""),
            "visual_archetype": archetype,
            "recommended_style": rec_style,
            "supported_styles": [
                "process_flow",
                "worked_example",
                "concept_cards",
                "visual_lab",
                "quick_recall",
            ],
            "supported_languages": ["en", "ur"],
            "fingerprint": fp,
        }
        self._registry[tid] = blueprint
        if persist:
            self._persist_registry()
        return blueprint

    def sync_all_curriculum_simulations(self, curriculum_service: Any, persist: bool = True) -> dict[str, int]:
        """Scan every Subject -> Chapter -> Topic and auto-generate any missing or outdated simulations."""
        generated = 0
        total = 0
        for subj in curriculum_service.list_subjects():
            chapters = curriculum_service.get_chapters_for_subject(subj["id"], include_unpublished=True)
            for ch in chapters:
                for topic in ch.get("topics", []):
                    total += 1
                    tid = topic["id"]
                    fp = self._fingerprint(subj, ch, topic)
                    if tid not in self._registry or self._registry[tid].get("fingerprint") != fp:
                        self.ensure_topic_simulation(subj, ch, topic, persist=False)
                        generated += 1
        if persist and generated > 0:
            self._persist_registry()
        return {"total_topics": total, "generated_or_updated": generated}
