---
doc_id: AI_TUTOR_DOC_03
title: AI Tutor — Low-Level Design Document (LLD)
category: lld
audience: developers, architects, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [lld, database-schema, erd, modules, classes, state-machines, rpcs, python]
---

# AI Tutor — Low-Level Design Document (LLD)

## 1. Entrypoint & Configuration (`app.py`, `config.py`)

### 1.1 `config.py`
- **`AppSettings` (dataclass):** Holds `storage_mode`, `supabase_url`, `supabase_anon_key`, `local_sqlite_path`, `ai_provider_priority`, `groq_api_key`, `groq_model` (default `openai/gpt-oss-20b`), `gemini_api_key`, `gemini_model` (default `gemini-3.5-flash-lite`, auto-upgrading deprecated `gemini-2.5-flash`/`gemini-2.0-flash`), rate limits, timeout, and `ai_allow_paid_fallback: bool = False`.
- **`redact_secrets(text, secrets)`:** Masks any raw API key or secret token with `[REDACTED]` before logging or displaying error messages.

### 1.2 `app.py`
- **`_build_context()`:** Instantiates `settings`, `repo` (`get_repository`), `curriculum` (`CurriculumService`), `rag` (`CurriculumRAGService`), `provider_manager` (`AIProviderManager` synced with DB `ai_provider_config`), `ai_orchestrator` (`AIOrchestrator`), `plan_service`, `mastery_service`, `progress_service`, and `mentor_service`.
- **`_handle_password_reset_callback()`:** Detects `?code=` or `?token_hash=` query parameters from Supabase password reset links and routes immediately to the `reset_password` page.
- **`_render_top_timer_and_surprise_banner(ctx)`:**
  - Only active when `auth_session` is present (never starts before login).
  - Accumulates `prior_today_seconds` from `learning_sessions` + live client-side elapsed time.
  - Visual thresholds: `< 90%` normal; `90%–99%` green background + white text; `>= 100%` light-red background + blinking black text (`Daily Goal Reached!`).
  - Surprise Test escalation state machine:
    - **Stage 1 (`ratio >= 0.80`):** Prompt banner (`Only 20% of your daily study time is left.` for `0.80 <= ratio < 1.0`; `Your daily study session time is completed.` for `ratio >= 1.0`).
    - **Stage 2 (`missed_count == 3`):** Persistent top warning urging immediate attempt.
    - **Stage 3 (`missed_count >= 4`):** Mandatory auto-launch to `surprise_test` page until attempted.

## 2. Services Layer Module Breakdown (`services/`)

| Module | Primary Class / Functions | Responsibility |
|--------|---------------------------|----------------|
| `curriculum_service.py` | `CurriculumService` | Loads 11 JSON subject packs (220 topics), merges admin DB overrides, provides `list_subjects`, `get_chapters_for_subject`, `list_all_topics`, `get_age_adaptive_diagnostic_questions`, and `admin_update_topic` (triggers `SimulationGeneratorProcess`). |
| `plan_service.py` | `LearningPlanService` | Generates multi-subject learning plans from diagnostic scores; handles approval locking, superseding/archiving old plans with stop dates on diagnostic retake or regeneration, and enforcing separate Admin policies (`diagnostic_policy`, `plan_regeneration_policy`). |
| `scoring_service.py` | `ScoringService` | Deterministic grading for `mcq`, `true_false`, `fill_blank`; Pydantic schema validation (`AdvisoryFeedbackSchema`) for advisory subjective AI feedback. |
| `mastery_service.py` | `MasteryService` | Computes evidence-backed topic mastery (`not_started`, `current`, `developing`, `needs_revision`, `mastered`) from `mastery_evidence` + `student_assessments`. |
| `progress_service.py` | `ProgressService` | Aggregates subject completion, streak metrics, recent history, and dashboard KPIs. |
| `rag_service.py` | `CurriculumRAGService` | Zero-cost bilingual tokenizer (`\w` + Unicode Urdu `\u0600-\u06FF`) + keyword overlap retrieval over published topics; wraps snippets in `<CURRICULUM_CONTEXT>` delimiters. |
| `ai_orchestrator.py` | `AIOrchestrator` | `ask_tutor(..., allow_out_of_context, open_context)` and `evaluate_subjective_answer(...)`. Handles `[OUT_OF_CONTEXT]` detection, confirmation announcements, open-context answering (`Subject/topic not clear`), and offline curriculum fallback. |
| `voice_service.py` | `transcribe_audio`, `synthesize_speech`, `clean_text_for_tts` | STT via Groq Whisper (`whisper-large-v3-turbo`) with Gemini audio fallback; TTS via free `gTTS` (`en` / `ur`). |
| `surprise_test_service.py` | `SurpriseTestService` | Generates 5-question tailored Surprise Tests (`auto`, `quiz`, `written`, `reading`) prioritized by today's studied topics, tracks consecutive misses, and grades submissions. |
| `quiz_generator_service.py` | `QuizGeneratorService` | Nightly/manual deduplicated quiz & practice test generation per subject, respecting `subject_generation_policies` (`requires_approval` vs auto-publish). |
| `simulation_generator.py` | `SimulationGeneratorProcess` | Resolves exact visual archetype from `(subject, chapter, topic)` using whole-word regex matching; persists blueprints in `curriculum/seed/simulations_registry.json`. |
| `simulation_service.py` | `build_simulation_spec`, `attach_tts_audio_to_spec`, `build_simulation_html` | Builds 6-scene bilingual specs, embeds cached gTTS MP3 audio, and renders self-contained HTML5 Canvas 2D/2.5D/3D simulations across 5 distinct styles and 23+ illustrated topic diagrams with step-synchronized glowing flow arrows. |
| `math_solver_service.py` | `solve_math_question`, `extract_math_question_from_media` | Pure-Python deterministic solver + independent plug-back verifier (linear, quadratic, graphs, percentages, geometry, fractions, trigonometry, safe AST BODMAS arithmetic) + Gemini Vision / Groq Vision media extractor. |
| `mentor_service.py` | `MentorService` | Produces evidence-based study recommendations from real mastery and activity snapshots. |
| `authorization_service.py` | `require_admin`, `require_owner` | Defense-in-depth RBAC and ownership assertions. |
| `i18n.py` | `t`, `pick_lang`, `subject_content_lang`, `is_rtl_subject` | English/Urdu UI dictionary and `URDU_SCRIPT_SUBJECTS = {"urdu", "pakistan_studies", "islamiat"}` script routing. |

## 3. Database Schema & Entity-Relationship Design

### 3.1 Logical ERD Summary

```mermaid
erDiagram
    profiles ||--|| student_profiles : has
    profiles ||--|| learning_preferences : has
    profiles ||--o{ subject_enrollments : enrolls
    profiles ||--o{ learning_plans : owns
    learning_plans ||--o{ learning_plan_versions : versioned_by
    learning_plans ||--o{ learning_plan_activities : contains
    profiles ||--o{ learning_sessions : logs
    profiles ||--o{ learning_history : records
    profiles ||--o{ bookmarks : saves
    profiles ||--o{ student_assessments : takes
    student_assessments ||--o{ student_answers : contains
    student_assessments ||--|| assessment_results : produces
    profiles ||--o{ topic_mastery : achieves
    profiles ||--o{ mastery_evidence : accumulates
    profiles ||--o{ ai_conversations : starts
    ai_conversations ||--o{ ai_messages : contains
    profiles ||--o{ ai_usage_ledger : consumes
    profiles ||--o| user_ai_quotas : limited_by
    subjects ||--o{ chapters : contains
    chapters ||--o{ topics : contains
    subjects ||--o| subject_generation_policies : governed_by
    subjects ||--o{ generated_quiz_batches : generates
```

### 3.2 Complete Table Inventory (39 Tables across Migrations `001` & `003`)
- **Identity & Preferences:** `profiles`, `student_profiles`, `learning_preferences`, `guardian_profiles`, `guardian_relationships`, `guardian_consents`, `parent_reports`.
- **Curriculum:** `education_levels`, `subjects`, `chapters`, `topics`, `topic_prerequisites`, `learning_objectives`, `curriculum_versions`, `learning_materials`.
- **Learning & Progress:** `subject_enrollments`, `learning_plans`, `learning_plan_versions`, `learning_plan_activities`, `learning_sessions`, `learning_history`, `bookmarks`, `achievements`, `student_knowledge_profiles`, `topic_mastery`, `mastery_evidence`.
- **Assessments:** `assessments`, `assessment_questions`, `student_assessments`, `student_answers`, `assessment_results`.
- **AI & Governance:** `ai_conversations`, `ai_messages`, `mentor_interactions`, `ai_usage_ledger`, `ai_provider_config`, `user_ai_quotas`, `subject_generation_policies`, `generated_quiz_batches`, `curriculum_audit_logs`, `app_audit_logs`, `system_config`.

### 3.3 PostgreSQL Functions & RPCs
1. `handle_new_user()` — `AFTER INSERT` trigger on `auth.users` creating `profiles` (always `role='student'`), `student_profiles`, and `learning_preferences`.
2. `prevent_role_self_escalation()` — `BEFORE UPDATE` trigger on `profiles` blocking non-privileged role escalation (allows `service_role`, `postgres`, `supabase_admin`).
3. `is_admin()` — `SECURITY DEFINER` helper checking whether `auth.uid()` has `role = 'admin'`.
4. `get_admin_aggregate_analytics()` — Admin-only aggregated counts without exposing private student chat text.
5. `get_admin_users_overview()` — Admin-only user list with quotas, activity counts, and token totals.
6. `get_admin_recent_activities(max_rows)` — Admin-only recent learning activities feed.
7. `log_auth_event(...)` — `SECURITY DEFINER` RPC allowing auth/password-reset events to be recorded cleanly into `app_audit_logs`.

## 4. Key State Machines

### 4.1 Learning Plan Lifecycle
`draft` → `approved` (Approve button locked) → `superseded` (archived with `stop_date` and note when learner retakes diagnostic or regenerates plan).

### 4.2 Nightly Generated Quiz Batch Lifecycle
`pending_approval` (default if `subject_generation_policies.requires_approval = TRUE`) → `published` (Admin clicks **Approve & Publish**, inserting into live curriculum/assessments) OR `rejected` (Admin clicks **Reject**). If `requires_approval = FALSE`, batch transitions directly to `published`.

### 4.3 Out-of-Context AI Tutor Flow
1. Specific lesson selected (`open_context = False`): Question → LLM checks relevance → `[OUT_OF_CONTEXT]` → Warning banner + **Yes, please answer anyway** / **Cancel** buttons → On confirmation (`allow_out_of_context = True`) → Answer prefixed with explicit out-of-context announcement.
2. `Subject/topic not clear` selected (`open_context = True`): Question → Answered directly with no out-of-context check or announcement.
