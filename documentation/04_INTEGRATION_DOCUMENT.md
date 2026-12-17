---
doc_id: AI_TUTOR_DOC_04
title: AI Tutor — Integration Document
category: integration
audience: developers, devops, architects, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [integration, supabase, groq, gemini, gtts, github-actions, streamlit-cloud, api]
---

# AI Tutor — System Integration Document

## 1. Integration Overview
AI Tutor integrates with five external platforms/services—all strictly on **free tiers** with zero paid fallback:

| External System | Purpose | Protocol / SDK | Auth Method | Fallback Behavior |
|-----------------|---------|----------------|-------------|-------------------|
| **Supabase Auth & PostgreSQL** | User auth, PKCE password reset, persistent storage, RLS, RPCs | `supabase` Python SDK (HTTPS/PostgREST) | `SUPABASE_URL` + `SUPABASE_ANON_KEY` + per-user JWT | `LocalSQLiteRepository` when unconfigured |
| **Groq API (Free Tier)** | Primary LLM (`openai/gpt-oss-20b`), Whisper STT, Llama-4 Vision fallback | `openai.OpenAI` (`base_url="https://api.groq.com/openai/v1"`) + `httpx` | `GROQ_API_KEY` (Bearer) | Falls back to Gemini free tier → deterministic curriculum fallback |
| **Google Gemini API (Free Tier)** | Secondary LLM (`gemini-3.5-flash-lite`), Audio STT fallback, Vision OCR (PDF/Image) | REST (`httpx`) to `generativelanguage.googleapis.com/v1beta` | `GEMINI_API_KEY` (`x-goog-api-key`) | Falls back to Groq Vision (images) or deterministic fallback |
| **gTTS (Google Translate TTS)** | Free English & Urdu MP3 voice synthesis for AI Tutor & Simulation Studio | `gtts` Python library | None (public free endpoint) | Browser Web Speech API (`window.speechSynthesis`) |
| **GitHub Actions** | Automated nightly `00:00 UTC` quiz & practice generator | `.github/workflows/nightly_quiz_generator.yml` | Repository Secrets (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`) | Manual trigger from Admin Panel |

## 2. Supabase Integration (`database/supabase_client.py`, `database/supabase_repository.py`)

### 2.1 Configuration & Secrets
Required keys in `.streamlit/secrets.toml` or environment variables:
- `AI_TUTOR_STORAGE_MODE = "supabase"`
- `SUPABASE_URL = "https://<project-ref>.supabase.co"`
- `SUPABASE_ANON_KEY = "<anon-public-key>"`
- *(CI / Admin scripts only — never exposed in student UI)*: `SUPABASE_SERVICE_ROLE_KEY`

### 2.2 Authentication & Password Reset (PKCE)
- **Sign Up / Log In:** Uses `client.auth.sign_up(...)` and `client.auth.sign_in_with_password(...)`.
- **Password Reset Redirect:** Supabase Dashboard → **Authentication → URL Configuration** must have:
  - **Site URL:** `https://ai-tutor2.streamlit.app`
  - **Redirect URLs:** `https://ai-tutor2.streamlit.app/*`
- When the user clicks the email link (`?code=...` or `?token_hash=...`), `app.py` routes to `render_reset_password_page(...)`, exchanges the token via `complete_password_reset(...)`, and logs auth outcomes via `log_auth_event(...)` RPC.

### 2.3 Database Migrations Order
Run in Supabase SQL Editor in exact numeric order:
1. `database/migrations/001_initial_schema.sql`
2. `database/migrations/002_rls_policies.sql`
3. `database/migrations/003_admin_controls_and_nightly_jobs.sql`
4. `database/migrations/004_seed_curriculum.sql` (idempotent seed for 11 subjects, 44 chapters, 220 topics, 422 questions, and diagnostic/quiz/surprise assessments)

## 3. Groq API Integration (`ai_providers/groq_adapter.py`, `services/voice_service.py`, `services/math_solver_service.py`)

### 3.1 Text Generation (OpenAI SDK Responses API)
- Endpoint: `https://api.groq.com/openai/v1` via `openai.OpenAI(api_key=..., base_url=...)`.
- Method: `client.responses.create(model="openai/gpt-oss-20b", instructions=system_prompt, input=user_prompt, max_output_tokens=max(256, request.max_tokens))`.
- **Important Model Note:** `openai/gpt-oss-20b` is a reasoning model; enforcing `max_output_tokens >= 256` ensures reasoning tokens do not starve `output_text`.

### 3.2 Speech-to-Text (Whisper)
- Endpoint: `https://api.groq.com/openai/v1/audio/transcriptions`
- Model: `whisper-large-v3-turbo` supporting English (`en`), Urdu (`ur`), and auto-detect (`auto`).

### 3.3 Vision Fallback (Math Solver Uploads)
- Endpoint: `https://api.groq.com/openai/v1/chat/completions`
- Model: `meta-llama/llama-4-scout-17b-16e-instruct` (base64 data URI for `image/png`, `image/jpeg`, `image/webp`).

## 4. Google Gemini API Integration (`ai_providers/gemini_adapter.py`, `services/math_solver_service.py`)
- Endpoint: `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`
- Header: `x-goog-api-key: <GEMINI_API_KEY>`
- **Default Model:** `gemini-3.5-flash-lite`.
- **Automatic Deprecation Upgrade:** Both `config.py` and `math_solver_service.py` automatically map deprecated `gemini-2.5-flash` / `gemini-2.0-flash` to `gemini-3.5-flash-lite`, and `extract_math_question_from_media` retries `gemini-3.5-flash-lite` → `gemini-2.5-flash-lite` → `gemini-2.0-flash-lite` on HTTP 404 before falling back to Groq Vision.

## 5. Free TTS Integration (`services/voice_service.py`, `services/simulation_service.py`)
- `synthesize_speech(text, language)` strips Markdown/LaTeX noise via `clean_text_for_tts` and generates MP3 bytes with `gTTS(text=cleaned, lang="ur" if language == "ur" else "en")`.
- In **Educational Simulation Studio**, `attach_tts_audio_to_spec` caches base64 MP3 audio in `st.session_state["sim_tts_cache"]` per `(language, sha1(narration))` and embeds it directly into the HTML5 player (so offline downloaded HTML files also have working voice narration).

## 6. Nightly GitHub Actions Integration (`.github/workflows/nightly_quiz_generator.yml`)
- Trigger: `cron: '0 0 * * *'` (00:00 UTC daily) + `workflow_dispatch` (manual run).
- Executes `python scripts/nightly_quiz_generator.py --respect-schedule`, which checks `system_config.nightly_quiz_job_mode` (`automatic` vs `manual`), generates deduplicated daily quiz & practice questions per subject, and either publishes or queues them for Admin approval based on `subject_generation_policies`.
