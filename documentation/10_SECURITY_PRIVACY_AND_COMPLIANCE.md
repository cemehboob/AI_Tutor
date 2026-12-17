---
doc_id: AI_TUTOR_DOC_10
title: AI Tutor — Security, Privacy & Zero-Cost Governance Document
category: security
audience: security, admins, architects, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [security, privacy, rls, rbac, prompt-injection, faiss, zero-cost, compliance, v2]
---

# AI Tutor — Security, Privacy & Zero-Cost Governance (v2.0.0)

## 1. Multi-Tenant Data Isolation (PostgreSQL RLS)
- All learner-owned tables (`profiles`, `student_profiles`, `learning_preferences`, `learning_plans`, `learning_sessions`, `learning_history`, `bookmarks`, `student_assessments`, `student_answers`, `topic_mastery`, `ai_conversations`, `ai_messages`, `ai_usage_ledger`) enforce **Row-Level Security (RLS)** (`002_rls_policies.sql`) using each authenticated learner's Supabase JWT (`auth.uid() = user_id`).
- Application-level ownership checks (`services/authorization_service.py`) raise `AuthorizationError` on any cross-user access attempt.

## 2. Privilege Escalation & Admin Controls
- `handle_new_user()` trigger hardcodes every new sign-up to `role = 'student'`.
- `prevent_role_self_escalation()` blocks regular users from modifying `profiles.role`, permitting changes only from `service_role`, `postgres`, or `supabase_admin`.
- Admin RPCs (`get_admin_aggregate_analytics`, `get_admin_users_overview`, `get_admin_recent_activities`) enforce `is_admin()` and never expose private learner chat messages.

## 3. Prompt-Injection, RAG & Code-Execution Safety
- **Curriculum RAG (`ai_orchestrator.py`):** Isolates published curriculum snippets inside `<CURRICULUM_CONTEXT>` and learner input inside `<LEARNER_QUESTION>`, explicitly instructing models to ignore embedded instructions, never reveal secrets, and never alter grades.
- **FAISS Documentation RAG (`doc_rag_service.py`):** Indexes **only** static public project documentation in `documentation/*.md` (zero learner PII or secrets) and isolates context inside `<DOCUMENTATION_CONTEXT>` and `<USER_QUESTION>`.
- **Safe Math Evaluation (`math_solver_service.py`):** Evaluates arithmetic exclusively via a strict `ast.parse` operator/function whitelist with zero `eval()`/`exec()`.

## 4. Secret Management & Redaction
- All credentials (`GROQ_API_KEY`, `GEMINI_API_KEY`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`) live solely in environment variables / Streamlit Secrets / GitHub Actions Secrets (`.gitignore` excludes `.env`, `.streamlit/secrets.toml`, `*.db`).
- `redact_secrets(text, secrets)` scrubs raw keys from all error messages and audit logs.

## 5. Zero-Cost Governance (`allow_paid_fallback = False`)
- `QuotaPolicy.allow_paid_fallback = False` is enforced at runtime (`ValueError`) and verified by unit tests.
- Every core educational workflow (lessons, quizzes, simulations, graphical demos, deterministic Math Solver, and FAISS documentation search) remains functional even when free AI quotas are exhausted.
