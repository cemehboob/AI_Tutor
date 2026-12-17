---
doc_id: AI_TUTOR_DOC_05
title: AI Tutor — Implementation Document
category: implementation
audience: developers, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [implementation, setup, developer-guide, curriculum, styling, simulations, faiss, conventions, v2]
---

# AI Tutor — Implementation Document (v2.0.0)

## 1. Technology Stack & Pinned Dependencies (`requirements.txt`)
- **Python:** `3.12` (`.python-version` for Streamlit Community Cloud; tested locally on Python `3.14`).
- **UI & Charts:** `streamlit>=1.41.0,<2.0.0`, `plotly>=5.24.0,<6.0.0`
- **Database:** `supabase>=2.10.0,<3.0.0` + stdlib `sqlite3`
- **AI & HTTP:** `httpx>=0.27.0,<1.0.0`, `openai>=1.68.0,<3.0.0`
- **Vector Search (RAG):** `faiss-cpu>=1.8.0,<2.0.0` (uses `numpy` already bundled with Plotly/Streamlit)
- **Voice TTS:** `gTTS>=2.5.4,<3.0.0`
- **Validation & Testing:** `pydantic>=2.9.0,<3.0.0`, `jsonschema>=4.23.0,<5.0.0`, `python-dotenv>=1.0.1,<2.0.0`, `pytest>=8.3.0,<9.0.0`

## 2. Local Development Setup
```bash
git clone https://github.com/cemehboob/AI_Tutor.git
cd AI_Tutor
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

## 3. Codebase Conventions & Patterns
- **Strict Layering:** `app.py` & `pages/` (12 views) handle UI state; `components/` (4 widgets) hold reusable UI; `services/` (17 modules) hold pure testable Python business logic; `database/` implements the dual repository protocol.
- **Unique Plotly Keys:** Every `st.plotly_chart(...)` MUST specify a unique `key=` parameter to prevent `StreamlitDuplicateElementId`.
- **Safe Session-State Mutations:** When a button updates a widget-bound key (e.g., Math Solver symbol keypad or Simulation Studio saved pill restore), write to a pending key and apply it *before* widget instantiation on the next rerun.
- **Caching FAISS Index:** Always load `DocumentationFAISSIndex` through `@st.cache_resource` (`pages/help_tutor_page.py`) so the vector index is built once per process rather than per rerun.

## 4. Curriculum Authoring, Validation & Auto-Simulations
- Validate all 11 JSON subject packs against `curriculum/schema.json`:
  ```bash
  .venv/bin/python curriculum/validator.py
  # Expected: valid=True | subjects=11 | topics=220 | questions=422
  ```
- Regenerate idempotent Supabase seed SQL (`004_seed_curriculum.sql`) after seed changes:
  ```bash
  .venv/bin/python scripts/seed_curriculum.py
  ```
- **Automatic Simulation Blueprints:** `SimulationGeneratorProcess` (`services/simulation_generator.py`) resolves visual archetypes using whole-word regex matching across **`(subject, chapter, topic)`** and auto-persists blueprints to `curriculum/seed/simulations_registry.json` whenever topics are edited via `CurriculumService.admin_update_topic` or synced in bulk.

## 5. Styling, Soft Themes, Font Scaling & Urdu RTL
- 4 soft themes (`Soft Sage`, `Warm Cream`, `Sky Mist`, `Lavender Calm`) via CSS variables in `styles/main.css`.
- 3-level font scaling (`15px / 16.5px / 18px`) scoped strictly to `section[data-testid="stMain"]` so sidebar layout stays compact and overlap-free.
- `URDU_SCRIPT_SUBJECTS = {"urdu", "pakistan_studies", "islamiat"}` always render RTL Urdu script (`.rtl-urdu-block`).

## 6. Hard Architectural Invariants
1. `allow_paid_fallback` is permanently `False` (runtime `ValueError` + unit test enforcement).
2. Zero `eval()` / `exec()` — `math_solver_service.py` uses a strict `ast.parse` whitelist.
3. No hardcoded admin passwords or secrets committed to Git.
