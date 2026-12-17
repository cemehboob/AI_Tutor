"""Nightly 00:00 UTC Quiz & Practice Test Generator CLI.

Executed automatically by `.github/workflows/nightly_quiz_generator.yml` at 00:00 UTC,
or manually by an operator. Respects the Admin's automatic/manual mode setting and
per-subject approval policies in Supabase (or local SQLite).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from config import load_settings
from database.repository import LocalSQLiteRepository
from services.curriculum_service import CurriculumService
from services.quiz_generator_service import QuizGeneratorService

load_dotenv(ROOT / ".env", override=False)


def main() -> int:
    trigger_mode = "manual" if "--manual" in sys.argv else "automatic_00h"
    url = os.getenv("SUPABASE_URL", "")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

    if url and service_key:
        from database.supabase_repository import SupabaseRepository

        settings = load_settings()
        repo = SupabaseRepository(settings=settings, access_token=service_key)
    else:
        settings = load_settings()
        repo = LocalSQLiteRepository(settings.local_sqlite_path)

    curriculum = CurriculumService(repo=repo)
    generator = QuizGeneratorService(repo=repo, curriculum_service=curriculum)
    result = generator.run_generation_job(
        actor_user_id=None,
        actor_role="admin",
        trigger_mode=trigger_mode,
    )
    print(
        f"Nightly quiz job ({trigger_mode}): ran={result['ran']} | "
        f"in_review={result['created_in_review']} | auto_published={result['created_published']} | "
        f"reason={result['reason']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
