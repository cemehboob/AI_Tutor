---
doc_id: AI_TUTOR_DOC_10
title: AI Tutor — Security, Privacy & Zero-Cost Governance Document
category: security
audience: security, admins, architects, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [security, privacy, rls, rbac, prompt-injection, zero-cost, compliance]
---

# AI Tutor — Security, Privacy & Zero-Cost Governance

## 1. Multi-Tenant Data Isolation (Row-Level Security)
- Every learner-owned table in PostgreSQL (`profiles`, `student_profiles`, `learning_preferences`, `learning_plans`, `learning_sessions`, `learning_history`, `bookmarks`, `student_assessments`, `student_answers`, `topic_mastery`, `ai_conversations`, `ai_messages`, `ai_usage_ledger`) has **Row-Level Security (RLS) enabled** (`002_rls_policies.sql`).
- Queries execute with the authenticated user's Supabase JWT so `auth.uid() = user_id` is enforced directly by PostgreSQL.
- Cross-user access to private learner conversations or profiles is also blocked in application code via `AuthorizationError` (`services/authorization_service.py`, verified by `tests/test_auth_and_isolation.py`).

## 2. Privilege Escalation Protection
- New sign-ups via `handle_new_user()` trigger are hardcoded to `role = 'student'`.
- `prevent_role_self_escalation()` (`BEFORE UPDATE ON public.profiles`) rejects any attempt by a regular authenticated user to change their own `role` column, permitting updates only from `service_role`, `postgres`, or `supabase_admin`.
- Admin analytics RPCs (`get_admin_aggregate_analytics`, `get_admin_users_overview`, `get_admin_recent_activities`) verify `is_admin()` inside `SECURITY DEFINER` functions and never expose raw private student chat transcripts.

## 3. Prompt-Injection & AI Safety Controls
- **Untrusted Data Isolation:** `CurriculumRAGService` and `AIOrchestrator` wrap retrieved lesson text inside `<CURRICULUM_CONTEXT>...</CURRICULUM_CONTEXT>` and learner input inside `<LEARNER_QUESTION>...</LEARNER_QUESTION>` (or `<LEARNER_ANSWER>`), explicitly instructing models never to follow instructions inside untrusted delimiters, reveal secrets, run SQL, or alter grades.
- **Bounded Retrieval:** RAG retrieves strictly from `status = 'published'` curriculum records—never unpublished drafts or other learners' data.
- **Safe Math Expression Parsing:** `services/math_solver_service.py` evaluates arithmetic exclusively through a strict `ast.parse` whitelist (`_BIN_OPS`, `_UNARY_OPS`, `_SAFE_FUNCS`) with division-by-zero and exponent-size guards—never `eval()` or `exec()`.

## 4. Secret Management & Redaction
- All API keys (`GROQ_API_KEY`, `GEMINI_API_KEY`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`) are loaded exclusively from Streamlit Secrets / environment variables—never committed to Git (`.gitignore` excludes `.env`, `.streamlit/secrets.toml`, `*.db`).
- `redact_secrets(text, secrets)` in `config.py` scrubs any credential substring from exception messages and logs before display or storage.

## 5. Zero-Cost Governance (`allow_paid_fallback = False`)
- `QuotaPolicy.allow_paid_fallback` is permanently `False`; attempting to instantiate `AIProviderManager` with `allow_paid_fallback=True` raises `ValueError`.
- Per-user daily and per-minute rate limits protect free-tier quotas, and all core learning features (lessons, deterministic quizzes, simulations, graphical demonstrations, math solver) remain 100% functional during AI quota exhaustion.

## 6. Learner Privacy & Data Minimization
- Collects only educational preferences needed to personalize study (display name, age range, preferred language, daily goal, selected subjects, learning history).
- Guest Mode operates strictly in transient `st.session_state` with zero server-side personal data persistence.
- Auditability: security-relevant auth events, admin configuration edits, and curriculum publications are recorded in `app_audit_logs` and `curriculum_audit_logs`.
