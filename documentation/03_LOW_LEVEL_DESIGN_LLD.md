---
doc_id: AI_TUTOR_DOC_03
title: AI Tutor — Low-Level Design Document (LLD)
category: lld
audience: developers, architects, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [lld, database-schema, erd, modules, classes, faiss, state-machines, rpcs, python, v2]
---

# AI Tutor — Low-Level Design Document (LLD) (v2.0.0)

## 1. Entrypoint & Configuration (`app.py`, `config.py`)

### 1.1 `config.py`
- **`AppSettings`:** Loads `storage_mode`, `supabase_url`, `supabase_anon_key`, `local_sqlite_path`, `ai_provider_priority`, `groq_api_key`, `groq_model` (`openai/gpt-oss-20b`), `gemini_api_key`, `gemini_model` (`gemini-3.5-flash-lite`, auto-upgrading deprecated `gemini-2.5-flash`/`gemini-2.0-flash`), rate limits, timeouts, and permanent `ai_allow_paid_fallback: bool = False`.
- **`redact_secrets(text, secrets)`:** Replaces any raw secret substring with `[REDACTED]` before UI display or audit logging.

### 1.2 `app.py`
- **`_build_services()`:** Wires `settings`, `repo`, `curriculum`, `rag`, `provider_manager` (synced with DB `ai_provider_config`), `ai_orchestrator`, `plan_service`, `mastery_service`, `progress_service`, and `mentor_service`.
- **Routes (`12` views):** `welcome`, `reset_password`, `onboarding`, `dashboard`, `subjects`, `diagnostic`, `assessments`, `surprise_test`, `tutor`, `help_tutor`, `progress_map`, `mentor`, `admin`.
- **`_render_top_timer_and_surprise_banner(ctx)`:** Login-gated accumulated daily timer (`learning_sessions`), 90% green/white & 100% light-red blinking thresholds, and 3-stage AI Surprise Test escalation (80% prompt → 3-miss warning → 4th-miss mandatory launch).

## 2. Complete Services Inventory (`services/` — 17 Modules)

| Module | Primary Symbols | Responsibility |
|--------|-----------------|----------------|
| `curriculum_service.py` | `CurriculumService` | Loads 11 JSON subject packs (220 topics, 422 questions), merges admin overrides, provides age-adaptive diagnostics, and triggers `SimulationGeneratorProcess` on `admin_update_topic`. |
| `doc_rag_service.py` | `chunk_markdown_file`, `DocumentationFAISSIndex`, `TutorHelpChatbotService` | Chunks `documentation/*.md` with YAML metadata, builds 128-dim L2-normalized pure-NumPy TF-IDF + Truncated SVD embeddings, indexes in `faiss.IndexFlatIP` (with NumPy fallback), and answers user/admin app questions grounded in `<DOCUMENTATION_CONTEXT>`. |
| `plan_service.py` | `LearningPlanService` | Multi-subject plan generation, approval locking, stop-date archiving on diagnostic retake/regeneration, and separate Admin rate-limit enforcement. |
| `scoring_service.py` | `ScoringService`, `AdvisoryFeedbackSchema` | Deterministic `mcq`/`true_false`/`fill_blank` grading + Pydantic-validated advisory subjective AI feedback. |
| `mastery_service.py` | `MasteryService` | Evidence-backed mastery status computation (`not_started`, `current`, `developing`, `needs_revision`, `mastered`). |
| `progress_service.py` | `ProgressService` | Aggregates subject completion, streaks, and recent activity KPIs. |
| `rag_service.py` | `CurriculumRAGService` | Zero-cost bilingual (`en` + Urdu `\u0600-\u06FF`) keyword retrieval strictly over published curriculum; wraps snippets in `<CURRICULUM_CONTEXT>`. |
| `ai_orchestrator.py` | `AIOrchestrator` | `ask_tutor(..., allow_out_of_context, open_context)` and `evaluate_subjective_answer(...)`. Enforces `[OUT_OF_CONTEXT]` guardrail for specific lessons and direct answering when `open_context=True`. |
| `voice_service.py` | `transcribe_audio`, `synthesize_speech`, `clean_text_for_tts` | Groq Whisper STT (`whisper-large-v3-turbo`) → Gemini audio fallback; free `gTTS` English & Urdu MP3 synthesis. |
| `surprise_test_service.py` | `SurpriseTestService` | Today-prioritized 5-question Surprise Tests (`auto`, `quiz`, `written`, `reading`), consecutive miss counter, grading & trend history. |
| `quiz_generator_service.py` | `QuizGeneratorService` | Deduplicated nightly/manual quiz & practice generation honoring `subject_generation_policies`. |
| `simulation_generator.py` | `SimulationGeneratorProcess` | Whole-word regex archetype resolver using **`(subject, chapter, topic)`**; auto-generates & caches blueprints in `curriculum/seed/simulations_registry.json`. |
| `simulation_service.py` | `build_simulation_spec`, `attach_tts_audio_to_spec`, `build_simulation_html` | 6-scene bilingual HTML5 Canvas 2D/2.5D/3D simulations across 5 distinct styles & 23+ illustrated models with step-synchronized glowing flow arrows, cached gTTS audio, Fullscreen, WebM export, and offline HTML download. |
| `math_solver_service.py` | `solve_math_question`, `extract_math_question_from_media` | Pure-Python deterministic solver + independent plug-back verifier (linear, quadratic, graphs, percentages, geometry, fractions, trig, safe AST BODMAS) + Gemini Vision (404 auto-upgrade) / Groq Vision fallback extractor. |
| `mentor_service.py` | `MentorService` | Evidence-grounded personalized coaching. |
| `authorization_service.py` | `require_admin`, `require_owner` | Application-level RBAC & tenant ownership checks. |
| `i18n.py` | `t`, `pick_lang`, `subject_content_lang`, `is_rtl_subject` | EN/UR translations and `URDU_SCRIPT_SUBJECTS = {"urdu", "pakistan_studies", "islamiat"}`. |

## 3. UI Components (`components/` — 4 Modules)
- `charts.py`: 4-row × 5-topic chapter-grouped Plotly Knowledge Map & Surprise Test improvement chart.
- `interactive_graph_demo.py`: `get_graphical_demo_type` + `render_interactive_graphical_demo` (11 quantitative/scientific Plotly slider demos above Simulation Studio).
- `simulation_studio.py`: `render_simulation_studio(topic, subject, chapter, ui_lang)` (745px iframe, live control reactivity, Saved Simulations pills, cached gTTS audio, offline HTML download).
- `math_solver_widget.py`: `render_math_solver_frame(settings, lang)` (anchor smooth-scroll, 3 input modes, 12-symbol keypad, 8 quick examples, 9 Plotly interactive simulations).

## 4. Database Schema & RPCs (39 Tables + 7 SQL Functions)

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

- **Migrations:** `001_initial_schema.sql` (36 tables + `handle_new_user`, `prevent_role_self_escalation`), `002_rls_policies.sql` (RLS + `is_admin`, `get_admin_aggregate_analytics`), `003_admin_controls_and_nightly_jobs.sql` (`user_ai_quotas`, `subject_generation_policies`, `generated_quiz_batches` + `get_admin_users_overview`, `get_admin_recent_activities`, `log_auth_event`), `004_seed_curriculum.sql` (idempotent seed for 11 subjects, 44 chapters, 220 topics, 422 questions).

## 5. Key State Machines
1. **Learning Plan:** `draft` → `approved` (Approve locked) → `superseded` (stop-dated on diagnostic retake or plan regeneration).
2. **Surprise Test Escalation:** `ratio >= 0.80` (Stage 1 prompt: "20% left" vs. "completed") → `missed_count == 3` (Stage 2 persistent warning) → `missed_count >= 4` (Stage 3 mandatory auto-launch until submitted).
3. **Quiz Approval Batch:** `in_review` → `published` (Admin Approve & Publish) or `rejected` (Admin Reject); bypasses review only when `subject_generation_policies.require_admin_approval = FALSE`.
4. **FAISS Doc RAG Index:** `build()` → `faiss.IndexFlatIP` (`index_backend="faiss"`) or automatic `numpy_fallback` → `search(query, top_k=4)` → Free-tier AI grounded reply or offline direct chunk synthesis.
