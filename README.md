# 🎓 AI Tutor — Bilingual Self-Learning Platform (English & Urdu)

AI Tutor is an independent, free-first, bilingual (**English & Urdu with RTL support**) self-learning platform built for out-of-school, underserved, and financially constrained learners in Pakistan.

## Key Capabilities

- **Bilingual Experience (EN & UR RTL):** Full English and Urdu interface with dedicated right-to-left (`styles/rtl.css`) layout.
- **Two Switchable Learning Modes:**
  - **Student-Led Learning:** Browse subjects, study bilingual lessons, practice, and ask the AI Tutor anytime.
  - **AI-Led Learning:** Take a diagnostic assessment → review & approve/edit/reject a versioned personalized learning plan → study lessons → take quizzes → track mastery → follow next-lesson recommendations.
- **11-Subject Curriculum Architecture:**
  - **Populated MVP Subjects:** Foundational Mathematics, English, and Urdu (original bilingual lessons, worked examples, prerequisites, objective MCQs/True-False, and open-ended rubric questions).
  - **Structure-Only Subjects (honestly labeled):** Physics, Biology, General Science, Chemistry, Social Studies, Pakistan Studies, Islamiat, and Computer Fundamentals.
- **Deterministic Scoring + Advisory AI Feedback:**
  - Objective questions (MCQ / True-False) are always scored deterministically in Python with duplicate-submission protection.
  - Open-ended answers receive schema-validated, clearly labeled **advisory** feedback that never overwrites objective marks.
- **Free-Only AI Orchestration & Bounded RAG:**
  - Configurable **Groq** (priority 1) and **Gemini** (priority 2) free-tier adapters.
  - Zero paid fallbacks (`allow_paid_fallback = FALSE`), per-user daily & per-minute rate limits, secret redaction, and graceful degradation to curriculum-grounded excerpts when free quotas are exhausted.
- **Evidence-Based Mastery & Knowledge Map (P1):**
  - Multi-attempt, difficulty-weighted, recency-adjusted mastery (never inferred from a single arbitrary score).
  - Visual Plotly Knowledge & Skills Map **plus** an accessible text/list view.
- **AI Learning Mentor (P1):** Supportive, non-judgmental check-ins grounded strictly in persisted study records.
- **Role-Based Security & Supabase RLS:**
  - Guest, Student, and Administrator roles enforced both in Python services and PostgreSQL Row Level Security (`database/migrations/002_rls_policies.sql`).
  - Administrators can draft, edit, review, publish, and archive curriculum and view aggregate analytics—without default access to private learner conversations.

## Project Structure

```
AI_Tutor/
├── app.py                          # Main Streamlit entry point
├── config.py                       # Environment & Streamlit secrets loader
├── requirements.txt                # Verified Python dependencies
├── .env.example                    # Environment template (never commit .env)
├── .streamlit/config.toml          # Streamlit theme & server config
├── ai_providers/                   # Base, Groq, Gemini adapters & Quota Manager
├── components/                     # Plotly charts & Knowledge Map visualizations
├── curriculum/                     # JSON Schema, validator & original bilingual seed files
├── database/                       # Per-user Supabase client, repository & SQL migrations
├── docs/                           # Architecture/ERD, Deployment Guide & AI Free-Tier Report
├── pages/                          # Modular Streamlit views (no business logic)
├── scripts/                        # Curriculum seeding & trusted admin provisioning CLIs
├── services/                       # Authz, Curriculum, RAG, Scoring, Mastery, Plans, Mentor
├── styles/                         # Responsive CSS & Urdu RTL CSS
└── tests/                          # Automated pytest suite
```

## Local Setup & Run

```bash
# 1. Clone the repository
git clone https://github.com/cemehboob/AI_Tutor.git
cd AI_Tutor

# 2. Create and activate a Python 3.12+ virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
cp .env.example .env
# Edit .env with your Supabase URL/Anon key and free-tier Groq/Gemini keys
# (Or set AI_TUTOR_STORAGE_MODE=local_sqlite for immediate offline evaluation)

# 5. Validate bilingual curriculum seed files
python3 curriculum/validator.py

# 6. Run automated tests
pytest -v

# 7. Launch Streamlit
streamlit run app.py
```

## Documentation

- [Architecture, ERD & RLS Design](docs/ARCHITECTURE_AND_ERD.md)
- [Step-by-Step Deployment Guide (Supabase + GitHub + Streamlit Community Cloud)](docs/DEPLOYMENT_GUIDE.md)
- [Free AI Provider Feasibility Report & Platform Limits](docs/AI_PROVIDERS_AND_LIMITS.md)

## Known Limitations & Honest Scope

- **Zero-Cost Qualification:** Zero-cost operation is conditional on remaining within the current free-tier limits and terms of Streamlit Community Cloud, Supabase, Groq, and Google AI Studio.
- **Curriculum Coverage:** Full original bilingual lessons are populated for Mathematics, English, and Urdu; the other 8 subjects are explicitly labeled `Structure Only` pending future content authoring.
- **Voice Input/Output:** Intentionally omitted from the P0 MVP so learners are not blocked by unreliable browser microphone/STT behavior across English and Urdu.
- **Guardian / AI Parent Advisor:** Deferred to P2 with deny-by-default schema placeholders in `001_initial_schema.sql`.
- **No Background Workers:** Streamlit Community Cloud does not provide persistent background cron jobs; mentor check-ins and mastery updates execute synchronously on learner actions.
