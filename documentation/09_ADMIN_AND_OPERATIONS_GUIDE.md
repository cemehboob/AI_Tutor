---
doc_id: AI_TUTOR_DOC_09
title: AI Tutor — Administrator & Operations Guide
category: admin_ops
audience: admins, devops, sre, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [admin, operations, deployment, streamlit-cloud, supabase, nightly-job, troubleshooting]
---

# AI Tutor — Administrator & Operations Guide

## 1. Provisioning an Administrator Account
By security policy, **no hardcoded admin passwords exist** and standard sign-ups always receive `role = 'student'`. To promote a registered user to `admin`:

### Option A — Supabase SQL Editor (Production)
```sql
UPDATE public.profiles
SET role = 'admin', updated_at = NOW()
WHERE email = 'your-admin@example.com';
```
*(The `prevent_role_self_escalation()` trigger explicitly permits `service_role`, `postgres`, and `supabase_admin` so SQL Editor updates succeed while student clients remain blocked.)*

### Option B — Local SQLite CLI
```bash
.venv/bin/python scripts/provision_admin.py --email your-admin@example.com
```

## 2. Admin Panel Capabilities (`pages/admin_panel.py`)
Logged-in Admins see **`🛡️ Admin Curriculum Panel`** in the sidebar with 5 tabs:

1. **👥 Users, Activities & Token Control:**
   - View all registered users, roles, onboarding status, recent activities, and AI usage counts (`get_admin_users_overview`, `get_admin_recent_activities`).
   - Override per-user daily AI request and token limits in `user_ai_quotas`.
2. **🌙 Nightly 00:00 Quiz Job & Subject Policies:**
   - Toggle the nightly job schedule between **Automatic (00:00 UTC daily)** and **Manual**.
   - Configure per-subject publishing rules in `subject_generation_policies`: **Require Admin Approval** vs. **Auto-Publish**.
   - Click **Run Quiz Generator Now** to trigger an on-demand deduplicated batch.
3. **✅ Quiz Approval Queue & Curriculum Editor:**
   - Review pending generated quiz & practice batches with **full options, correct answer, and explanation** displayed before deciding to **Approve & Publish** or **Reject**.
   - Edit existing curriculum topics; saving automatically triggers `SimulationGeneratorProcess` to refresh the topic's simulation blueprint.
4. **🤖 AI Models & Policy Limits:**
   - Configure Groq (`openai/gpt-oss-20b`) and Gemini (`gemini-3.5-flash-lite`) priority, model ID, and daily limits (`allow_paid_fallback = FALSE` is permanently locked).
   - Click **`🧪 Test Model Connection`** to live-verify each model after updates.
   - Configure separate rate limits (max count per Day / Week / 15 Days / Month) for **Diagnostic Retakes** and **Plan Regenerations**.
5. **📋 Application & Curriculum Audit Logs:**
   - Inspect `app_audit_logs` (auth events, password resets, admin actions) and `curriculum_audit_logs` (topic & quiz publication changes).

## 3. Production Deployment Runbook (Streamlit Community Cloud + Supabase)
1. **Supabase Setup:**
   - Create a free Supabase project.
   - Run `001_initial_schema.sql`, `002_rls_policies.sql`, `003_admin_controls_and_nightly_jobs.sql`, and `004_seed_curriculum.sql` in SQL Editor.
   - Under **Authentication → URL Configuration**, set **Site URL** to `https://ai-tutor2.streamlit.app` and add `https://ai-tutor2.streamlit.app/*` to **Redirect URLs**.
2. **Streamlit Community Cloud Setup:**
   - Connect repo `https://github.com/cemehboob/AI_Tutor.git`, branch `main`, main file `app.py`.
   - Set **Settings → Secrets**:
     ```toml
     AI_TUTOR_STORAGE_MODE = "supabase"
     SUPABASE_URL = "https://<project-ref>.supabase.co"
     SUPABASE_ANON_KEY = "<anon-key>"
     AI_PROVIDER_PRIORITY = "groq,gemini"
     GROQ_API_KEY = "<groq-free-key>"
     GROQ_MODEL = "openai/gpt-oss-20b"
     GEMINI_API_KEY = "<gemini-free-key>"
     GEMINI_MODEL = "gemini-3.5-flash-lite"
     ```
3. **GitHub Actions Nightly Cron Secrets:**
   - In GitHub Repo → **Settings → Secrets and variables → Actions**, add `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GROQ_API_KEY`, and `GEMINI_API_KEY`.

## 4. Operational Troubleshooting Runbook

| Symptom | Likely Cause | Resolution |
|---------|--------------|------------|
| Password reset link opens `localhost:3000` | Supabase Site URL still default | Set Site URL to `https://ai-tutor2.streamlit.app` in Supabase Auth URL Configuration. |
| Reset email not arriving | Supabase built-in email rate limit (2 emails/hour) | Check `app_audit_logs` for rate-limit error; wait or configure custom SMTP in Supabase. |
| Groq test fails with `invalid_output` | Reasoning model `gpt-oss-20b` starved of output tokens | Ensure `groq_adapter.py` enforces `max_output_tokens >= 256` (fixed in production). |
| Gemini HTTP 404 on `gemini-2.5-flash` | Google deprecated `gemini-2.5-flash` for new accounts | Update `GEMINI_MODEL = "gemini-3.5-flash-lite"` in Secrets & Admin Panel (also auto-upgraded in `config.py`). |
| Diagnostic FK error in Supabase | Curriculum seed SQL not applied | Run `database/migrations/004_seed_curriculum.sql` in Supabase SQL Editor. |
| Users wiped after Streamlit redeploy | App running in `local_sqlite` mode instead of `supabase` | Verify `AI_TUTOR_STORAGE_MODE = "supabase"`, `SUPABASE_URL`, and `SUPABASE_ANON_KEY` in Streamlit Secrets. |
