---
doc_id: AI_TUTOR_DOC_04
title: AI Tutor — Integration Document
category: integration
audience: developers, devops, architects, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [integration, supabase, groq, gemini, gtts, faiss, github-actions, streamlit-cloud, api, v2]
---

# AI Tutor — System Integration Document (v2.0.0)

## 1. Integration Matrix

| System / Library | Purpose | Protocol / SDK | Auth / Config | Fallback |
|------------------|---------|----------------|---------------|----------|
| **Supabase Auth & PostgreSQL** | Auth, PKCE password reset, persistent tables, RLS, 7 RPCs | `supabase` Python SDK (HTTPS/PostgREST) | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, per-user JWT | `LocalSQLiteRepository` |
| **Groq API (Free Tier)** | Primary LLM (`openai/gpt-oss-20b`), Whisper STT, Llama-4 Vision fallback | `openai.OpenAI` (`base_url="https://api.groq.com/openai/v1"`) + `httpx` | `GROQ_API_KEY` | Gemini free tier → deterministic fallback |
| **Google Gemini API (Free Tier)** | Secondary LLM (`gemini-3.5-flash-lite`), Audio STT fallback, Vision OCR (PDF/Image) | REST (`httpx`) to `generativelanguage.googleapis.com/v1beta` | `GEMINI_API_KEY` (`x-goog-api-key`) | Groq Vision (images) or deterministic fallback |
| **FAISS (`faiss-cpu`)** | In-process vector similarity search (`IndexFlatIP`) for **"Tutor"** documentation RAG chatbot | `faiss-cpu>=1.8.0,<2.0.0` + `numpy` | None (local in-memory, `@st.cache_resource`) | Exact NumPy cosine similarity (`numpy_fallback`) |
| **gTTS** | Free English & Urdu MP3 synthesis for AI Tutor & Educational Simulation Studio | `gtts` Python library | None | Browser `window.speechSynthesis` |
| **GitHub Actions** | Automated nightly `00:00 UTC` quiz & practice generation | `.github/workflows/nightly_quiz_generator.yml` | GitHub Repo Secrets (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`) | Manual Admin Panel trigger |

## 2. Supabase Integration (`database/supabase_client.py`, `database/supabase_repository.py`)
- **Secrets:** `AI_TUTOR_STORAGE_MODE = "supabase"`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`.
- **Auth Redirects:** Supabase Dashboard → **Authentication → URL Configuration** → Site URL `https://ai-tutor2.streamlit.app`, Redirect URLs `https://ai-tutor2.streamlit.app/*`.
- **Migrations (run in order):** `001_initial_schema.sql`, `002_rls_policies.sql`, `003_admin_controls_and_nightly_jobs.sql`, `004_seed_curriculum.sql`.

## 3. Groq API Integration
- **Responses API (`ai_providers/groq_adapter.py`):** `OpenAI(api_key=..., base_url="https://api.groq.com/openai/v1")` calling `client.responses.create(model="openai/gpt-oss-20b", ...)` with minimum `max_output_tokens = max(256, request.max_tokens)` floor so reasoning tokens never starve `output_text`.
- **Whisper STT (`services/voice_service.py`):** `POST /audio/transcriptions` with `whisper-large-v3-turbo` (`en`, `ur`, `auto`).
- **Vision Fallback (`services/math_solver_service.py`):** `POST /chat/completions` with `meta-llama/llama-4-scout-17b-16e-instruct` for uploaded math images (`image/*`).

## 4. Google Gemini API Integration
- **Text, Audio & Vision:** `POST /v1beta/models/{model}:generateContent` with `gemini-3.5-flash-lite`.
- **Deprecation Auto-Upgrade:** `config.py` and `math_solver_service.py` automatically map deprecated `gemini-2.5-flash` / `gemini-2.0-flash` to `gemini-3.5-flash-lite`, and Vision extraction retries `gemini-3.5-flash-lite` → `gemini-2.5-flash-lite` → `gemini-2.0-flash-lite` on HTTP 404 before falling back to Groq Vision.

## 5. FAISS + Streamlit Integration (`services/doc_rag_service.py`, `pages/help_tutor_page.py`)
- `faiss-cpu>=1.8.0,<2.0.0` ships as a lightweight `abi3` wheel (~5.7 MB, zero PyTorch dependency) compatible with Python 3.12 on Streamlit Community Cloud.
- `@st.cache_resource` in `pages/help_tutor_page.py` builds `DocumentationFAISSIndex` once per server boot (~50 ms) over all `documentation/*.md` files.
- Pure-NumPy TF-IDF + Truncated SVD produces 128-dim L2-normalized `float32` vectors indexed in `faiss.IndexFlatIP(dim)` for exact cosine similarity search (`top_k=4`).

## 6. Free TTS & Nightly Cron Integrations
- **gTTS:** Synthesizes EN/UR MP3 bytes; cached per `(language, sha1(narration))` in `st.session_state["sim_tts_cache"]` for simulations and embedded as base64 in downloadable offline HTML files.
- **GitHub Actions:** `.github/workflows/nightly_quiz_generator.yml` runs `scripts/nightly_quiz_generator.py --respect-schedule` daily at `00:00 UTC`.
