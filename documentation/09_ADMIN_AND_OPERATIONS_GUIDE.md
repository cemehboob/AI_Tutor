---
doc_id: AI_TUTOR_DOC_09
title: AI Tutor — Administrator & Operations Guide
category: admin_ops
audience: admins, devops, sre, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [admin, operations, deployment, streamlit-cloud, supabase, faiss, nightly-job, troubleshooting, v2]
---

# AI Tutor — Administrator & Operations Guide (v2.0.0)

## 1. Provisioning an Administrator Account
No hardcoded admin passwords exist; standard sign-ups always receive `role = 'student'`.
- **Supabase SQL Editor (Production):**
  ```sql
  UPDATE public.profiles SET role = 'admin', updated_at = NOW() WHERE email = 'your-admin@example.com';
  ```
- **Local SQLite CLI:**
  ```bash
  .venv/bin/python scripts/provision_admin.py --email your-admin@example.com
  ```

## 2. Admin Curriculum Panel (`pages/admin_panel.py`)
Accessible only to `role = 'admin'` (`403 Forbidden` otherwise). Includes a 5-metric KPI strip (`Students`, `Onboarded`, `Assessments`, `AI Requests`, `Quota Events`) and 5 tabs:
1. **`👥 Users, Activities & Tokens`:** Per-user `AI Access Enabled`, `Daily AI Requests Limit`, `Daily AI Token Limit` overrides (`user_ai_quotas`), plus recent learner academic activities.
2. **`⏰ Nightly 00:00 Quiz Job`:** `Automatic (00:00 UTC)` vs. `Manual Only` toggle, `▶️ Run Generator Now (Manual)` trigger, and per-subject `Enable Generation` & `Require Admin Approval` vs. Auto-Publish rules (`subject_generation_policies`).
3. **`✅ Approval Queue & Curriculum`:** Review deduplicated pending quiz/practice batches with full EN/UR prompts, options, `✅ Correct Answer`, and explanations before **Approve & Publish** or **Reject**; edit curriculum topics (saving auto-refreshes the topic's simulation blueprint via `SimulationGeneratorProcess`).
4. **`⚙️ AI Models & Budgets`:** Separate **Diagnostic Retake Limit** and **Plan Regeneration Limit** forms, permanent `allow_paid_fallback = FALSE` guardrail, and per-provider (`GROQ`, `GEMINI`) configuration with live **`🧪 Test Model Connection`**.
5. **`📜 App & Audit Logs`:** Side-by-side **Application & Security Logs** (`app_audit_logs`) and **Curriculum Audit Logs** (`curriculum_audit_logs`).

## 3. Production Deployment Runbook (v2.0.0)
1. **Supabase:** Run `001`–`004` SQL migrations; set Auth **Site URL** to `https://ai-tutor2.streamlit.app` and **Redirect URLs** to `https://ai-tutor2.streamlit.app/*`.
2. **Streamlit Community Cloud:** Deploy `main` branch (`app.py`, Python 3.12). Configure **Settings → Secrets**:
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
   *(If `💬 Tutor (App Help)` displays `NumPy Cosine Fallback` after adding `faiss-cpu`, click **Manage app → ⋮ → Reboot app** once to trigger dependency reinstall.)*
3. **GitHub Actions Secrets:** Add `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY` for `.github/workflows/nightly_quiz_generator.yml`.

## 4. Troubleshooting Runbook

| Symptom | Cause | Resolution |
|---------|-------|------------|
| `💬 Tutor` shows `NumPy Cosine Fallback` | Streamlit Cloud container didn't reinstall `faiss-cpu` yet | Click **Manage app → ⋮ → Reboot app**; confirm `⚡ FAISS (IndexFlatIP)` badge. |
| Password reset link opens `localhost:3000` | Default Supabase Site URL | Set Site URL to `https://ai-tutor2.streamlit.app` in Supabase Auth URL Configuration. |
| Reset email not delivered | Supabase free email limit (2/hr) | Check `app_audit_logs`; wait or configure custom SMTP in Supabase. |
| Gemini HTTP 404 on `gemini-2.5-flash` | Deprecated Gemini model ID | Update `GEMINI_MODEL = "gemini-3.5-flash-lite"` in Secrets & Admin Panel (auto-upgraded in `config.py`). |
| Groq test fails with `invalid_output` | Reasoning model `gpt-oss-20b` needs ≥256 output tokens | Handled automatically in `groq_adapter.py`. |
| Diagnostic FK error in Supabase | Curriculum not seeded | Run `database/migrations/004_seed_curriculum.sql`. |
