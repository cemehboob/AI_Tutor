---
doc_id: AI_TUTOR_DOC_05
title: AI Tutor — Implementation Document
category: implementation
audience: developers, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [implementation, setup, developer-guide, curriculum, styling, simulations, conventions]
---

# AI Tutor — Implementation Document

## 1. Technology Stack & Pinned Dependencies (`requirements.txt`)
- **Runtime:** Python 3.12+ (`.python-version` pinned to `3.12` for Streamlit Community Cloud; tested locally on Python 3.14).
- **Web Framework:** `streamlit>=1.41.0,<2.0.0`
- **Visualizations:** `plotly>=5.24.0,<6.0.0`
- **Database & Auth:** `supabase>=2.10.0,<3.0.0` (production) + Python stdlib `sqlite3` (local/tests)
- **HTTP & AI SDKs:** `httpx>=0.27.0,<1.0.0`, `openai>=1.68.0,<3.0.0` (used for Groq Responses API)
- **Validation & Env:** `pydantic>=2.9.0,<3.0.0`, `jsonschema>=4.23.0,<5.0.0`, `python-dotenv>=1.0.1,<2.0.0`
- **Voice TTS:** `gTTS>=2.5.4,<3.0.0`
- **Testing:** `pytest>=8.3.0,<9.0.0`

## 2. Local Development Setup
```bash
git clone https://github.com/cemehboob/AI_Tutor.git
cd AI_Tutor
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with SUPABASE_URL, SUPABASE_ANON_KEY, GROQ_API_KEY, GEMINI_API_KEY (or set AI_TUTOR_STORAGE_MODE=local_sqlite)
streamlit run app.py
```

## 3. Repository Structure & Coding Conventions
- **`app.py`:** Thin shell — session bootstrap, theme/CSS injection, sidebar navigation, study timer, Surprise Test escalation, page dispatch.
- **`pages/`:** Streamlit view handlers (`render_*(ctx)`), never directly running raw SQL.
- **`components/`:** Self-contained UI widgets (`charts.py`, `interactive_graph_demo.py`, `simulation_studio.py`, `math_solver_widget.py`). Every `st.plotly_chart(...)` MUST have an explicit unique `key=...` to prevent `StreamlitDuplicateElementId`.
- **`services/`:** Pure Python business logic, testable without a running Streamlit server.
- **`database/`:** Repository protocol implemented identically by `LocalSQLiteRepository` and `SupabaseRepository`.
- **State Mutation Rule:** Whenever a button mutates a widget-bound `st.session_state` key (e.g., symbol keypad or saved simulation restore), store the pending value in a separate key and apply it *before* the widget is instantiated on the next rerun.

## 4. Curriculum Authoring & Validation (`curriculum/`)
- Each subject has a bilingual JSON pack in `curriculum/seed/<subject>.json` validated against `curriculum/schema.json`.
- Validate all seed files after any edit:
  ```bash
  .venv/bin/python curriculum/validator.py
  # Expected: valid=True | subjects=11 | topics=220 | questions=422
  ```
- Regenerate idempotent Supabase SQL seed (`004_seed_curriculum.sql`) when adding seed topics:
  ```bash
  .venv/bin/python scripts/seed_curriculum.py
  ```

## 5. Adding New Topics & Automatic Simulation Generation
- When adding a new topic via Admin Panel (`CurriculumService.admin_update_topic`) or seed scripts, `SimulationGeneratorProcess` (`services/simulation_generator.py`) automatically resolves its visual archetype from **`(subject, chapter, topic)`** using whole-word regex matching (`_has_word`) and persists the blueprint to `curriculum/seed/simulations_registry.json`.
- To bulk-sync all simulations manually:
  ```bash
  .venv/bin/python -c "from services.curriculum_service import CurriculumService; from services.simulation_generator import SimulationGeneratorProcess; print(SimulationGeneratorProcess().sync_all_curriculum_simulations(CurriculumService()))"
  ```

## 6. Styling, Themes, Font Scaling & Urdu RTL (`styles/main.css`, `styles/rtl.css`, `services/i18n.py`)
- **Soft Palettes:** 4 CSS-variable themes (`Soft Sage`, `Warm Cream`, `Sky Mist`, `Lavender Calm`) injected dynamically in `app.py`.
- **3-Level Font Scaling:** `A` (`15px`), `A+` (`16.5px`), `A++` (`18px`) scoped strictly to `section[data-testid="stMain"]` reading elements so sidebar spacing never inflates or overlaps.
- **Script-Aware RTL:** `subject_content_lang(subject_id, ui_lang)` forces `"ur"` + `.rtl-urdu-block` (`direction: rtl; text-align: right;`) for `urdu`, `pakistan_studies`, and `islamiat`, while keeping the other 8 subjects LTR in English mode.

## 7. Zero-Cost & Deterministic Invariants
- Never set `allow_paid_fallback=True` in `QuotaPolicy` (enforced by runtime `ValueError` and unit test `test_paid_fallback_is_strictly_rejected`).
- Never use Python `eval()` on user input; `math_solver_service.py` uses a strict `ast.parse` whitelist (`_BIN_OPS`, `_UNARY_OPS`, `_SAFE_FUNCS`).
