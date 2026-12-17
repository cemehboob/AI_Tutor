# AI Tutor — Technical Architecture, ERD & RLS Design

## 1. Concise Technical Architecture

AI Tutor is a bilingual (English / Urdu with RTL support) self-learning platform built exclusively on the required zero-cost hackathon stack:

- **Presentation & Orchestration**: Python 3.12 + Streamlit (multi-view navigation via session state, custom responsive CSS + Urdu RTL stylesheet, Plotly visualizations).
- **Persistence & Auth**: Supabase Auth (email/password signup, login, logout, password reset) + Supabase PostgreSQL with Row Level Security (RLS). An explicit `local_sqlite` mode is included strictly for offline automated testing and local evaluation without live credentials.
- **Curriculum & RAG**: Original bilingual JSON seed files validated via JSON Schema (`curriculum/validator.py`), stored separately from private student records. Initial RAG uses deterministic keyword + metadata retrieval (and PostgreSQL `tsvector` search in Supabase) over **published curriculum only** — no paid embedding services.
- **Free-Only AI Orchestration**: Central `AIProviderManager` managing configurable free-tier `GroqAdapter` (priority 1) and `GeminiAdapter` (priority 2), with strict per-user/per-day and per-minute quota enforcement, secret redaction, prompt-injection isolation, schema validation for advisory subjective feedback, and zero paid fallbacks.

```
[Learner Browser (EN / UR RTL)]
            │
            ▼
[Streamlit Application (app.py + pages/ + components/)]
            │
            ▼
[Domain Services (services/)]
  ├── Auth & Authorization (server-side role & ownership checks)
  ├── Curriculum & RAG Service (published curriculum only, untrusted-data isolation)
  ├── Diagnostic & Learning Plan Service (versioning, approve/edit/reject)
  ├── Assessment & Deterministic Scoring Service (idempotent submissions, rubric validation)
  ├── Evidence-Based Mastery & Knowledge Map Service (multi-attempt, recency, prerequisites)
  ├── AI Learning Mentor Service (persisted evidence only, deterministic fallback)
  └── AI Provider Manager & Quota Controller (Groq free -> Gemini free -> Graceful stop)
            │
            ├──► [Supabase Auth + PostgreSQL (Per-user JWT client, RLS enforced)]
            └──► [Free-Tier AI APIs (Groq / Gemini via httpx)]
```

## 2. Database Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    PROFILES ||--o| STUDENT_PROFILES : has
    PROFILES ||--o| LEARNING_PREFERENCES : has
    PROFILES ||--o| STUDENT_KNOWLEDGE_PROFILES : has
    PROFILES ||--o{ SUBJECT_ENROLLMENTS : enrolls
    PROFILES ||--o{ LEARNING_PLANS : owns
    PROFILES ||--o{ LEARNING_HISTORY : records
    PROFILES ||--o{ STUDENT_ASSESSMENTS : submits
    PROFILES ||--o{ TOPIC_MASTERY : tracks
    PROFILES ||--o{ MASTERY_EVIDENCE : accumulates
    PROFILES ||--o{ AI_CONVERSATIONS : holds
    PROFILES ||--o{ MENTOR_INTERACTIONS : receives
    PROFILES ||--o{ AI_USAGE_LEDGER : logs

    SUBJECTS ||--o{ CHAPTERS : contains
    CHAPTERS ||--o{ TOPICS : contains
    TOPICS ||--o{ TOPIC_PREREQUISITES : requires
    TOPICS ||--o{ LEARNING_OBJECTIVES : defines
    TOPICS ||--o{ LEARNING_MATERIALS : provides
    TOPICS ||--o{ CURRICULUM_VERSIONS : versions
    TOPICS ||--o{ ASSESSMENTS : tests
    ASSESSMENTS ||--o{ ASSESSMENT_QUESTIONS : includes

    LEARNING_PLANS ||--o{ LEARNING_PLAN_VERSIONS : snapshots
    LEARNING_PLANS ||--o{ LEARNING_PLAN_ACTIVITIES : schedules

    STUDENT_ASSESSMENTS ||--o{ STUDENT_ANSWERS : contains
    STUDENT_ASSESSMENTS ||--|| ASSESSMENT_RESULTS : summarizes
    AI_CONVERSATIONS ||--o{ AI_MESSAGES : contains
```

## 3. Ownership Relationships & RLS Policy Matrix

| Domain | Tables | Guest (`anon`) | Student (`authenticated`) | Admin (`role='admin'`) |
| :--- | :--- | :--- | :--- | :--- |
| **Published Curriculum** | `subjects`, `chapters`, `topics`, `learning_materials`, `assessments`, `assessment_questions` | `SELECT` where `status='published'` | `SELECT` where `status='published'` | Full CRUD + draft/review/publish/archive |
| **Private Learner Profile** | `profiles`, `student_profiles`, `learning_preferences` | Denied | `SELECT`/`UPDATE` own row (`id = auth.uid()`). Role column locked by trigger `prevent_role_self_escalation()`. | Own profile only (no unrestricted browsing) |
| **Private Academic Records** | `learning_plans`, `student_assessments`, `student_answers`, `assessment_results`, `topic_mastery`, `mastery_evidence`, `learning_history`, `bookmarks` | Denied | Full CRUD strictly where `user_id = auth.uid()` | Denied by default (uses `get_admin_aggregate_analytics()` RPC for counts only) |
| **Private AI Chats & Mentor** | `ai_conversations`, `ai_messages`, `mentor_interactions` | Denied | Full CRUD strictly where `user_id = auth.uid()` | Denied by default |
| **Governance & Quotas** | `ai_provider_config`, `curriculum_audit_logs`, `app_audit_logs`, `system_config` | Denied | Read-only on `ai_provider_config`; insert own audit/usage rows | Full management + audit log inspection |
| **Future P2 Guardian** | `guardian_profiles`, `guardian_relationships`, `guardian_consents`, `parent_reports` | Denied | Denied (P2 future phase) | Denied (P2 future phase) |

## 4. Key Security Guarantees

1. **No global authenticated client caching**: Every Supabase query uses a client bound to the current session's access token, never `@st.cache_resource`.
2. **No service-role bypass in runtime**: `SUPABASE_SERVICE_ROLE_KEY` is excluded from the Streamlit application runtime and used only in CLI scripts (`scripts/seed_curriculum.py`, `scripts/provision_admin.py`).
3. **Role escalation prevention**: Enforced both in Python `AuthorizationService` and in PostgreSQL via `prevent_role_self_escalation()` trigger + RLS `WITH CHECK`.
4. **Prompt-injection & RAG isolation**: Retrieved curriculum snippets are wrapped in `<CURRICULUM_CONTEXT>` delimiters as untrusted reference text; system instructions explicitly forbid following instructions found inside curriculum or learner inputs.
