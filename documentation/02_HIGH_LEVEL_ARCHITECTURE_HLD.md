---
doc_id: AI_TUTOR_DOC_02
title: AI Tutor — High-Level Architecture Document (HLD)
category: hld
audience: architects, developers, devops, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [architecture, hld, system-design, streamlit, supabase, faiss, rag, rls, zero-cost, v2]
---

# AI Tutor — High-Level Architecture Document (HLD) (v2.0.0)

## 1. Architectural Style
**AI Tutor** is a layered **Modular Monolith** built in Python 3.12+ and served via **Streamlit**. Presentation (`app.py`, `pages/`, `components/`, `styles/`), domain services (`services/`), AI adapters (`ai_providers/`), curriculum/documentation assets (`curriculum/`, `documentation/`), and persistence (`database/`) are strictly decoupled so all business logic and RAG pipelines can be tested offline without Streamlit or network dependencies.

## 2. System Context Diagram (v2.0.0)

```mermaid
flowchart LR
    User["Student / Guest / Admin Browser\n(EN / Urdu RTL, Voice, HTML5 Canvas)"] --> App["Streamlit Web App\n(app.py + 12 pages + 4 components)"]
    App --> Services["17 Domain Services\n(services/)"]
    Services --> Curr["Curriculum & Sim Registry\n(curriculum/seed/*.json)"]
    Services --> FAISS["FAISS Vector Index (IndexFlatIP)\nover documentation/*.md\n(Tutor App Help Chatbot)"]
    Services --> Repo["Repository Abstraction\n(get_repository)"]
    Repo -->|"Production"| Supa["Supabase\n(Auth + PostgreSQL + RLS + 7 RPCs)"]
    Repo -->|"Local / Tests"| SQLite["Local SQLite\n(ai_tutor_local.db)"]
    Services --> AIMgr["AIProviderManager\n(allow_paid_fallback = False)"]
    AIMgr -->|"Priority 1"| Groq["Groq Free Tier\n(Responses API + Whisper + Llama-4 Vision)"]
    AIMgr -->|"Priority 2"| Gemini["Google Gemini Free Tier\n(gemini-3.5-flash-lite Text/Audio/Vision)"]
    Services --> GTTS["gTTS\n(Free EN & UR MP3 TTS)"]
    GHA["GitHub Actions\n(00:00 UTC Daily Cron)"] --> Nightly["scripts/nightly_quiz_generator.py"]
    Nightly --> Supa
    Nightly --> AIMgr
```

## 3. Architectural Layers

### 3.1 Presentation Layer (`app.py`, `pages/`, `components/`, `styles/`)
- **`app.py`:** Session bootstrap, Supabase PKCE reset callback handler, dynamic soft-theme/font CSS injection, sidebar navigation (including `💬 Tutor (App Help)` for all roles), login-gated accumulated daily study timer, and 3-stage Surprise Test escalation banner.
- **`pages/` (12 pages):** `welcome_auth.py`, `dashboard.py`, `onboarding.py`, `diagnostic_and_plan.py`, `subjects_lessons.py`, `assessments_page.py`, `surprise_test_page.py`, `tutor_page.py`, `help_tutor_page.py`, `progress_and_map.py`, `mentor_page.py`, `admin_panel.py`.
- **`components/` (4 widgets):** `charts.py`, `interactive_graph_demo.py`, `simulation_studio.py`, `math_solver_widget.py`.
- **`styles/`:** `main.css` (4 soft palettes, 3-level font scaling scoped to `section[data-testid="stMain"]`) and `rtl.css` (Urdu RTL typography).

### 3.2 Domain Services Layer (`services/` — 17 Modules)
- **Pedagogy & Assessment:** `curriculum_service.py`, `plan_service.py`, `scoring_service.py`, `mastery_service.py`, `progress_service.py`, `surprise_test_service.py`, `quiz_generator_service.py`.
- **Dual RAG & AI Orchestration:**
  - *Curriculum RAG:* `rag_service.py` + `ai_orchestrator.py` (bounded published-lesson retrieval + Out-of-Context / Open-Context handling).
  - *Documentation FAISS RAG:* `doc_rag_service.py` (`DocumentationFAISSIndex` + `TutorHelpChatbotService` powering **"Tutor"**).
  - *Mentor & Voice:* `mentor_service.py`, `voice_service.py`.
- **Interactive STEM & Simulations:** `simulation_generator.py`, `simulation_service.py`, `math_solver_service.py`.
- **Cross-Cutting:** `authorization_service.py`, `i18n.py`.

### 3.3 AI Provider & Zero-Cost Governance Layer (`ai_providers/`)
- `AIProviderManager` enforces `QuotaPolicy(allow_paid_fallback=False)` (raises `ValueError` if paid fallback is attempted).
- Priority failover across free-tier `GroqAdapter` and `GeminiAdapter`, per-user daily/minute quota enforcement (`user_ai_quotas`), telemetry logging (`ai_usage_ledger`), and deterministic fallback on error/429/timeout.

### 3.4 Data Persistence Layer (`database/`)
- `get_repository(settings)` dynamically binds `SupabaseRepository` (per-user JWT RLS in production) or `LocalSQLiteRepository` (local/offline/pytest).

## 4. Key Runtime Data Flows

### 4.1 "Tutor" FAISS Documentation RAG Flow
1. On first visit to `💬 Tutor (App Help)`, `@st.cache_resource` builds `DocumentationFAISSIndex` from `documentation/*.md` (~50 ms): parses YAML frontmatter, splits by H2/H3 headings, builds TF-IDF + pure-NumPy Truncated SVD (128-dim L2-normalized `float32`) embeddings, and loads them into `faiss.IndexFlatIP`.
2. User queries are projected into the same 128-dim space and searched via FAISS inner product (`top_k=4`).
3. Retrieved chunks are wrapped inside `<DOCUMENTATION_CONTEXT>` and answered by free-tier Groq/Gemini (or direct FAISS chunk synthesis offline), with expandable source citations and cosine similarity scores.

### 4.2 Automatic Simulation Generation Flow (`Subject + Chapter + Topic`)
1. `SimulationGeneratorProcess.ensure_topic_simulation(subject, chapter, topic)` resolves the visual archetype using whole-word regex matching across all 3 parameters and caches blueprints in `curriculum/seed/simulations_registry.json`.
2. `build_simulation_spec` + `attach_tts_audio_to_spec` (cached gTTS MP3) + `build_simulation_html` emit a self-contained HTML5 Canvas 2D/2.5D/3D simulation with step-synchronized glowing flow arrows, Fullscreen, WebM export, and offline HTML download.

## 5. Deployment Topology
- **Frontend/App:** Streamlit Community Cloud (`https://ai-tutor2.streamlit.app`), Python 3.12, auto-deployed from `https://github.com/cemehboob/AI_Tutor.git` (`main`).
- **Database & Auth:** Supabase PostgreSQL 15+ with Auth & RLS.
- **Scheduled Automation:** GitHub Actions `.github/workflows/nightly_quiz_generator.yml` (`00:00 UTC` daily).
