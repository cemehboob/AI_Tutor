---
doc_id: AI_TUTOR_DOC_02
title: AI Tutor — High-Level Architecture Document (HLD)
category: hld
audience: architects, developers, devops, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [architecture, hld, system-design, streamlit, supabase, rag, rls, zero-cost]
---

# AI Tutor — High-Level Architecture Document (HLD)

## 1. Architectural Overview
**AI Tutor** follows a clean, layered **Modular Monolith** architecture written in Python 3.12+ and served via **Streamlit**. It cleanly decouples presentation (`pages/`, `components/`, `styles/`), domain logic (`services/`), AI provider adapters (`ai_providers/`), curriculum assets (`curriculum/`), and data persistence (`database/`).

## 2. System Context Diagram

```mermaid
flowchart LR
    Student["Student / Guest Browser\n(EN / Urdu RTL, Voice, Canvas)"] --> App["Streamlit Web App\n(app.py + pages/ + components/)"]
    Admin["Admin Browser"] --> App
    App --> Services["Domain Services Layer\n(services/)"]
    Services --> Curriculum["Local Curriculum & Sim Registry\n(curriculum/seed/*.json)"]
    Services --> Repo["Repository Abstraction\n(get_repository)"]
    Repo -->|"Production (default)"| Supa["Supabase\n(Auth + PostgreSQL + RLS)"]
    Repo -->|"Local / Offline Tests"| SQLite["Local SQLite\n(ai_tutor_local.db)"]
    Services --> AIMgr["AIProviderManager\n(Free-Only Policy)"]
    AIMgr -->|"Priority 1"| Groq["Groq Free Tier\n(Responses API + Whisper + Vision)"]
    AIMgr -->|"Priority 2"| Gemini["Google Gemini Free Tier\n(gemini-3.5-flash-lite)"]
    Services --> GTTS["gTTS\n(Free EN & UR MP3 TTS)"]
    GHA["GitHub Actions\n(00:00 UTC Nightly Cron)"] --> Nightly["scripts/nightly_quiz_generator.py"]
    Nightly --> Supa
    Nightly --> AIMgr
```

## 3. Architectural Layers

### 3.1 Presentation Layer (`app.py`, `pages/`, `components/`, `styles/`)
- **`app.py`:** Application entrypoint, session initialization, Supabase PKCE password-reset callback routing, custom CSS theme/font injection, compact sidebar navigation, login-gated accumulated daily study timer, and 3-stage AI Surprise Test banner/escalation controller.
- **`pages/` (11 views):** `welcome_auth.py`, `dashboard.py`, `onboarding.py`, `diagnostic_and_plan.py`, `subjects_lessons.py`, `assessments_page.py`, `surprise_test_page.py`, `tutor_page.py`, `progress_and_map.py`, `mentor_page.py`, `admin_panel.py`.
- **`components/` (4 reusable widgets):** `charts.py` (Plotly Knowledge Map & analytics), `interactive_graph_demo.py` (live topic-applicable Plotly sliders), `simulation_studio.py` (HTML5 Canvas simulation player wrapper), `math_solver_widget.py` (Math Question Solver & Interactive Simulation).
- **`styles/`:** `main.css` (4 soft palettes, 3-level font scaling scoped to `section[data-testid="stMain"]`, compact sidebar) and `rtl.css` (Urdu right-to-left typography).

### 3.2 Domain Services Layer (`services/`)
Encapsulates all business rules independently of Streamlit UI:
- **Pedagogy & Assessment:** `curriculum_service.py`, `plan_service.py`, `scoring_service.py`, `mastery_service.py`, `progress_service.py`, `surprise_test_service.py`, `quiz_generator_service.py`.
- **AI & RAG:** `ai_orchestrator.py`, `rag_service.py`, `mentor_service.py`, `voice_service.py`.
- **Interactive STEM & Simulations:** `simulation_generator.py`, `simulation_service.py`, `math_solver_service.py`.
- **Cross-Cutting:** `authorization_service.py`, `i18n.py`.

### 3.3 AI Provider & Zero-Cost Governance Layer (`ai_providers/`)
- `AIProviderManager` (`provider_manager.py`) enforces `QuotaPolicy(allow_paid_fallback=False)`—raising `ValueError` if paid fallback is ever enabled.
- Routes requests across free-tier adapters (`groq_adapter.py`, `gemini_adapter.py`) by admin-configurable priority order, tracks per-user daily/per-minute quotas, logs usage events to `ai_usage_ledger`, and degrades gracefully to deterministic curriculum fallback on timeout, HTTP 429, or quota exhaustion.

### 3.4 Data Persistence Layer (`database/`)
- **Dual-Storage Repository Pattern:** `get_repository(settings)` selects `SupabaseRepository` when `SUPABASE_URL` and `SUPABASE_ANON_KEY` are configured (production), or `LocalSQLiteRepository` for local offline runs and pytest suites.
- **Per-User JWT RLS Enforcement:** `SupabaseRepository` authenticates each learner via Supabase Auth and binds their session JWT to PostgREST queries so PostgreSQL Row-Level Security policies enforce strict tenant isolation at the database engine level.

## 4. Key Data Flows

### 4.1 Bounded AI Tutor RAG Flow
1. Learner selects **Subject → Topic** (or `Subject/topic not clear`) and submits a text or voice question.
2. If voice, `voice_service.transcribe_audio` calls Groq Whisper STT (fallback: Gemini audio).
3. `CurriculumRAGService.retrieve` performs zero-cost keyword + metadata retrieval strictly over **published** curriculum topics (never drafts or other learners' records) and wraps snippets inside `<CURRICULUM_CONTEXT>...</CURRICULUM_CONTEXT>`.
4. `AIOrchestrator.ask_tutor` builds a prompt-injection-resistant prompt. If a specific lesson is selected and the question is unrelated, the model returns `[OUT_OF_CONTEXT]`, triggering a learner confirmation flow before answering with an announcement. If `Subject/topic not clear` is selected (`open_context=True`), the model answers directly.
5. Replies are optionally voiced via free `gTTS` (`synthesize_speech`) and persisted to `ai_conversations` + `ai_messages`.

### 4.2 Automatic Simulation Generation Flow
1. Whenever a learner opens a lesson or an Admin adds/edits a topic, `SimulationGeneratorProcess.ensure_topic_simulation(subject, chapter, topic)` computes a fingerprint from `(subject_id, chapter_id, topic_id, title, version)`.
2. Whole-word domain resolution selects the exact visual archetype (from 23+ illustrated models) and caches the blueprint in `curriculum/seed/simulations_registry.json`.
3. `build_simulation_spec` builds 6 bilingual scenes, `attach_tts_audio_to_spec` embeds cached free gTTS MP3 audio, and `build_simulation_html` produces a self-contained HTML5 Canvas simulation supporting 2D/2.5D/3D, 5 styles, step-synchronized glowing arrows, Fullscreen, WebM export, and offline HTML download.

## 5. Deployment Topology
- **Web App Hosting:** Streamlit Community Cloud (`https://ai-tutor2.streamlit.app`), auto-deployed from GitHub `https://github.com/cemehboob/AI_Tutor.git` (`main` branch).
- **Database & Auth:** Managed Supabase (PostgreSQL 15+ with Auth & RLS).
- **Scheduled Jobs:** GitHub Actions workflow `.github/workflows/nightly_quiz_generator.yml` running daily at `00:00 UTC`.
