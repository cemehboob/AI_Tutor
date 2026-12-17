# AI Tutor — Complete Deployment Guide

This guide walks you through deploying **AI Tutor** end-to-end using **Supabase (Free Tier)**, **GitHub**, **Groq / Google Gemini (Free Tier)**, and **Streamlit Community Cloud**.

---

## Step 1: Set Up Supabase (Database & Auth)

1. Go to [https://supabase.com](https://supabase.com) and create a free project (choose a region close to South Asia, e.g., **Singapore** or **Mumbai**).
2. Open **SQL Editor** in the Supabase Dashboard.
3. Run `database/migrations/001_initial_schema.sql` first to create all normalized tables, indexes, and the `handle_new_user()` / `prevent_role_self_escalation()` triggers.
4. Run `database/migrations/002_rls_policies.sql` second to enable Row Level Security (RLS) on every table, create `is_admin()`, and create `get_admin_aggregate_analytics()`.
5. Copy your project credentials from **Project Settings → API**:
   - `Project URL` → `SUPABASE_URL`
   - `anon public` key → `SUPABASE_ANON_KEY`
   - *(Keep `service_role` secret — ONLY use it locally for CLI seeding/admin scripts, NEVER put it in Streamlit Community Cloud Secrets!)*

### Seed Curriculum into Supabase (Optional CLI step)
Run from your local machine (do NOT commit your service role key):
```bash
SUPABASE_URL="https://YOUR-REF.supabase.co" \
SUPABASE_SERVICE_ROLE_KEY="YOUR-SERVICE-ROLE-KEY" \
python3 scripts/seed_curriculum.py
```

### Provision an Administrator Account (Trusted CLI Operation)
1. First register the administrator's email normally via the app's Sign Up page (defaults to `student`).
2. Promote that account using the trusted CLI script:
```bash
# For Supabase:
SUPABASE_URL="https://YOUR-REF.supabase.co" \
SUPABASE_SERVICE_ROLE_KEY="YOUR-SERVICE-ROLE-KEY" \
python3 scripts/provision_admin.py --email admin@yourdomain.com --target supabase

# Or for local SQLite testing:
python3 scripts/provision_admin.py --email admin@yourdomain.com --target local
```

---

## Step 2: Obtain Free-Tier AI API Keys (Optional — App Works Without Them)

1. **Groq (Priority 1 — Free Tier):**
   - Sign in at [https://console.groq.com/keys](https://console.groq.com/keys) and create a free API key.
   - Recommended free model: `openai/gpt-oss-20b` (or verify current free models at `console.groq.com/settings/limits`).
2. **Google Gemini (Priority 2 — Free Tier via Google AI Studio):**
   - Sign in at [https://aistudio.google.com/apikey](https://aistudio.google.com/apikey) and create a free API key (no credit card required).
   - Recommended free model: `gemini-2.5-flash`.

*If neither key is provided or quotas are exhausted, AI Tutor automatically degrades gracefully to curriculum-grounded excerpts while keeping all lessons, quizzes, plans, and progress charts 100% functional.*

---

## Step 3: Deploy on Streamlit Community Cloud

1. Push the repository to GitHub (`https://github.com/cemehboob/AI_Tutor.git`).
2. Visit [https://share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. Click **New app** and configure:
   - **Repository:** `cemehboob/AI_Tutor`
   - **Branch:** `main`
   - **Main file path:** `app.py`
   - **Python version:** `3.12` (detected from `.python-version`)
4. Click **Advanced settings → Secrets** and paste the following TOML (replacing with your real values):

```toml
AI_TUTOR_STORAGE_MODE = "supabase"
SUPABASE_URL = "https://your-project-ref.supabase.co"
SUPABASE_ANON_KEY = "your-supabase-anon-public-key"

AI_PROVIDER_PRIORITY = "groq,gemini"
GROQ_API_KEY = "gsk_your_free_groq_key"
GROQ_MODEL = "openai/gpt-oss-20b"
GEMINI_API_KEY = "AIza_your_free_gemini_key"
GEMINI_MODEL = "gemini-2.5-flash"

AI_MAX_REQUESTS_PER_USER_PER_DAY = "30"
AI_MAX_REQUESTS_PER_USER_PER_MINUTE = "5"
AI_MAX_TOKENS_PER_REQUEST = "800"
AI_REQUEST_TIMEOUT_SECONDS = "20"
AI_ALLOW_PAID_FALLBACK = "false"
```

5. Click **Deploy!** Streamlit Community Cloud will install `requirements.txt` and launch the app.

---

## Step 4: Post-Deployment Verification Checklist

- [ ] Open the deployed URL and toggle **English ↔ اردو (RTL)** to verify right-to-left layout.
- [ ] Enter **Guest Mode**, read a Math/English/Urdu lesson, and confirm guest banner appears.
- [ ] **Sign Up** as Student A, complete onboarding, take the Math diagnostic, approve the Learning Plan, complete a quiz, and inspect the Knowledge Map.
- [ ] **Log Out** and **Log Back In** as Student A to verify history and mastery persist.
- [ ] **Sign Up** as Student B and verify Student B sees zero records from Student A.
- [ ] Promote an Admin account via `scripts/provision_admin.py` and verify the Admin Curriculum Panel is visible only to the Admin.

---

## Free-Tier Limits & Operational Constraints

| Platform | Free-Tier Constraints to Plan For |
| :--- | :--- |
| **Streamlit Community Cloud** | Apps sleep after inactivity; ~1 GB RAM limit; no persistent local disk across restarts (use Supabase for persistence); no background cron workers. |
| **Supabase Free Tier** | 500 MB PostgreSQL database storage; free projects may pause after 7 days of inactivity; 50,000 monthly active users on Auth. |
| **Groq Free Tier** | Organization-level RPM/TPM/RPD limits (typically ~10–30 RPM, ~8,000 TPM, 100–1,000 RPD depending on model). |
| **Google Gemini Free Tier** | Per-project RPM/TPM/RPD limits resetting at midnight Pacific Time; free-tier prompts may be used by Google to improve products (avoid sending sensitive personal identifiers). |
