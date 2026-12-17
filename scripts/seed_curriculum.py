"""CLI script to validate and seed bilingual JSON curriculum into Supabase PostgreSQL.

Usage:
    SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... python3 scripts/seed_curriculum.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from curriculum.validator import SEED_DIR, load_subjects_catalog, validate_all_curriculum

load_dotenv(ROOT / ".env", override=False)


def main() -> int:
    report = validate_all_curriculum()
    if not report.valid:
        print("Curriculum validation FAILED. Aborting seed:")
        for err in report.errors:
            print(f"  - {err}")
        return 1

    print(
        f"Validation passed: {report.subjects_checked} subjects, "
        f"{report.topics_checked} topics, {report.questions_checked} questions."
    )

    url = os.getenv("SUPABASE_URL", "")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not service_key:
        print("SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY not set. Skipping remote Supabase upsert (dry-run complete).")
        return 0

    from supabase import create_client

    client = create_client(url, service_key)
    catalog = load_subjects_catalog(SEED_DIR)

    for lvl in catalog.get("education_levels", []):
        client.table("education_levels").upsert(lvl).execute()

    for subj in catalog.get("subjects", []):
        row = {
            "id": subj["id"],
            "code": subj["code"],
            "name_en": subj["name_en"],
            "name_ur": subj["name_ur"],
            "description_en": subj.get("description_en", ""),
            "description_ur": subj.get("description_ur", ""),
            "icon": subj.get("icon", "📘"),
            "content_readiness": subj.get("content_readiness", "structure_only"),
            "status": subj.get("status", "published"),
            "sort_order": subj.get("sort_order", 0),
        }
        client.table("subjects").upsert(row).execute()

        seed_file = subj.get("seed_file")
        if not seed_file or not (SEED_DIR / seed_file).exists():
            continue

        # Seed subject-level diagnostic assessment master row
        client.table("assessments").upsert(
            {
                "id": f"diagnostic_{subj['id']}",
                "subject_id": subj["id"],
                "topic_id": None,
                "assessment_type": "diagnostic",
                "title_en": f"{subj['name_en']} Diagnostic Assessment",
                "title_ur": f"{subj['name_ur']} تشخیصی جائزہ",
                "curriculum_version": 1,
                "status": "published",
            }
        ).execute()

        with (SEED_DIR / seed_file).open("r", encoding="utf-8") as fh:
            data = json.load(fh)

        for ch in data.get("chapters", []):
            client.table("chapters").upsert(
                {
                    "id": ch["id"],
                    "subject_id": subj["id"],
                    "education_level_id": ch["education_level_id"],
                    "title_en": ch["title_en"],
                    "title_ur": ch["title_ur"],
                    "description_en": ch.get("description_en", ""),
                    "description_ur": ch.get("description_ur", ""),
                    "sort_order": ch.get("sort_order", 1),
                    "status": ch.get("status", "published"),
                }
            ).execute()

            for idx, topic in enumerate(ch.get("topics", []), start=1):
                client.table("topics").upsert(
                    {
                        "id": topic["id"],
                        "chapter_id": ch["id"],
                        "subject_id": subj["id"],
                        "education_level_id": ch["education_level_id"],
                        "title_en": topic["title_en"],
                        "title_ur": topic["title_ur"],
                        "difficulty": topic["difficulty"],
                        "estimated_minutes": topic["estimated_minutes"],
                        "curriculum_version": topic.get("curriculum_version", 1),
                        "status": topic.get("status", "published"),
                        "sort_order": idx,
                    }
                ).execute()

                client.table("learning_materials").upsert(
                    {
                        "topic_id": topic["id"],
                        "curriculum_version": topic.get("curriculum_version", 1),
                        "explanation_en": topic["explanation_en"],
                        "explanation_ur": topic["explanation_ur"],
                        "examples_json": topic.get("examples", []),
                        "status": topic.get("status", "published"),
                    }
                ).execute()

                assessment_id = f"quiz_{topic['id']}"
                client.table("assessments").upsert(
                    {
                        "id": assessment_id,
                        "subject_id": subj["id"],
                        "topic_id": topic["id"],
                        "assessment_type": "quiz",
                        "title_en": f"{topic['title_en']} Quiz",
                        "title_ur": f"{topic['title_ur']} کوئز",
                        "curriculum_version": topic.get("curriculum_version", 1),
                        "status": topic.get("status", "published"),
                    }
                ).execute()

                for q_idx, q in enumerate(topic.get("questions", []), start=1):
                    client.table("assessment_questions").upsert(
                        {
                            "id": q["id"],
                            "assessment_id": assessment_id,
                            "topic_id": topic["id"],
                            "question_type": q["question_type"],
                            "difficulty": q["difficulty"],
                            "prompt_en": q["prompt_en"],
                            "prompt_ur": q["prompt_ur"],
                            "options_json": q.get("options", []),
                            "correct_answer": q.get("correct_answer"),
                            "explanation_en": q.get("explanation_en", ""),
                            "explanation_ur": q.get("explanation_ur", ""),
                            "rubric_json": q.get("rubric", {}),
                            "points": q.get("points", 1.0),
                            "sort_order": q_idx,
                        }
                    ).execute()

        # Second pass: prerequisites
        for ch in data.get("chapters", []):
            for topic in ch.get("topics", []):
                for prereq in topic.get("prerequisites", []):
                    client.table("topic_prerequisites").upsert(
                        {"topic_id": topic["id"], "prerequisite_topic_id": prereq}
                    ).execute()

    # Seed age-adaptive diagnostic bank questions
    bank_path = SEED_DIR / "diagnostic_bank.json"
    if bank_path.exists():
        with bank_path.open("r", encoding="utf-8") as fh:
            bank_qs = json.load(fh).get("questions", [])
        for idx, q in enumerate(bank_qs, start=1):
            client.table("assessment_questions").upsert(
                {
                    "id": q["id"],
                    "assessment_id": f"diagnostic_{q['subject_id']}",
                    "topic_id": q["topic_id"],
                    "question_type": q["question_type"],
                    "difficulty": q["difficulty"],
                    "prompt_en": q["prompt_en"],
                    "prompt_ur": q["prompt_ur"],
                    "options_json": q.get("options", []),
                    "correct_answer": q.get("correct_answer"),
                    "explanation_en": q.get("explanation_en", ""),
                    "explanation_ur": q.get("explanation_ur", ""),
                    "rubric_json": {},
                    "points": q.get("points", 1.0),
                    "sort_order": idx,
                }
            ).execute()

    print("Supabase curriculum seed completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
