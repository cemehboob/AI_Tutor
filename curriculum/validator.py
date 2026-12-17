"""Curriculum JSON schema, bilingual consistency, and prerequisite DAG validator."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

CURRICULUM_DIR = Path(__file__).resolve().parent
SEED_DIR = CURRICULUM_DIR / "seed"
SCHEMA_PATH = CURRICULUM_DIR / "schema.json"

REQUIRED_SUBJECT_IDS = {
    "math",
    "english",
    "urdu",
    "physics",
    "biology",
    "general_science",
    "chemistry",
    "social_studies",
    "pakistan_studies",
    "islamiat",
    "computer_fundamentals",
}


@dataclass
class ValidationReport:
    valid: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    subjects_checked: int = 0
    topics_checked: int = 0
    questions_checked: int = 0


def load_schema() -> dict[str, Any]:
    with SCHEMA_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_subjects_catalog(seed_dir: Path = SEED_DIR) -> dict[str, Any]:
    with (seed_dir / "subjects_catalog.json").open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _detect_prerequisite_cycles(prereq_map: dict[str, list[str]]) -> list[str]:
    """Return any cycle descriptions found in the prerequisite directed graph."""
    visited: set[str] = set()
    in_stack: set[str] = set()
    cycles: list[str] = []

    def dfs(node: str, path: list[str]) -> None:
        visited.add(node)
        in_stack.add(node)
        for prereq in prereq_map.get(node, []):
            if prereq not in prereq_map:
                cycles.append(f"Topic '{node}' references unknown prerequisite '{prereq}'.")
                continue
            if prereq in in_stack:
                cycles.append(f"Prerequisite cycle detected involving {' -> '.join(path + [prereq])}.")
            elif prereq not in visited:
                dfs(prereq, path + [prereq])
        in_stack.remove(node)

    for topic_id in prereq_map:
        if topic_id not in visited:
            dfs(topic_id, [topic_id])
    return cycles


def validate_all_curriculum(seed_dir: Path = SEED_DIR) -> ValidationReport:
    report = ValidationReport()
    schema = load_schema()
    validator = Draft202012Validator(schema)

    catalog = load_subjects_catalog(seed_dir)
    subjects = catalog.get("subjects", [])
    report.subjects_checked = len(subjects)

    found_subject_ids = {s["id"] for s in subjects}
    missing_subjects = REQUIRED_SUBJECT_IDS - found_subject_ids
    if missing_subjects:
        report.valid = False
        report.errors.append(f"Missing required subjects in catalog: {sorted(missing_subjects)}")

    all_topic_ids: set[str] = set()
    all_question_ids: set[str] = set()
    prereq_map: dict[str, list[str]] = {}

    for subj in subjects:
        if not subj.get("name_en") or not subj.get("name_ur"):
            report.valid = False
            report.errors.append(f"Subject '{subj.get('id')}' is missing bilingual title.")

        seed_file = subj.get("seed_file")
        if subj.get("content_readiness") == "populated":
            if not seed_file:
                report.valid = False
                report.errors.append(f"Populated subject '{subj['id']}' has no seed_file.")
                continue
            seed_path = seed_dir / seed_file
            if not seed_path.exists():
                report.valid = False
                report.errors.append(f"Seed file missing for '{subj['id']}': {seed_path}")
                continue

            with seed_path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)

            for err in validator.iter_errors(data):
                report.valid = False
                report.errors.append(f"{seed_file}: {err.message} at {list(err.path)}")

            if data.get("subject_id") != subj["id"]:
                report.valid = False
                report.errors.append(f"{seed_file}: subject_id mismatch ({data.get('subject_id')} != {subj['id']})")

            for chapter in data.get("chapters", []):
                for topic in chapter.get("topics", []):
                    tid = topic["id"]
                    report.topics_checked += 1
                    if tid in all_topic_ids:
                        report.valid = False
                        report.errors.append(f"Duplicate topic id: {tid}")
                    all_topic_ids.add(tid)
                    prereq_map[tid] = list(topic.get("prerequisites", []))

                    for q in topic.get("questions", []):
                        qid = q["id"]
                        report.questions_checked += 1
                        if qid in all_question_ids:
                            report.valid = False
                            report.errors.append(f"Duplicate question id: {qid}")
                        all_question_ids.add(qid)

                        qtype = q["question_type"]
                        if qtype in ("mcq", "true_false"):
                            opts = q.get("options", [])
                            keys = {o["key"] for o in opts}
                            if not opts:
                                report.valid = False
                                report.errors.append(f"Objective question '{qid}' has no options.")
                            if q.get("correct_answer") not in keys:
                                report.valid = False
                                report.errors.append(
                                    f"Objective question '{qid}' correct_answer '{q.get('correct_answer')}' not in options {sorted(keys)}."
                                )
                        elif qtype == "short_answer":
                            if not q.get("rubric"):
                                report.warnings.append(f"Short-answer question '{qid}' has no rubric defined.")

    cycle_errors = _detect_prerequisite_cycles(prereq_map)
    if cycle_errors:
        report.valid = False
        report.errors.extend(cycle_errors)

    return report


if __name__ == "__main__":
    result = validate_all_curriculum()
    print(
        f"Curriculum validation: valid={result.valid} | "
        f"subjects={result.subjects_checked} | topics={result.topics_checked} | "
        f"questions={result.questions_checked}"
    )
    for err in result.errors:
        print(f"  ERROR: {err}")
    for warn in result.warnings:
        print(f"  WARN: {warn}")
    raise SystemExit(0 if result.valid else 1)
